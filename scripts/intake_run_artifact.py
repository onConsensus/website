#!/usr/bin/env python3
"""Record and verify exploratory intake packages for council pilot artifacts.

An intake package keeps the original bytes of one GitHub Actions artifact, the API
records that describe the run that produced it, and a machine-checked record
(`intake.json`). It never upgrades a run to reviewed evidence: the class is always
"exploratory", and the package lives under `methodology/exploratory/`, apart from the
permanent evidence packages under `methodology/evidence/`.

    python3 -I scripts/intake_run_artifact.py verify methodology/exploratory/council-pilot-<run_id>
    python3 -I scripts/intake_run_artifact.py record <package> --decision pending_review ...

`verify` needs only the standard library, git and the package: no network and no Go.
It reads the ZIP in memory and never extracts it. Standard library only.
"""
import argparse
import hashlib
import json
import re
import stat
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = 1
DECISIONS = ('retained', 'excluded', 'expired_before_intake', 'pending_review')
WITH_ZIP = ('retained', 'pending_review')
POLICIES = ('retire_d_and_e_before_handoff', 'retain_e_until_handoff')
MEMBERS = ('A', 'B', 'C', 'F', 'G')
WORKFLOW = '.github/workflows/experiments.yml'
GO = 'go1.27.4'
MAX_MEMBERS = 64
MAX_MEMBER_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
CRITERIA = ('E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8')
STATUSES = ('pass', 'fail', 'not_performed')
INPUT_LINE = re.compile(r'^(\S+)\s+(PROFILE|SEED_START|SEEDS|TICKS): (\S+)\s*$')
PROVENANCE = ('run.json', 'jobs.json', 'artifact.json', 'pilot-job.log')


class IntakeError(Exception):
    """A package does not meet the intake contract."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise IntakeError(f'missing file: {path}') from None
    except json.JSONDecodeError as error:
        raise IntakeError(f'{path} is not valid JSON: {error}') from None


def require(condition, message):
    if not condition:
        raise IntakeError(message)


# ---------------------------------------------------------------- ZIP reading

def read_zip(data):
    """Return {name: bytes} after the safety checks. Never touches the disk."""
    import io
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as error:
        raise IntakeError(f'artifact.zip is not a ZIP file: {error}') from None
    infos = archive.infolist()
    require(len(infos) <= MAX_MEMBERS, f'artifact.zip has {len(infos)} members; at most {MAX_MEMBERS} are allowed')
    names, total, out = set(), 0, {}
    for info in infos:
        name = info.filename
        require(not name.startswith('/') and not re.match(r'^[A-Za-z]:', name), f'absolute member name: {name!r}')
        require('..' not in name.split('/'), f'member name escapes the archive: {name!r}')
        require('\\' not in name, f'member name contains a backslash: {name!r}')
        require('/' not in name, f'member is inside a folder: {name!r}')
        require(name not in names, f'repeated member name: {name!r}')
        names.add(name)
        require(not info.flag_bits & 0x1, f'encrypted member: {name!r}')
        mode = info.external_attr >> 16
        require(not info.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG), f'member is not a regular file: {name!r}')
        require(info.file_size <= MAX_MEMBER_BYTES, f'member larger than 4 MiB: {name!r} ({info.file_size} bytes)')
        total += info.file_size
        require(total <= MAX_TOTAL_BYTES, 'archive is larger than 32 MiB uncompressed')
        try:
            out[name] = archive.read(info)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as error:
            raise IntakeError(f'cannot read member {name!r}: {error}') from None
        require(len(out[name]) == info.file_size, f'member size differs from its header: {name!r}')
    return out


# ---------------------------------------------------------------- facts from the package

def log_inputs(log_text):
    """The four dispatch inputs as printed in the pilot job's environment block."""
    found = {}
    for line in log_text.splitlines():
        match = INPUT_LINE.match(line)
        if match:
            stamp, key, value = match.groups()
            found.setdefault(key, {'value': value, 'logged_at': stamp})
    require(set(found) == {'PROFILE', 'SEED_START', 'SEEDS', 'TICKS'},
            'pilot-job.log does not print all four inputs (PROFILE, SEED_START, SEEDS, TICKS)')
    return found


def pilot_job(jobs, job_id=None):
    candidates = [j for j in jobs.get('jobs', []) if j.get('name') == 'Manually bounded council handover pilot']
    if job_id is not None:
        candidates = [j for j in candidates if j.get('id') == job_id]
    require(len(candidates) == 1, 'jobs.json must hold exactly one "Manually bounded council handover pilot" job')
    return candidates[0]


def inventory(members):
    return [{'name': name, 'bytes': len(data), 'sha256': sha256(data)} for name, data in sorted(members.items())]


def case_table(summary):
    return [{'seed': c['seed'], 'maintenance_member': c['maintenance_member'], 'policy': c['policy'],
             'complete': c['complete'], 'final_logical_tick': c['final_logical_tick'],
             'trace': c['trace'], 'trace_sha256': c['trace_sha256']} for c in summary['cases']]


# ---------------------------------------------------------------- criteria E1 to E6

def check_e1(zip_bytes, artifact_api, record_artifact):
    digest = sha256(zip_bytes)
    require(len(zip_bytes) == artifact_api['size_in_bytes'],
            f'E1: artifact.zip has {len(zip_bytes)} bytes; the API record says {artifact_api["size_in_bytes"]}')
    require(artifact_api.get('digest') == f'sha256:{digest}',
            f'E1: artifact.zip SHA-256 {digest} differs from the API record {artifact_api.get("digest")}')
    require(record_artifact['bytes'] == len(zip_bytes) and record_artifact['sha256'] == digest,
            'E1: artifact.zip differs from the size or SHA-256 in intake.json')
    return f'{len(zip_bytes)} bytes, SHA-256 {digest}; equal to the saved API record and to intake.json'


def check_e2(run, artifact_api, receipt):
    require(run.get('event') == 'workflow_dispatch', f'E2: run event is {run.get("event")!r}, not workflow_dispatch')
    require(run.get('conclusion') == 'success', f'E2: run conclusion is {run.get("conclusion")!r}')
    require(run.get('path') == WORKFLOW, f'E2: run workflow is {run.get("path")!r}, not {WORKFLOW}')
    require(run.get('run_attempt') == 1, f'E2: run attempt is {run.get("run_attempt")!r}, not 1')
    require(artifact_api.get('workflow_run', {}).get('id') == run.get('id'), 'E2: the artifact record names another run')
    require(artifact_api.get('workflow_run', {}).get('head_sha') == run.get('head_sha'), 'E2: the artifact record names another head SHA')
    require(str(receipt.get('run_id')) == str(run.get('id')), f'E2: receipt run_id {receipt.get("run_id")!r} differs from the run record {run.get("id")}')
    require(str(receipt.get('attempt')) == str(run.get('run_attempt')), 'E2: receipt attempt differs from the run record')
    require(receipt.get('source_commit') == run.get('head_sha'), 'E2: receipt source_commit differs from the run head SHA')
    require(receipt.get('go') == GO, f'E2: receipt go is {receipt.get("go")!r}, not {GO}')
    return (f'successful workflow_dispatch of {WORKFLOW}, attempt 1, head {run["head_sha"]}; '
            'receipt.json run_id, attempt, source_commit and go agree with the API record')


def git(*args, repo):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True)


def check_e3(run, receipt, repo):
    head = run['head_sha']
    result = git('cat-file', '-e', f'{head}^{{commit}}', repo=repo)
    require(result.returncode == 0, f'E3: commit {head} is not in this clone (a shallow clone cannot verify E3)')
    result = git('merge-base', '--is-ancestor', head, 'HEAD', repo=repo)
    require(result.returncode == 0, f'E3: commit {head} is not an ancestor of the checked-out HEAD')
    inputs = receipt.get('inputs')
    require(isinstance(inputs, dict) and inputs, 'E3: receipt.json has no inputs')
    for path, expected in sorted(inputs.items()):
        shown = git('show', f'{head}:{path}', repo=repo)
        require(shown.returncode == 0, f'E3: input {path} does not exist at {head}')
        require(sha256(shown.stdout) == expected, f'E3: input {path} at {head} does not hash to the recorded digest')
    return f'{head} is an ancestor of HEAD; all {len(inputs)} receipt inputs hash to their recorded digests at that commit'


def check_e4(receipt, summary, logged):
    expected = {'profile': logged['PROFILE']['value'], 'seed_start': int(logged['SEED_START']['value']),
                'seeds': int(logged['SEEDS']['value']), 'ticks': int(logged['TICKS']['value'])}
    got_receipt = {k: receipt.get(k) for k in expected}
    got_summary = {'profile': summary.get('profile'), 'seed_start': summary.get('seed_start'),
                   'seeds': summary.get('seeds'), 'ticks': summary.get('logical_tick_limit')}
    require(got_receipt == expected, f'E4: receipt parameters {got_receipt} differ from the job log {expected}')
    require(got_summary == expected, f'E4: summary parameters {got_summary} differ from the job log {expected}')
    return (f'profile {expected["profile"]}, first seed {expected["seed_start"]}, {expected["seeds"]} seeds, '
            f'{expected["ticks"]} logical ticks in receipt.json, summary.json and the job log')


def check_e5(members, summary, receipt):
    seeds = range(summary['seed_start'], summary['seed_start'] + summary['seeds'])
    planned = {(s, m, p) for s in seeds for m in MEMBERS for p in POLICIES}
    seen, repeated = set(), []
    for case in summary['cases']:
        key = (case['seed'], case['maintenance_member'], case['policy'])
        if key in seen:
            repeated.append(key)
        seen.add(key)
    missing, extra = sorted(planned - seen), sorted(seen - planned)
    require(not repeated, f'E5: repeated cases: {sorted(set(repeated))}')
    require(not missing, f'E5: missing cases: {missing}')
    require(not extra, f'E5: unplanned cases: {extra}')
    controls = summary.get('negative_controls', [])
    require(sorted(c['seed'] for c in controls) == list(seeds), 'E5: negative_controls must hold exactly one control per seed')
    listed = [c['trace'] for c in summary['cases']] + [c['trace'] for c in controls]
    require(len(listed) == len(set(listed)), 'E5: a trace is listed more than once')
    for entry in summary['cases'] + controls:
        name = entry['trace']
        require(name in members, f'E5: trace listed in summary.json is absent from the ZIP: {name}')
        require(sha256(members[name]) == entry['trace_sha256'], f'E5: trace does not match its trace_sha256: {name}')
    require('summary.json' in members and 'receipt.json' in members, 'E5: summary.json or receipt.json is missing')
    require(sha256(members['summary.json']) == receipt.get('summary_sha256'), 'E5: receipt summary_sha256 does not match summary.json')
    unexpected = sorted(set(members) - set(listed) - {'summary.json', 'receipt.json'})
    require(not unexpected, f'E5: members not listed in summary.json: {unexpected}')
    return (f'{len(summary["cases"])} cases, one for each of {len(list(seeds))} seeds x {len(MEMBERS)} members x '
            f'{len(POLICIES)} policies; {len(controls)} negative controls; {len(members)} members, each trace matching its digest')


def check_e6(summary):
    checks = summary.get('checks')
    require(isinstance(checks, dict) and checks, 'E6: summary.json has no checks')
    failed = sorted(name for name, value in checks.items() if value is not True)
    require(not failed, f'E6: checks not true: {failed}')
    return f'all {len(checks)} semantic checks in summary.json are true'


# ---------------------------------------------------------------- package level

def derived(package, repo):
    """Everything verify recomputes from the bytes and the saved API records."""
    prov = package / 'provenance'
    run = load_json(prov / 'run.json')
    jobs = load_json(prov / 'jobs.json')
    artifact_api = load_json(prov / 'artifact.json')
    try:
        log_text = (prov / 'pilot-job.log').read_text(encoding='utf-8')
    except FileNotFoundError:
        raise IntakeError(f'missing file: {prov / "pilot-job.log"}') from None
    return run, jobs, artifact_api, log_text


def evaluate(package, repo, record_artifact):
    run, jobs, artifact_api, log_text = derived(package, repo)
    zip_path = package / 'artifact.zip'
    zip_bytes = zip_path.read_bytes()
    members = read_zip(zip_bytes)
    try:
        summary = json.loads(members['summary.json'])
        receipt = json.loads(members['receipt.json'])
    except KeyError as error:
        raise IntakeError(f'E5: {error.args[0]} is missing from the ZIP') from None
    logged = log_inputs(log_text)
    results = {
        'E1': check_e1(zip_bytes, artifact_api, record_artifact),
        'E2': check_e2(run, artifact_api, receipt),
        'E3': check_e3(run, receipt, repo),
        'E4': check_e4(receipt, summary, logged),
        'E5': check_e5(members, summary, receipt),
        'E6': check_e6(summary),
    }
    return dict(run=run, jobs=jobs, artifact_api=artifact_api, logged=logged, members=members,
                summary=summary, receipt=receipt, results=results)


def check_record_shape(record, package):
    require(record.get('schema_version') == SCHEMA_VERSION, f'intake.json schema_version must be {SCHEMA_VERSION}')
    require(record.get('class') == 'exploratory', 'intake.json class must be "exploratory"')
    decision = record.get('decision')
    require(decision in DECISIONS, f'intake.json decision must be one of {DECISIONS}')
    has_zip = (package / 'artifact.zip').exists()
    if decision in WITH_ZIP:
        require(has_zip, f'decision "{decision}" requires artifact.zip')
    else:
        require(not has_zip, f'decision "{decision}" must not ship artifact.zip')
    for name in PROVENANCE:
        require((package / 'provenance' / name).is_file(), f'missing provenance/{name}')
    criteria = record.get('criteria', {})
    require(set(criteria) == set(CRITERIA), f'intake.json criteria must name exactly {CRITERIA}')
    for key, value in criteria.items():
        require(value.get('status') in STATUSES, f'criterion {key} has status {value.get("status")!r}')
        require(isinstance(value.get('observation'), str) and value['observation'], f'criterion {key} needs an observation')
    if decision == 'retained':
        failed = [k for k in ('E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E8') if criteria[k]['status'] != 'pass']
        require(not failed, f'decision "retained" needs E1 to E6 and E8 to pass; not passing: {failed}')
        reviewers = record.get('artifact', {}).get('digest_computed_by', [])
        require(len(reviewers) >= 2, 'decision "retained" needs two independent digests')
    if decision == 'pending_review':
        failed = [k for k in ('E1', 'E2', 'E3', 'E4', 'E5', 'E6') if criteria[k]['status'] != 'pass']
        require(not failed, f'decision "pending_review" needs E1 to E6 to pass; not passing: {failed}')
    return decision


def verify(package, repo=ROOT):
    package = Path(package)
    record = load_json(package / 'intake.json')
    decision = check_record_shape(record, package)
    lines = [f'{package.name}: decision {decision}, class exploratory']
    if decision not in WITH_ZIP:
        lines.append('no artifact.zip by design; provenance present')
        return lines
    facts = evaluate(package, repo, record['artifact'])
    run, members, summary, receipt = facts['run'], facts['members'], facts['summary'], facts['receipt']
    require(record['run']['id'] == run['id'] and record['run']['head_sha'] == run['head_sha'], 'intake.json run differs from provenance/run.json')
    require(record['artifact']['id'] == facts['artifact_api']['id'], 'intake.json artifact differs from provenance/artifact.json')
    require(record['inventory'] == inventory(members), 'intake.json inventory differs from the ZIP')
    require(record['cases'] == case_table(summary), 'intake.json cases differ from summary.json')
    require(record['parameters'] == {'profile': summary['profile'], 'seed_start': summary['seed_start'],
                                     'seeds': summary['seeds'], 'logical_tick_limit': summary['logical_tick_limit']},
            'intake.json parameters differ from summary.json')
    regeneration = record.get('regeneration') or {}
    if record['criteria']['E7']['status'] == 'pass':
        require(regeneration.get('summary_sha256') == sha256(members['summary.json']),
                'E7 is recorded as pass but the regenerated summary digest differs from the ZIP')
    for key in ('E1', 'E2', 'E3', 'E4', 'E5', 'E6'):
        lines.append(f'{key} pass: {facts["results"][key]}')
    for key in ('E7', 'E8'):
        lines.append(f'{key} {record["criteria"][key]["status"]} (recorded): {record["criteria"][key]["observation"]}')
    return lines


# ---------------------------------------------------------------- record

def record(package, decision, superseded_by, regeneration, digests, rights, limits, repo=ROOT, notes=None):
    package = Path(package)
    require(decision in WITH_ZIP, 'record writes packages that keep the ZIP; write other decisions by hand')
    require(not (package / 'intake.json').exists(), 'intake.json already exists; it is written once')
    zip_bytes = (package / 'artifact.zip').read_bytes()
    run, jobs, artifact_api, log_text = derived(package, repo)
    record_artifact = {'bytes': len(zip_bytes), 'sha256': sha256(zip_bytes)}
    facts = evaluate(package, repo, record_artifact)
    job = pilot_job(jobs)
    criteria = {key: {'status': 'pass', 'observation': facts['results'][key]} for key in ('E1', 'E2', 'E3', 'E4', 'E5', 'E6')}
    if regeneration:
        ok = regeneration['summary_sha256'] == sha256(facts['members']['summary.json'])
        criteria['E7'] = {'status': 'pass' if ok else 'fail', 'observation': regeneration['observation']}
    else:
        criteria['E7'] = {'status': 'not_performed', 'observation': 'regeneration was not performed'}
    criteria['E8'] = rights['criterion']
    summary = facts['summary']
    out = {
        'schema_version': SCHEMA_VERSION,
        'decision': decision,
        'class': 'exploratory',
        'run': {key: run[key] for key in ('id', 'run_attempt', 'event', 'head_branch', 'head_sha', 'path',
                                           'created_at', 'run_started_at', 'updated_at', 'html_url')}
               | {'actor': run['actor']['login'], 'workflow_sha256': workflow_digest(run['head_sha'], repo)},
        'job': {'id': job['id'], 'name': job['name'], 'conclusion': job['conclusion'], 'started_at': job['started_at'],
                'completed_at': job['completed_at'],
                'inputs_from_log': {key: facts['logged'][key] for key in ('PROFILE', 'SEED_START', 'SEEDS', 'TICKS')}},
        'artifact': {'id': artifact_api['id'], 'name': artifact_api['name'], 'bytes': len(zip_bytes), 'sha256': sha256(zip_bytes),
                     'created_at': artifact_api['created_at'], 'expires_at': artifact_api['expires_at'],
                     'digest_computed_by': digests},
        'parameters': {'profile': summary['profile'], 'seed_start': summary['seed_start'], 'seeds': summary['seeds'],
                       'logical_tick_limit': summary['logical_tick_limit']},
        'inventory': inventory(facts['members']),
        'cases': case_table(summary),
        'negative_controls': [{'seed': c['seed'], 'rejected_before_proposal': c.get('rejected_before_proposal'),
                               'trace': c['trace'], 'trace_sha256': c['trace_sha256']} for c in summary['negative_controls']],
        'checks': summary['checks'],
        'criteria': {key: criteria[key] for key in CRITERIA},
        'regeneration': regeneration,
        'superseded_by': superseded_by,
        'rights': rights['statement'],
        'limits': limits,
    }
    if notes:
        out['notes'] = notes
    (package / 'intake.json').write_text(json.dumps(out, indent=2, sort_keys=False) + '\n', encoding='utf-8')
    return out


def workflow_digest(head, repo):
    shown = git('show', f'{head}:{WORKFLOW}', repo=repo)
    require(shown.returncode == 0, f'{WORKFLOW} does not exist at {head}')
    return sha256(shown.stdout)


# ---------------------------------------------------------------- command line

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    v = sub.add_parser('verify', help='verify one or more intake packages')
    v.add_argument('packages', nargs='+', type=Path)
    v.add_argument('--repo', type=Path, default=ROOT, help='git checkout that holds the run head commits')
    r = sub.add_parser('record', help='write intake.json for a package that keeps its ZIP')
    r.add_argument('package', type=Path)
    r.add_argument('--decision', choices=WITH_ZIP, required=True)
    r.add_argument('--context', type=Path, required=True,
                   help='JSON with superseded_by, regeneration, digest_computed_by, rights, limits and optional notes')
    r.add_argument('--repo', type=Path, default=ROOT)
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify':
            for package in args.packages:
                for line in verify(package, args.repo):
                    print(line)
        else:
            context = load_json(args.context)
            record(args.package, args.decision, context.get('superseded_by'), context.get('regeneration'),
                   context['digest_computed_by'], context['rights'], context['limits'], args.repo, context.get('notes'))
            for line in verify(args.package, args.repo):
                print(line)
    except IntakeError as error:
        print(f'intake check failed: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
