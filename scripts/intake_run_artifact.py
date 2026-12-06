#!/usr/bin/env python3
"""Record and verify exploratory intake packages for council pilot artifacts.

An intake package keeps the original bytes of one GitHub Actions artifact, the API
records that describe the run that produced it, and a machine-checked record
(`intake.json`). It never upgrades a run to reviewed evidence: the class is always
"exploratory", and the package lives under `methodology/exploratory/`, apart from the
permanent evidence packages under `methodology/evidence/`.

    python3 -I scripts/intake_run_artifact.py verify methodology/exploratory/council-pilot-<run_id>
    python3 -I scripts/intake_run_artifact.py record <package> --decision pending_review --context <json>

`verify` needs only the standard library, git and the package: no network and no Go.
It reads the ZIP in memory and never extracts it. Every field of intake.json that can
be recomputed from the ZIP, the saved API records, the job log and git history is
recomputed and must be equal; the fields only people can supply (who computed a digest,
the local regeneration, rights, limits, supersession, notes) are checked for shape and
for agreement with the bytes.
"""
import argparse
import functools
import hashlib
import io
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
REPOSITORY = 'onConsensus/website'
WORKFLOW = '.github/workflows/experiments.yml'
PILOT_JOB = 'Manually bounded council handover pilot'
GO = 'go1.27.4'
MAX_MEMBERS = 64
MAX_MEMBER_BYTES = 4 * 1024 * 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
CRITERIA = ('E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8')
RECOMPUTED = ('E1', 'E2', 'E3', 'E4', 'E5', 'E6')
STATUSES = ('pass', 'fail', 'not_performed')
INPUTS = ('PROFILE', 'SEED_START', 'SEEDS', 'TICKS')
INPUT_LINE = re.compile(r'^(\S+)\s+(PROFILE|SEED_START|SEEDS|TICKS): (\S+)\s*$')
DIGEST_LINE = re.compile(r'^\S+ SHA256 digest of uploaded artifact is ([0-9a-f]{64})\s*$')
FINALIZED_LINE = re.compile(r'^\S+ Artifact (\S+) successfully finalized\. Artifact ID (\d+)\s*$')
URL_LINE = re.compile(r'^\S+ Artifact download URL: https://github\.com/([^/\s]+/[^/\s]+)/actions/runs/(\d+)/artifacts/(\d+)\s*$')
PROVENANCE = ('run.json', 'jobs.json', 'artifact.json', 'pilot-job.log')
HEX40 = re.compile(r'[0-9a-f]{40}')
HEX64 = re.compile(r'[0-9a-f]{64}')
TIMESTAMP = re.compile(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ')
MAIN_REFS = ('refs/remotes/origin/main', 'refs/heads/main')
# Keys every record carries, keys a record that keeps its ZIP adds, and optional keys.
COMMON_KEYS = ('schema_version', 'decision', 'class', 'run', 'artifact', 'criteria', 'superseded_by', 'rights', 'limits')
ZIP_KEYS = ('job', 'parameters', 'inventory', 'cases', 'negative_controls', 'checks', 'regeneration')
OPTIONAL_KEYS = ('notes',)
DIGEST_KEYS = ('role', 'computed_at', 'sha256', 'how')
REGENERATION_KEYS = ('command', 'source_commit', 'toolchain', 'where', 'performed_at', 'summary_sha256', 'observation')
NOT_REGENERATED = {'status': 'not_performed', 'observation': 'regeneration was not performed'}
# A malformed package can raise these from deep inside a check; they are reported as
# intake failures, never as a traceback.
MALFORMED = (KeyError, IndexError, TypeError, AttributeError, ValueError, OSError)


class IntakeError(Exception):
    """A package does not meet the intake contract."""


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise IntakeError(message)


def guarded(function):
    """Turn errors from malformed input into IntakeError with a readable message."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        try:
            return function(*args, **kwargs)
        except IntakeError:
            raise
        except MALFORMED as error:
            raise IntakeError(f'malformed package: {type(error).__name__}: {error}') from None
    return wrapper


def read_bytes(path):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        raise IntakeError(f'missing file: {path}') from None
    except OSError as error:
        raise IntakeError(f'cannot read {path}: {error}') from None


def read_text(path):
    try:
        return read_bytes(path).decode('utf-8')
    except UnicodeDecodeError:
        raise IntakeError(f'{path} is not UTF-8 text') from None


def parse_json(raw, label):
    """Parse bytes as a UTF-8 JSON object."""
    try:
        value = json.loads(raw.decode('utf-8'))
    except UnicodeDecodeError:
        raise IntakeError(f'{label} is not UTF-8 text') from None
    except json.JSONDecodeError as error:
        raise IntakeError(f'{label} is not valid JSON: {error}') from None
    require(isinstance(value, dict), f'{label} must hold a JSON object')
    return value


def load_json(path):
    return parse_json(read_bytes(path), str(path))


def is_text(value):
    return isinstance(value, str) and value.strip() != ''


# ---------------------------------------------------------------- ZIP reading

def read_zip(data):
    """Return {name: bytes} after the safety checks. Never touches the disk."""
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
            require(key not in found or found[key]['value'] == value,
                    f'pilot-job.log prints {key} twice with different values')
            found.setdefault(key, {'value': value, 'logged_at': stamp})
    require(set(found) == set(INPUTS), 'pilot-job.log does not print all four inputs (PROFILE, SEED_START, SEEDS, TICKS)')
    return {key: found[key] for key in INPUTS}


def log_matches(log_text, pattern, what):
    matches = [m.groups() for m in map(pattern.match, log_text.splitlines()) if m]
    require(len(set(matches)) == 1, f'E2: pilot-job.log must name exactly one {what}; found {len(set(matches))}')
    return matches[0]


def pilot_job(jobs):
    listed = jobs.get('jobs')
    require(isinstance(listed, list), 'jobs.json has no jobs list')
    candidates = [j for j in listed if isinstance(j, dict) and j.get('name') == PILOT_JOB]
    require(len(candidates) == 1, f'jobs.json must hold exactly one "{PILOT_JOB}" job')
    return candidates[0]


def inventory(members):
    return [{'name': name, 'bytes': len(data), 'sha256': sha256(data)} for name, data in sorted(members.items())]


def case_table(summary):
    return [{'seed': c['seed'], 'maintenance_member': c['maintenance_member'], 'policy': c['policy'],
             'complete': c['complete'], 'final_logical_tick': c['final_logical_tick'],
             'trace': c['trace'], 'trace_sha256': c['trace_sha256']} for c in summary['cases']]


def list_of_objects(value, label):
    require(isinstance(value, list) and all(isinstance(v, dict) for v in value), f'{label} must be a list of objects')
    return value


# ---------------------------------------------------------------- criteria E1 to E6

def check_e1(zip_bytes, artifact_api):
    digest = sha256(zip_bytes)
    require(type(artifact_api.get('size_in_bytes')) is int, 'E1: the API record has no size_in_bytes')
    require(len(zip_bytes) == artifact_api['size_in_bytes'],
            f'E1: artifact.zip has {len(zip_bytes)} bytes; the API record says {artifact_api["size_in_bytes"]}')
    require(artifact_api.get('digest') == f'sha256:{digest}',
            f'E1: artifact.zip SHA-256 {digest} differs from the API record {artifact_api.get("digest")}')
    return f'{len(zip_bytes)} bytes, SHA-256 {digest}; equal to the saved API record and to intake.json'


def check_e2(run, job, artifact_api, receipt, log_text, zip_digest):
    head = run.get('head_sha')
    require(isinstance(head, str) and HEX40.fullmatch(head), f'E2: run head_sha {head!r} is not a full commit ID')
    require(type(run.get('id')) is int, 'E2: the run record has no numeric id')
    require(run.get('event') == 'workflow_dispatch', f'E2: run event is {run.get("event")!r}, not workflow_dispatch')
    require(run.get('conclusion') == 'success', f'E2: run conclusion is {run.get("conclusion")!r}')
    require(run.get('path') == WORKFLOW, f'E2: run workflow is {run.get("path")!r}, not {WORKFLOW}')
    require(run.get('run_attempt') == 1, f'E2: run attempt is {run.get("run_attempt")!r}, not 1')
    workflow_run = artifact_api.get('workflow_run')
    require(isinstance(workflow_run, dict), 'E2: the artifact record names no workflow run')
    require(workflow_run.get('id') == run['id'], 'E2: the artifact record names another run')
    require(workflow_run.get('head_sha') == head, 'E2: the artifact record names another head SHA')
    require(job.get('run_id') == run['id'], f'E2: the pilot job in jobs.json belongs to run {job.get("run_id")!r}')
    require(job.get('run_attempt') == 1, 'E2: the pilot job is not from attempt 1')
    require(job.get('head_sha') == head, 'E2: the pilot job names another head SHA')
    require(job.get('conclusion') == 'success', f'E2: the pilot job conclusion is {job.get("conclusion")!r}')
    (logged_digest,) = log_matches(log_text, DIGEST_LINE, 'uploaded artifact digest')
    require(logged_digest == zip_digest, 'E2: the digest uploaded in pilot-job.log differs from artifact.zip')
    name, artifact_id = log_matches(log_text, FINALIZED_LINE, 'finalized artifact')
    require(name == artifact_api.get('name') and int(artifact_id) == artifact_api.get('id'),
            'E2: the artifact finalized in pilot-job.log differs from the API record')
    repository, run_id, artifact_id = log_matches(log_text, URL_LINE, 'artifact download URL')
    require(repository == REPOSITORY and int(run_id) == run['id'] and int(artifact_id) == artifact_api.get('id'),
            'E2: the artifact download URL in pilot-job.log names another repository, run or artifact')
    require(str(receipt.get('run_id')) == str(run['id']), f'E2: receipt run_id {receipt.get("run_id")!r} differs from the run record {run["id"]}')
    require(str(receipt.get('attempt')) == '1', 'E2: receipt attempt differs from the run record')
    require(receipt.get('source_commit') == head, 'E2: receipt source_commit differs from the run head SHA')
    require(receipt.get('go') == GO, f'E2: receipt go is {receipt.get("go")!r}, not {GO}')
    return (f'successful workflow_dispatch of {WORKFLOW}, attempt 1, head {head}; the pilot job, the digest, '
            'artifact ID and URL printed in its log, and receipt.json run_id, attempt, source_commit and go '
            'agree with the API records')


def git(*args, repo):
    return subprocess.run(['git', '-C', str(repo), *args], capture_output=True)


def main_ref(repo, override=None):
    """The ref that stands for main: --main-ref if given, else origin/main, else main."""
    for ref in ([override] if override else MAIN_REFS):
        if git('rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}', repo=repo).returncode == 0:
            return ref
    raise IntakeError(f'E3: no main branch in {repo} (looked for {override or " and ".join(MAIN_REFS)}); pass --main-ref')


def check_e3(run, receipt, repo, ref):
    head = run['head_sha']
    result = git('cat-file', '-e', f'{head}^{{commit}}', repo=repo)
    require(result.returncode == 0, f'E3: commit {head} is not in this clone (a shallow clone cannot verify E3)')
    result = git('merge-base', '--is-ancestor', head, ref, repo=repo)
    require(result.returncode == 0, f'E3: commit {head} is not an ancestor of main ({ref})')
    inputs = receipt.get('inputs')
    require(isinstance(inputs, dict) and inputs, 'E3: receipt.json has no inputs')
    for path, expected in sorted(inputs.items()):
        require(isinstance(expected, str) and HEX64.fullmatch(expected), f'E3: input {path} has no SHA-256')
        shown = git('show', f'{head}:{path}', repo=repo)
        require(shown.returncode == 0, f'E3: input {path} does not exist at {head}')
        require(sha256(shown.stdout) == expected, f'E3: input {path} at {head} does not hash to the recorded digest')
    return f'{head} is an ancestor of main; all {len(inputs)} receipt inputs hash to their recorded digests at that commit'


def check_e4(receipt, summary, logged):
    for key in ('SEED_START', 'SEEDS', 'TICKS'):
        require(re.fullmatch(r'\d{1,9}', logged[key]['value']), f'E4: pilot-job.log prints {key} as {logged[key]["value"]!r}')
    expected = {'profile': logged['PROFILE']['value'], 'seed_start': int(logged['SEED_START']['value']),
                'seeds': int(logged['SEEDS']['value']), 'ticks': int(logged['TICKS']['value'])}
    got_receipt = {k: receipt.get(k) for k in expected}
    got_summary = {'profile': summary.get('profile'), 'seed_start': summary.get('seed_start'),
                   'seeds': summary.get('seeds'), 'ticks': summary.get('logical_tick_limit')}
    require(got_receipt == expected and all(type(got_receipt[k]) is int for k in ('seed_start', 'seeds', 'ticks')),
            f'E4: receipt parameters {got_receipt} differ from the job log {expected}')
    require(got_summary == expected and all(type(got_summary[k]) is int for k in ('seed_start', 'seeds', 'ticks')),
            f'E4: summary parameters {got_summary} differ from the job log {expected}')
    return (f'profile {expected["profile"]}, first seed {expected["seed_start"]}, {expected["seeds"]} seeds, '
            f'{expected["ticks"]} logical ticks in receipt.json, summary.json and the job log')


def check_e5(members, summary, receipt):
    cases = list_of_objects(summary.get('cases'), 'E5: summary.json cases')
    controls = list_of_objects(summary.get('negative_controls'), 'E5: summary.json negative_controls')
    seeds = range(summary['seed_start'], summary['seed_start'] + summary['seeds'])
    planned = {(s, m, p) for s in seeds for m in MEMBERS for p in POLICIES}
    seen, repeated = set(), []
    for case in cases:
        key = (case['seed'], case['maintenance_member'], case['policy'])
        if key in seen:
            repeated.append(key)
        seen.add(key)
    missing, extra = sorted(planned - seen), sorted(seen - planned, key=repr)
    require(not repeated, f'E5: repeated cases: {sorted(set(repeated))}')
    require(not missing, f'E5: missing cases: {missing}')
    require(not extra, f'E5: unplanned cases: {extra}')
    require(sorted(c['seed'] for c in controls) == list(seeds), 'E5: negative_controls must hold exactly one control per seed')
    listed = [c['trace'] for c in cases] + [c['trace'] for c in controls]
    require(all(isinstance(name, str) for name in listed), 'E5: every trace must be named by a string')
    require(len(listed) == len(set(listed)), 'E5: a trace is listed more than once')
    for entry in cases + controls:
        name = entry['trace']
        require(name in members, f'E5: trace listed in summary.json is absent from the ZIP: {name}')
        require(sha256(members[name]) == entry['trace_sha256'], f'E5: trace does not match its trace_sha256: {name}')
    require(sha256(members['summary.json']) == receipt.get('summary_sha256'), 'E5: receipt summary_sha256 does not match summary.json')
    unexpected = sorted(set(members) - set(listed) - {'summary.json', 'receipt.json'})
    require(not unexpected, f'E5: members not listed in summary.json: {unexpected}')
    return (f'{len(cases)} cases, one for each of {len(seeds)} seeds x {len(MEMBERS)} members x '
            f'{len(POLICIES)} policies; {len(controls)} negative controls; {len(members)} members, each trace matching its digest')


def check_e6(summary):
    checks = summary.get('checks')
    require(isinstance(checks, dict) and checks, 'E6: summary.json has no checks')
    failed = sorted(name for name, value in checks.items() if value is not True)
    require(not failed, f'E6: checks not true: {failed}')
    return f'all {len(checks)} semantic checks in summary.json are true'


# ---------------------------------------------------------------- what the package recomputes

def provenance(package):
    prov = package / 'provenance'
    return (load_json(prov / 'run.json'), load_json(prov / 'jobs.json'), load_json(prov / 'artifact.json'),
            read_text(prov / 'pilot-job.log'))


def workflow_digest(head, repo):
    shown = git('show', f'{head}:{WORKFLOW}', repo=repo)
    require(shown.returncode == 0, f'{WORKFLOW} does not exist at {head}')
    return sha256(shown.stdout)


def derive(package, repo, ref):
    """Recompute E1 to E6 and every derived block of intake.json from the package and git."""
    run, jobs, artifact_api, log_text = provenance(package)
    zip_bytes = read_bytes(package / 'artifact.zip')
    zip_digest = sha256(zip_bytes)
    results = {'E1': check_e1(zip_bytes, artifact_api)}
    members = read_zip(zip_bytes)
    require('summary.json' in members and 'receipt.json' in members, 'E5: summary.json or receipt.json is missing from the ZIP')
    summary = parse_json(members['summary.json'], 'summary.json in the ZIP')
    receipt = parse_json(members['receipt.json'], 'receipt.json in the ZIP')
    job = pilot_job(jobs)
    logged = log_inputs(log_text)
    results['E2'] = check_e2(run, job, artifact_api, receipt, log_text, zip_digest)
    results['E3'] = check_e3(run, receipt, repo, ref)
    results['E4'] = check_e4(receipt, summary, logged)
    results['E5'] = check_e5(members, summary, receipt)
    results['E6'] = check_e6(summary)
    blocks = {
        'run': {key: run[key] for key in ('id', 'run_attempt', 'event', 'head_branch', 'head_sha', 'path',
                                          'created_at', 'run_started_at', 'updated_at', 'html_url')}
               | {'actor': run['actor']['login'], 'workflow_sha256': workflow_digest(run['head_sha'], repo)},
        'job': {'id': job['id'], 'name': job['name'], 'conclusion': job['conclusion'], 'started_at': job['started_at'],
                'completed_at': job['completed_at'], 'inputs_from_log': logged},
        'artifact': {'id': artifact_api['id'], 'name': artifact_api['name'], 'bytes': len(zip_bytes), 'sha256': zip_digest,
                     'created_at': artifact_api['created_at'], 'expires_at': artifact_api['expires_at']},
        'parameters': {'profile': summary['profile'], 'seed_start': summary['seed_start'], 'seeds': summary['seeds'],
                       'logical_tick_limit': summary['logical_tick_limit']},
        'inventory': inventory(members),
        'cases': case_table(summary),
        'negative_controls': [{'seed': c['seed'], 'rejected_before_proposal': c.get('rejected_before_proposal'),
                               'trace': c['trace'], 'trace_sha256': c['trace_sha256']} for c in summary['negative_controls']],
        'checks': summary['checks'],
        'criteria': {key: {'status': 'pass', 'observation': results[key]} for key in RECOMPUTED},
    }
    return blocks, {'zip_digest': zip_digest, 'summary_sha256': sha256(members['summary.json']), 'run': run}


def first_difference(recorded, expected, path):
    """A short pointer to where two JSON values first differ."""
    if isinstance(recorded, dict) and isinstance(expected, dict):
        for key in sorted(set(recorded) | set(expected)):
            if key not in recorded:
                return f'{path}.{key} is missing'
            if key not in expected:
                return f'{path}.{key} is not expected'
            if recorded[key] != expected[key] or type(recorded[key]) is not type(expected[key]):
                return first_difference(recorded[key], expected[key], f'{path}.{key}')
    if isinstance(recorded, list) and isinstance(expected, list):
        if len(recorded) != len(expected):
            return f'{path} has {len(recorded)} entries; the package gives {len(expected)}'
        for index, (a, b) in enumerate(zip(recorded, expected)):
            if a != b or type(a) is not type(b):
                return first_difference(a, b, f'{path}[{index}]')
    return f'{path} is {recorded!r}; the package gives {expected!r}'


def same(recorded, expected):
    """Equal as JSON, with bool and int kept apart."""
    return json.dumps(recorded, sort_keys=True) == json.dumps(expected, sort_keys=True)


# ---------------------------------------------------------------- the record

def check_shape(record, package):
    require(type(record.get('schema_version')) is int and record['schema_version'] == SCHEMA_VERSION,
            f'intake.json schema_version must be {SCHEMA_VERSION}')
    require(record.get('class') == 'exploratory', 'intake.json class must be "exploratory"')
    decision = record.get('decision')
    require(decision in DECISIONS, f'intake.json decision must be one of {DECISIONS}')
    required = COMMON_KEYS + (ZIP_KEYS if decision in WITH_ZIP else ())
    allowed = COMMON_KEYS + ZIP_KEYS + OPTIONAL_KEYS
    missing = [key for key in required if key not in record]
    unknown = sorted(set(record) - set(allowed))
    require(not missing, f'intake.json is missing {missing}')
    require(not unknown, f'intake.json has unknown keys {unknown}')
    has_zip = (package / 'artifact.zip').exists()
    if decision in WITH_ZIP:
        require(has_zip, f'decision "{decision}" requires artifact.zip')
    else:
        require(not has_zip, f'decision "{decision}" must not ship artifact.zip')
    for name in PROVENANCE:
        require((package / 'provenance' / name).is_file(), f'missing provenance/{name}')
    criteria = record['criteria']
    require(isinstance(criteria, dict) and set(criteria) == set(CRITERIA), f'intake.json criteria must name exactly {CRITERIA}')
    for key in CRITERIA:
        value = criteria[key]
        require(isinstance(value, dict) and set(value) == {'status', 'observation'}, f'criterion {key} must hold status and observation')
        require(value['status'] in STATUSES, f'criterion {key} has status {value["status"]!r}')
        require(is_text(value['observation']), f'criterion {key} needs an observation')
    require(is_text(record['rights']), 'intake.json rights must be a statement')
    require(is_text(record['limits']), 'intake.json limits must be a statement')
    require('notes' not in record or is_text(record['notes']), 'intake.json notes must be text')
    superseded = record['superseded_by']
    if superseded is not None:
        require(isinstance(superseded, dict) and set(superseded) == {'run_id', 'reason'}
                and type(superseded['run_id']) is int and is_text(superseded['reason']),
                'superseded_by must be null or {"run_id": <integer>, "reason": <text>}')
    passing = lambda keys: [k for k in keys if criteria[k]['status'] != 'pass']  # noqa: E731
    if decision == 'retained':
        failed = passing(RECOMPUTED + ('E8',))
        require(not failed, f'decision "retained" needs E1 to E6 and E8 to pass; not passing: {failed}')
    elif decision == 'pending_review':
        failed = passing(RECOMPUTED)
        require(not failed, f'decision "pending_review" needs E1 to E6 to pass; not passing: {failed}')
    elif decision == 'excluded':
        require(any(criteria[k]['status'] == 'fail' for k in CRITERIA), 'decision "excluded" needs at least one failed criterion')
    else:
        require(criteria['E1']['status'] == 'not_performed', 'decision "expired_before_intake" cannot record E1: no bytes were obtained')
    return decision


def check_digests(record, decision, zip_digest):
    entries = record['artifact'].get('digest_computed_by')
    require(isinstance(entries, list), 'artifact.digest_computed_by must be a list')
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) == set(DIGEST_KEYS),
                f'each digest_computed_by entry must hold exactly {DIGEST_KEYS}')
        require(is_text(entry['role']) and is_text(entry['how']), 'each digest_computed_by entry needs a role and how')
        require(isinstance(entry['computed_at'], str) and TIMESTAMP.fullmatch(entry['computed_at']),
                'digest_computed_by computed_at must be a UTC time such as 2026-12-06T22:52:35Z')
        require(entry['sha256'] == zip_digest, f'the digest recorded by {entry["role"]!r} differs from artifact.zip')
    roles = [entry['role'] for entry in entries]
    require(len(set(roles)) == len(roles), 'digest_computed_by names the same role twice')
    if decision == 'retained':
        require(len(entries) >= 2, 'decision "retained" needs two independent digests')
    else:
        require(len(entries) >= 1, f'decision "{decision}" needs the operator digest')


def check_regeneration(record, run, summary_digest):
    regeneration, e7 = record['regeneration'], record['criteria']['E7']
    if regeneration is None:
        require(e7 == NOT_REGENERATED, f'E7 without a regeneration block must be {NOT_REGENERATED}')
        return
    require(isinstance(regeneration, dict) and set(regeneration) == set(REGENERATION_KEYS),
            f'regeneration must hold exactly {REGENERATION_KEYS}')
    require(all(is_text(regeneration[k]) for k in REGENERATION_KEYS), 'every regeneration field must be text')
    require(regeneration['source_commit'] == run['head_sha'], 'regeneration source_commit differs from the run head SHA')
    require(TIMESTAMP.fullmatch(regeneration['performed_at']), 'regeneration performed_at must be a UTC time')
    require(HEX64.fullmatch(regeneration['summary_sha256']), 'regeneration summary_sha256 must be a SHA-256')
    expected = 'pass' if regeneration['summary_sha256'] == summary_digest else 'fail'
    require(e7['status'] == expected, f'E7 is recorded as {e7["status"]} but the regenerated summary digest '
                                      f'{"equals" if expected == "pass" else "differs from"} the ZIP')
    require(e7['observation'] == regeneration['observation'], 'E7 observation differs from regeneration observation')


@guarded
def check_record(record, package, repo=ROOT, ref=None):
    """Check a record (a dict) against its package. Returns the lines verify prints."""
    package = Path(package)
    decision = check_shape(record, package)
    lines = [f'{package.name}: decision {decision}, class exploratory']
    run, _, artifact_api, _ = provenance(package)
    if decision not in WITH_ZIP:
        require(isinstance(record['run'], dict) and record['run'].get('id') == run.get('id')
                and record['run'].get('head_sha') == run.get('head_sha'), 'intake.json run differs from provenance/run.json')
        require(isinstance(record['artifact'], dict) and record['artifact'].get('id') == artifact_api.get('id'),
                'intake.json artifact differs from provenance/artifact.json')
        lines.append('no artifact.zip by design; provenance present')
        for key in CRITERIA:
            lines.append(f'{key} {record["criteria"][key]["status"]} (recorded): {record["criteria"][key]["observation"]}')
        return lines
    blocks, facts = derive(package, repo, main_ref(repo, ref))
    require(isinstance(record['artifact'], dict), 'intake.json artifact must be an object')
    recorded = dict(record, artifact={k: v for k, v in record['artifact'].items() if k != 'digest_computed_by'},
                    criteria={k: record['criteria'][k] for k in RECOMPUTED})
    for key, expected in blocks.items():
        require(same(recorded[key], expected),
                f'intake.json {key} differs from what the package recomputes: {first_difference(recorded[key], expected, key)}')
    check_digests(record, decision, facts['zip_digest'])
    check_regeneration(record, facts['run'], facts['summary_sha256'])
    for key in RECOMPUTED:
        lines.append(f'{key} pass: {blocks["criteria"][key]["observation"]}')
    for key in ('E7', 'E8'):
        lines.append(f'{key} {record["criteria"][key]["status"]} (recorded): {record["criteria"][key]["observation"]}')
    return lines


@guarded
def verify(package, repo=ROOT, ref=None):
    package = Path(package)
    return check_record(load_json(package / 'intake.json'), package, repo, ref)


@guarded
def record(package, decision, superseded_by, regeneration, digests, rights, limits, repo=ROOT, notes=None, ref=None):
    """Write intake.json once, after the complete record has passed check_record."""
    package = Path(package)
    require(decision in WITH_ZIP, 'record writes packages that keep the ZIP; write other decisions by hand')
    require(not (package / 'intake.json').exists(), 'intake.json already exists; it is written once')
    blocks, facts = derive(package, repo, main_ref(repo, ref))
    criteria = dict(blocks['criteria'])
    if regeneration:
        ok = regeneration['summary_sha256'] == facts['summary_sha256']
        criteria['E7'] = {'status': 'pass' if ok else 'fail', 'observation': regeneration['observation']}
    else:
        criteria['E7'] = dict(NOT_REGENERATED)
    criteria['E8'] = rights['criterion']
    out = {
        'schema_version': SCHEMA_VERSION,
        'decision': decision,
        'class': 'exploratory',
        'run': blocks['run'],
        'job': blocks['job'],
        'artifact': blocks['artifact'] | {'digest_computed_by': digests},
        'parameters': blocks['parameters'],
        'inventory': blocks['inventory'],
        'cases': blocks['cases'],
        'negative_controls': blocks['negative_controls'],
        'checks': blocks['checks'],
        'criteria': {key: criteria[key] for key in CRITERIA},
        'regeneration': regeneration or None,
        'superseded_by': superseded_by,
        'rights': rights['statement'],
        'limits': limits,
    }
    if notes:
        out['notes'] = notes
    check_record(out, package, repo, ref)
    (package / 'intake.json').write_text(json.dumps(out, indent=2, sort_keys=False) + '\n', encoding='utf-8')
    return out


# ---------------------------------------------------------------- command line

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='command', required=True)
    v = sub.add_parser('verify', help='verify one or more intake packages')
    v.add_argument('packages', nargs='+', type=Path)
    r = sub.add_parser('record', help='write intake.json for a package that keeps its ZIP')
    r.add_argument('package', type=Path)
    r.add_argument('--decision', choices=WITH_ZIP, required=True)
    r.add_argument('--context', type=Path, required=True,
                   help='JSON with superseded_by, regeneration, digest_computed_by, rights, limits and optional notes')
    for p in (v, r):
        p.add_argument('--repo', type=Path, default=ROOT, help='git checkout that holds the run head commits')
        p.add_argument('--main-ref', default=None,
                       help='ref that stands for main in E3 (default: origin/main, else main)')
    args = parser.parse_args(argv)
    try:
        if args.command == 'verify':
            for package in args.packages:
                for line in verify(package, args.repo, args.main_ref):
                    print(line)
        else:
            context = load_json(args.context)
            record(args.package, args.decision, context.get('superseded_by'), context.get('regeneration'),
                   context['digest_computed_by'], context['rights'], context['limits'], args.repo,
                   context.get('notes'), args.main_ref)
            for line in verify(args.package, args.repo, args.main_ref):
                print(line)
    except IntakeError as error:
        print(f'intake check failed: {error}', file=sys.stderr)
        return 1
    except KeyError as error:
        print(f'intake check failed: the context file has no {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
