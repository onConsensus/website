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
import lzma
import re
import stat
import subprocess
import sys
import zipfile
import zlib
from dataclasses import dataclass
from datetime import datetime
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
MAX_FILE_BYTES = 64 * 1024 * 1024
COMPRESSION = (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)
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
OPTIONAL_KEYS = ('notes', 'corrections')
RUN_KEYS = ('id', 'run_attempt', 'event', 'head_branch', 'head_sha', 'path', 'created_at', 'run_started_at', 'updated_at', 'html_url')
ARTIFACT_KEYS = ('id', 'name', 'created_at', 'expires_at')
COMMAND = re.compile(r'python3 scripts/run_council_pilot\.py --profile (\S+) --seed-start (\d+) --seeds (\d+) --ticks (\d+) ')
DATE = re.compile(r'\d{4}-\d\d-\d\d')
DIGEST_KEYS = ('role', 'computed_at', 'sha256', 'how')
REGENERATION_KEYS = ('command', 'source_commit', 'toolchain', 'where', 'performed_at', 'summary_sha256', 'observation')
NOT_REGENERATED = {'status': 'not_performed', 'observation': 'regeneration was not performed'}
ARCHIVE_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, zlib.error,
                  lzma.LZMAError, EOFError, ValueError, OSError)
# A malformed package can raise these from deep inside a check; they are reported as
# intake failures, never as a traceback.
MALFORMED = (KeyError, IndexError, TypeError, AttributeError, ValueError, OSError, RecursionError, MemoryError)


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
            raise IntakeError(f'malformed input: {type(error).__name__}: {str(error)[:300]}') from None
    return wrapper


def read_bytes(path):
    path = Path(path)
    require(not path.is_symlink(), f'{path} is a symbolic link; a package holds regular files only')
    try:
        info = path.stat()
        require(stat.S_ISREG(info.st_mode), f'{path} is not a regular file')
        require(info.st_size <= MAX_FILE_BYTES, f'{path} is larger than {MAX_FILE_BYTES} bytes')
        return path.read_bytes()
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
    except RecursionError:
        raise IntakeError(f'{label} is nested too deeply') from None
    require(isinstance(value, dict), f'{label} must hold a JSON object')
    return value


def load_json(path):
    return parse_json(read_bytes(path), str(path))


def is_text(value):
    return isinstance(value, str) and value.strip() != ''


def utc(value, label):
    """Parse a UTC time written as 2026-12-06T22:52:35Z (fractions of a second allowed in API records)."""
    require(isinstance(value, str), f'{label} must be a UTC time')
    for layout in ('%Y-%m-%dT%H:%M:%SZ', '%Y-%m-%dT%H:%M:%S.%fZ'):
        try:
            return datetime.strptime(value, layout)
        except ValueError:
            pass
    raise IntakeError(f'{label} is not a valid UTC time: {value!r}')


# ---------------------------------------------------------------- ZIP reading

def read_zip(data):
    """Return {name: bytes} after the safety checks. Never touches the disk."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except ARCHIVE_ERRORS as error:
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
        require(info.compress_type in COMPRESSION, f'member uses compression method {info.compress_type}: {name!r}')
        mode = info.external_attr >> 16
        require(not info.is_dir() and stat.S_IFMT(mode) in (0, stat.S_IFREG), f'member is not a regular file: {name!r}')
        require(info.file_size <= MAX_MEMBER_BYTES, f'member larger than 4 MiB: {name!r} ({info.file_size} bytes)')
        total += info.file_size
        require(total <= MAX_TOTAL_BYTES, 'archive is larger than 32 MiB uncompressed')
        try:
            out[name] = archive.read(info)
        except ARCHIVE_ERRORS as error:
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
    require(artifact_api.get('name') == f'council-pilot-{run["id"]}-1',
            f'E2: the artifact is named {artifact_api.get("name")!r}, not council-pilot-{run["id"]}-1')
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
    try:
        return subprocess.run(['git', '-C', str(repo), *args], capture_output=True)
    except FileNotFoundError:
        raise IntakeError('git is not installed') from None


def main_ref(repo, override=None):
    """The ref that stands for main: --main-ref if given (a branch named main), else origin/main, else main."""
    require(git('rev-parse', '--git-dir', repo=repo).returncode == 0, f'{repo} is not a git repository')
    if override:
        require(override == 'main' or override.endswith('/main'),
                f'--main-ref must name a main branch (main, or a ref ending in /main), not {override!r}')
        require(git('rev-parse', '--verify', '--quiet', f'{override}^{{commit}}', repo=repo).returncode == 0,
                f'--main-ref {override!r} does not name a commit in {repo}')
        return override
    for ref in MAIN_REFS:
        if git('rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}', repo=repo).returncode == 0:
            return ref
    raise IntakeError(f'E3: no main branch in {repo} (looked for {" and ".join(MAIN_REFS)}); pass --main-ref')


def check_e3(run, receipt, repo, ref):
    head = run['head_sha']
    result = git('cat-file', '-t', head, repo=repo)
    require(result.returncode == 0, f'E3: commit {head} is not in this clone (a shallow clone cannot verify E3)')
    require(result.stdout.strip() == b'commit', f'E3: {head} is a {result.stdout.strip().decode()}, not a commit')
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
    per_seed = len(MEMBERS) * len(POLICIES) + 1
    require(1 <= summary['seeds'] and summary['seeds'] * per_seed + 2 <= MAX_MEMBERS,
            f'E5: {summary["seeds"]} seeds cannot fit in {MAX_MEMBERS} members')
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


def run_block(run):
    return {key: run[key] for key in RUN_KEYS} | {'actor': run['actor']['login']}


def artifact_block(artifact_api):
    return {key: artifact_api[key] for key in ARTIFACT_KEYS}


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
        'run': run_block(run) | {'workflow_sha256': workflow_digest(run['head_sha'], repo)},
        'job': {'id': job['id'], 'name': job['name'], 'conclusion': job['conclusion'], 'started_at': job['started_at'],
                'completed_at': job['completed_at'], 'inputs_from_log': logged},
        'artifact': artifact_block(artifact_api) | {'bytes': len(zip_bytes), 'sha256': zip_digest},
        'parameters': {'profile': summary['profile'], 'seed_start': summary['seed_start'], 'seeds': summary['seeds'],
                       'logical_tick_limit': summary['logical_tick_limit']},
        'inventory': inventory(members),
        'cases': case_table(summary),
        'negative_controls': [{'seed': c['seed'], 'rejected_before_proposal': c.get('rejected_before_proposal'),
                               'trace': c['trace'], 'trace_sha256': c['trace_sha256']} for c in summary['negative_controls']],
        'checks': summary['checks'],
        'criteria': {key: {'status': 'pass', 'observation': results[key]} for key in RECOMPUTED},
    }
    return blocks, {'zip_digest': zip_digest, 'summary_sha256': sha256(members['summary.json']), 'run': run,
                    'artifact_api': artifact_api}


def first_difference(recorded, expected, path):
    """A short pointer to where two JSON values first differ."""
    if isinstance(recorded, dict) and isinstance(expected, dict):
        for key in sorted(set(recorded) | set(expected)):
            if key not in recorded:
                return f'{path}.{key} is missing'
            if key not in expected:
                return f'{path}.{key} is not expected'
            if not same(recorded[key], expected[key]):
                return first_difference(recorded[key], expected[key], f'{path}.{key}')
    if isinstance(recorded, list) and isinstance(expected, list):
        if len(recorded) != len(expected):
            return f'{path} has {len(recorded)} entries; the package gives {len(expected)}'
        for index, (a, b) in enumerate(zip(recorded, expected)):
            if not same(a, b):
                return first_difference(a, b, f'{path}[{index}]')
    return f'{path} is {json.dumps(recorded)[:200]}; the package gives {json.dumps(expected)[:200]}'


def same(recorded, expected):
    """Equal as JSON, with bool and int kept apart."""
    return json.dumps(recorded, sort_keys=True) == json.dumps(expected, sort_keys=True)


# ---------------------------------------------------------------- the record

def check_shape(record, package, run):
    require(type(record.get('schema_version')) is int and record['schema_version'] == SCHEMA_VERSION,
            f'intake.json schema_version must be {SCHEMA_VERSION}')
    require(record.get('class') == 'exploratory', 'intake.json class must be "exploratory"')
    decision = record.get('decision')
    require(decision in DECISIONS, f'intake.json decision must be one of {DECISIONS}')
    keeps_zip = decision in WITH_ZIP
    has_zip = (package / 'artifact.zip').exists() or (package / 'artifact.zip').is_symlink()
    if keeps_zip:
        require(has_zip, f'decision "{decision}" requires artifact.zip')
    else:
        require(not has_zip, f'decision "{decision}" must not ship artifact.zip')
    required = COMMON_KEYS + (ZIP_KEYS if keeps_zip else ())
    allowed = required + OPTIONAL_KEYS
    missing = [key for key in required if key not in record]
    unknown = sorted(set(record) - set(allowed))
    require(not missing, f'intake.json is missing {missing}')
    require(not unknown, f'intake.json has keys {unknown} that decision "{decision}" does not allow')
    require(type(run.get('id')) is int and run['id'] > 0, 'provenance/run.json has no numeric run id')
    require(package.name == f'council-pilot-{run["id"]}',
            f'the package folder is named {package.name!r}, not council-pilot-{run["id"]} after the run it holds')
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
    corrections = record.get('corrections', [])
    require(isinstance(corrections, list) and all(
        isinstance(c, dict) and set(c) == {'date', 'change'} and isinstance(c['date'], str)
        and DATE.fullmatch(c['date']) and is_text(c['change']) for c in corrections),
        'corrections must be a list of {"date": "YYYY-MM-DD", "change": <text>}')
    superseded = record['superseded_by']
    if superseded is not None:
        require(isinstance(superseded, dict) and set(superseded) == {'run_id', 'reason'}
                and type(superseded['run_id']) is int and superseded['run_id'] > 0 and is_text(superseded['reason']),
                'superseded_by must be null or {"run_id": <positive integer>, "reason": <text>}')
        require(superseded['run_id'] != run['id'], 'a record cannot be superseded by its own run')
    status = lambda keys, wanted: [k for k in keys if criteria[k]['status'] != wanted]  # noqa: E731
    if decision == 'retained':
        failed = status(RECOMPUTED + ('E8',), 'pass')
        require(not failed, f'decision "retained" needs E1 to E6 and E8 to pass; not passing: {failed}')
    elif decision == 'pending_review':
        failed = status(RECOMPUTED, 'pass')
        require(not failed, f'decision "pending_review" needs E1 to E6 to pass; not passing: {failed}')
    elif decision == 'excluded':
        require(any(criteria[k]['status'] == 'fail' for k in CRITERIA), 'decision "excluded" needs at least one failed criterion')
        require(criteria['E7']['status'] != 'pass', 'decision "excluded" keeps no ZIP, so E7 cannot be recorded as pass')
    else:
        recorded = status(('E1', 'E4', 'E5', 'E6', 'E7'), 'not_performed')
        require(not recorded, f'decision "expired_before_intake" has no bytes, so {recorded} must be not_performed')
    return decision


def role_key(role):
    return ' '.join(role.split()).casefold()


def check_digests(record, decision, zip_digest, artifact_api, minimum=None):
    entries = record['artifact'].get('digest_computed_by')
    require(isinstance(entries, list), 'artifact.digest_computed_by must be a list')
    created = utc(artifact_api.get('created_at'), 'provenance/artifact.json created_at')
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) == set(DIGEST_KEYS),
                f'each digest_computed_by entry must hold exactly {DIGEST_KEYS}')
        require(is_text(entry['role']) and is_text(entry['how']), 'each digest_computed_by entry needs a role and how')
        require(utc(entry['computed_at'], 'digest_computed_by computed_at') >= created,
                f'the digest recorded by {entry["role"]!r} is dated before the artifact existed')
        require(entry['sha256'] == zip_digest, f'the digest recorded by {entry["role"]!r} differs from artifact.zip')
    roles = [role_key(entry['role']) for entry in entries]
    require(len(set(roles)) == len(roles), 'digest_computed_by names the same role twice')
    if minimum is not None:
        require(len(entries) >= minimum, f'digest_computed_by needs at least {minimum} entries')
    elif decision == 'retained':
        require(len(entries) >= 2, 'decision "retained" needs two independent digests')
    else:
        require(len(entries) >= 1, f'decision "{decision}" needs the operator digest')


def check_regeneration(record, run, parameters, summary_digest):
    regeneration, e7 = record['regeneration'], record['criteria']['E7']
    if regeneration is None:
        require(e7['status'] == 'not_performed', 'E7 without a regeneration block must be not_performed')
        return
    require(isinstance(regeneration, dict) and set(regeneration) == set(REGENERATION_KEYS),
            f'regeneration must hold exactly {REGENERATION_KEYS}')
    require(all(is_text(regeneration[k]) for k in REGENERATION_KEYS), 'every regeneration field must be text')
    require(regeneration['source_commit'] == run['head_sha'], 'regeneration source_commit differs from the run head SHA')
    require(regeneration['toolchain'].startswith(GO + ' '), f'regeneration toolchain must start with {GO}')
    command = COMMAND.match(regeneration['command'] + ' ')
    require(command, 'regeneration command must be "python3 scripts/run_council_pilot.py --profile ... --seed-start ... '
                     '--seeds ... --ticks ..."')
    profile, seed_start, seeds, ticks = command.groups()
    require({'profile': profile, 'seed_start': int(seed_start), 'seeds': int(seeds), 'logical_tick_limit': int(ticks)}
            == parameters, 'regeneration command parameters differ from the run parameters')
    require(utc(regeneration['performed_at'], 'regeneration performed_at') >= utc(run['created_at'], 'run created_at'),
            'regeneration performed_at is before the run')
    require(HEX64.fullmatch(regeneration['summary_sha256']), 'regeneration summary_sha256 must be a SHA-256')
    expected = 'pass' if regeneration['summary_sha256'] == summary_digest else 'fail'
    require(e7['status'] == expected, f'E7 is recorded as {e7["status"]} but the regenerated summary digest '
                                      f'{"equals" if expected == "pass" else "differs from"} the ZIP')
    require(e7['observation'] == regeneration['observation'], 'E7 observation differs from regeneration observation')


def check_without_zip(record, run, artifact_api):
    """A record that keeps no ZIP: its identity must equal the saved API records."""
    head = run.get('head_sha')
    require(isinstance(head, str) and HEX40.fullmatch(head), f'provenance/run.json head_sha {head!r} is not a full commit ID')
    require(isinstance(record['run'], dict), 'intake.json run must be an object')
    recorded_run = {k: v for k, v in record['run'].items() if k != 'workflow_sha256'}
    require(same(recorded_run, run_block(run)),
            'intake.json run differs from provenance/run.json: ' + first_difference(recorded_run, run_block(run), 'run'))
    workflow = record['run'].get('workflow_sha256')
    require(workflow is None or (isinstance(workflow, str) and HEX64.fullmatch(workflow)),
            'intake.json run.workflow_sha256 must be a SHA-256')
    require(isinstance(record['artifact'], dict), 'intake.json artifact must be an object')
    expected = artifact_block(artifact_api)
    recorded = {k: v for k, v in record['artifact'].items() if k in ARTIFACT_KEYS}
    require(same(recorded, expected), 'intake.json artifact differs from provenance/artifact.json: '
            + first_difference(recorded, expected, 'artifact'))
    extra = sorted(set(record['artifact']) - set(ARTIFACT_KEYS) - {'bytes', 'sha256', 'digest_computed_by'})
    require(not extra, f'intake.json artifact has keys {extra} that a record without a ZIP does not allow')
    if record['decision'] == 'expired_before_intake':
        require(not record['artifact'].get('digest_computed_by') and 'sha256' not in record['artifact'],
                'an expired record has no bytes, so it cannot record a digest')
    elif 'digest_computed_by' in record['artifact']:
        digest = str(artifact_api.get('digest', '')).removeprefix('sha256:')
        check_digests(record, 'excluded', digest, artifact_api, minimum=0)
    if 'bytes' in record['artifact'] or 'sha256' in record['artifact']:
        require(record['artifact'].get('bytes') == artifact_api.get('size_in_bytes')
                and f'sha256:{record["artifact"].get("sha256")}' == artifact_api.get('digest'),
                'intake.json artifact size or SHA-256 differs from provenance/artifact.json')


@guarded
def check_record(record, package, repo=ROOT, ref=None):
    """Check a record (a dict) against its package. Returns the lines verify prints."""
    package = Path(package)
    for name in PROVENANCE:
        require((package / 'provenance' / name).is_file() and not (package / 'provenance' / name).is_symlink(),
                f'missing provenance/{name}')
    run, _, artifact_api, _ = provenance(package)
    decision = check_shape(record, package, run)
    lines = [f'{package.name}: decision {decision}, class exploratory']
    if decision not in WITH_ZIP:
        check_without_zip(record, run, artifact_api)
        lines.append('no artifact.zip by design; run and artifact identity equal the saved API records; '
                     'criteria are as recorded and are not recomputed')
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
    check_digests(record, decision, facts['zip_digest'], facts['artifact_api'])
    check_regeneration(record, facts['run'], blocks['parameters'], facts['summary_sha256'])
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
    require(isinstance(rights, dict) and set(rights) == {'criterion', 'statement'},
            'context rights must hold "criterion" (the E8 status and observation) and "statement"')
    require(regeneration is None or (isinstance(regeneration, dict) and isinstance(regeneration.get('summary_sha256'), str)
                                     and is_text(regeneration.get('observation'))),
            'context regeneration must be null or hold at least summary_sha256 and observation')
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

# ---------------------------------------------------------------------------
# Intake of a bounded-dispatch run (#129 C4, #130 C9, #131 sweep)
#
# A run of .github/workflows/bounded-dispatch.yml leaves shard ZIPs and an aggregate
# ZIP for each attempt. Intake never trusts the aggregate: it re-runs
# `case_ledger.py aggregate` with the tool as it was at the run's head commit, over the
# downloaded ZIPs checked against the API digests, and requires the same ledger,
# accounting and summary. A confirmatory run (CONFIRM_RULES: validator-return/confirm,
# apportionment-ties/sweep) also needs its freeze commit to be a verified web-flow merge,
# an owner's go-ahead comment on the study's issue that quotes the protocol digest and the
# freeze commit and predates the run, and no earlier run of the same study and profile
# under the same protocol in which a shard started. The go-ahead must be typed by the
# owner on github.com: its first non-empty line begins with the study's prefix ("C9
# go-ahead" on #130, "Sweep go-ahead" on #131), and a comment posted through a GitHub
# App or carrying a session's "Generated by [Claude Code]" footer is refused, since
# sessions post status reports under the owner's login.
#
#   collect  RUN_ID --out DIR [--go-ahead COMMENT_ID]   read-only gh api calls
#   check    DIR                                         every check, nothing written
#   record   DIR [--out FOLDER]                          write the durable record
#   verify   FOLDER                                      re-check a committed record offline

DISPATCH_WORKFLOW = '.github/workflows/bounded-dispatch.yml'
DISPATCH_ARTIFACT = re.compile(r'^bounded-(?P<run>[0-9]+)-(?P<kind>shard-(?P<shard>[0-9]+)|aggregate)-(?P<attempt>[0-9]+)$')


@dataclass(frozen=True)
class ConfirmRule:
    """What D6 to D8 need for one confirmatory study and profile of bounded-dispatch.yml."""
    study: str
    profile: str
    folder: str        # the study folder; its protocol/v1.json is the registered protocol
    issue: int         # the issue the owner's go-ahead must be on
    prefix: str        # the go-ahead's first non-empty line begins with this
    record_dir: str    # dispatch-record's default: <folder>/<record_dir>/<run_id>/

    @property
    def title(self):
        """The run name bounded-dispatch.yml gives: 'bounded <study>/<profile> shards=N <digest>'."""
        return f'bounded {self.study}/{self.profile} '


CONFIRM_RULES = (
    ConfirmRule('validator-return', 'confirm', 'methodology/experiment-validator-return', 130, 'C9 go-ahead', 'confirmation'),
    ConfirmRule('apportionment-ties', 'sweep', 'methodology/experiment-apportionment-ties', 131, 'Sweep go-ahead', 'sweep'),
)
CONFIRM_TITLE = CONFIRM_RULES[0].title
STUDY_FOLDER = CONFIRM_RULES[0].folder
# The owner, whose go-ahead D7 requires; the same login as "owner" in .github/research-desk/people.json,
# which edition_release.py reads (a test keeps the two equal). Not the repository owner: that is the org.
OWNER_LOGIN = 'guillaumelauzier'
GO_AHEAD_PREFIX = CONFIRM_RULES[0].prefix
SESSION_FOOTER = 'Generated by [Claude Code]'
DISPATCH_PROVENANCE = ('run.json', 'jobs.json', 'artifacts.json', 'runs.json')


def confirm_rule(run, plan=None):
    """The rule for a run, from its name; a plan that names a study and profile must name the same."""
    title = run.get('display_title') or ''
    matches = [rule for rule in CONFIRM_RULES if title.startswith(rule.title)]
    if plan is not None and plan.get('study') is not None:
        named = [rule for rule in CONFIRM_RULES if (rule.study, rule.profile) == (plan['study'], plan.get('profile'))]
        require(named, f'no confirm rules for {plan["study"]}/{plan.get("profile")}; '
                       f'known: {", ".join(f"{r.study}/{r.profile}" for r in CONFIRM_RULES)}')
        require(matches == named, f'the run is named {title!r}, but the plan is for {named[0].study}/{named[0].profile}')
    require(matches, f'no confirm rules for a run named {title!r}')
    return matches[0]


def gh_json(path):
    try:
        done = subprocess.run(['gh', 'api', path], capture_output=True)
    except FileNotFoundError:
        raise IntakeError('gh is not installed') from None
    require(done.returncode == 0, f'gh api {path} failed: {done.stderr.decode(errors="replace")[:300]}')
    return done.stdout


def paged(path, key):
    """Every item of a paginated list endpoint, page by page (100 per page)."""
    items, page = [], 1
    while True:
        data = parse_json(gh_json(f'{path}{"&" if "?" in path else "?"}per_page=100&page={page}'), path)
        batch = data[key]
        items += batch
        if len(items) >= data.get('total_count', len(items)) or not batch:
            return {'total_count': len(items), key: items}
        page += 1


def dump_json(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def collect(run_id, out, go_ahead=None, repository=REPOSITORY):
    """Save the run's API records and download every bounded-<run>-* ZIP. Read-only."""
    out = Path(out)
    (out / 'zips').mkdir(parents=True, exist_ok=False)
    base = f'repos/{repository}/actions'
    run = parse_json(gh_json(f'{base}/runs/{run_id}'), 'run')
    (out / 'run.json').write_bytes(json.dumps(run, indent=2, sort_keys=True).encode() + b'\n')
    jobs = []
    for attempt in range(1, int(run['run_attempt']) + 1):
        jobs += paged(f'{base}/runs/{run_id}/attempts/{attempt}/jobs', 'jobs')['jobs']
    dump_json(out / 'jobs.json', {'total_count': len(jobs), 'jobs': jobs})
    artifacts = paged(f'{base}/runs/{run_id}/artifacts', 'artifacts')
    dump_json(out / 'artifacts.json', artifacts)
    runs = paged(f'{base}/workflows/bounded-dispatch.yml/runs', 'workflow_runs')
    dump_json(out / 'runs.json', runs)
    for artifact in artifacts['artifacts']:
        if DISPATCH_ARTIFACT.fullmatch(artifact['name']) and not artifact.get('expired'):
            (out / 'zips' / f'{artifact["name"]}.zip').write_bytes(gh_json(f'{base}/artifacts/{int(artifact["id"])}/zip'))
    rule = next((r for r in CONFIRM_RULES if run['display_title'].startswith(r.title)), None)
    earlier = [r for r in runs['workflow_runs'] if rule and r['id'] != run['id'] and r['display_title'].startswith(rule.title)]
    if earlier:
        (out / 'earlier').mkdir()
        for other in earlier:
            dump_json(out / 'earlier' / f'{other["id"]}.jobs.json',
                      paged(f'{base}/runs/{other["id"]}/jobs?filter=all', 'jobs'))
    if rule:
        head = run['head_sha']
        freeze = git('show', f'{head}:{rule.folder}/protocol/v1.json', repo=ROOT)
        require(freeze.returncode == 0, f'commit {head} is not in this clone; fetch main first')
        plan_header = None
        for artifact in sorted(artifacts['artifacts'], key=lambda a: a['name']):
            match = DISPATCH_ARTIFACT.fullmatch(artifact['name'])
            if match and match['kind'] == 'aggregate':
                with zipfile.ZipFile(out / 'zips' / f'{artifact["name"]}.zip') as bundle:
                    plan_header = json.loads(bundle.read('plan.json'))['study_header']
        require(plan_header, 'the run has no aggregate artifact with a plan')
        commit = parse_json(gh_json(f'repos/{repository}/commits/{plan_header["freeze_commit"]}'), 'freeze commit')
        dump_json(out / 'freeze-commit.json', commit)
        require(go_ahead, f'a confirm run needs --go-ahead COMMENT_ID (the owner\'s go-ahead comment on #{rule.issue})')
        dump_json(out / 'go-ahead.json', parse_json(gh_json(f'repos/{repository}/issues/comments/{int(go_ahead)}'), 'go-ahead'))
    return out


def dispatch_artifacts(folder, run):
    listing = load_json(Path(folder) / 'artifacts.json')
    require(listing.get('total_count') == len(listing['artifacts']), 'D2: artifacts.json is a partial listing')
    found = {}
    for artifact in listing['artifacts']:
        match = DISPATCH_ARTIFACT.fullmatch(artifact['name'])
        if not match:
            continue
        require(int(match['run']) == run['id'], f'D2: artifact {artifact["name"]} names another run')
        path = Path(folder) / 'zips' / f'{artifact["name"]}.zip'
        raw = read_bytes(path)
        expected = (artifact.get('digest') or '').removeprefix('sha256:')
        require(sha256(raw) == expected, f'D2: {path.name} has SHA-256 {sha256(raw)}, the API reports {expected or "none"}')
        require(len(raw) == artifact['size_in_bytes'], f'D2: {path.name} is {len(raw)} bytes, the API reports {artifact["size_in_bytes"]}')
        found[artifact['name']] = (match, raw)
    aggregates = sorted((int(m['attempt']), name) for name, (m, _) in found.items() if m['kind'] == 'aggregate')
    require(aggregates, 'D2: the run has no aggregate artifact')
    return listing, found, aggregates[-1][1]


def zip_member(raw, name):
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        return bundle.read(name)


_TREES = {}


def tree_at(head, repo):
    """A read-only checkout of the run's head commit, made once per process and removed at exit."""
    import atexit
    import tempfile
    key = (str(Path(repo).resolve()), head)
    if key not in _TREES:
        tree = Path(tempfile.mkdtemp()) / 'tree'
        added = git('worktree', 'add', '--detach', str(tree), head, repo=repo)
        require(added.returncode == 0, f'D3: cannot check out {head}: {added.stderr.decode(errors="replace")[:300]}')
        _TREES[key] = tree
        atexit.register(lambda: git('worktree', 'remove', '--force', str(tree), repo=repo))
    return _TREES[key]


def reaggregate(folder, run, plan, repo):
    """Re-run the aggregation with the tool at the run's head commit over the checked ZIPs."""
    import tempfile
    head = run['head_sha']
    tree = tree_at(head, repo)
    with tempfile.TemporaryDirectory() as work:
        arguments = plan['arguments']
        command = [sys.executable, '-I', str(tree / 'scripts/case_ledger.py'), 'aggregate',
                   '--study', plan['study'], '--profile', plan['profile'], '--shards', str(plan['shards']),
                   '--seed-start', str(arguments.get('seed_start', 0)), '--seeds', str(arguments.get('seeds', 1)),
                   '--ticks', str(arguments.get('ticks', 12)),
                   '--protocol-sha256', (plan['protocol'] or {}).get('sha256', ''),
                   '--source-commit', head, '--ref', plan['ref'], '--run-id', str(run['id']),
                   '--zips', str(Path(folder) / 'zips'), '--artifacts', str(Path(folder) / 'artifacts.json'),
                   '--out', str(Path(work) / 'out')]
        done = subprocess.run(command, capture_output=True, cwd=tree)
        out = Path(work) / 'out'
        files = {name: (out / name).read_bytes() for name in ('ledger.jsonl', 'attempts.jsonl', 'accounting.json',
                                                                'plan.json', 'summary.json') if (out / name).is_file()}
        return done.returncode, done.stderr.decode(errors='replace'), files


def first_parent_of_main(head, repo, ref):
    listed = git('rev-list', '--first-parent', ref, repo=repo)
    require(listed.returncode == 0, f'D5: cannot list the first-parent line of {ref}')
    return head in listed.stdout.decode().split()


def approver_or_owner(approver):
    """The go-ahead author D7 requires: the --approver given, else the owner (never the org that owns the repository)."""
    return approver or OWNER_LOGIN


def confirm_checks(folder, run, plan, approver):
    """D6 to D8: freeze commit, go-ahead comment, one-shot rule, by the run's ConfirmRule."""
    rule = confirm_rule(run, plan)
    header = plan['study_header'] or {}
    freeze = load_json(Path(folder) / 'freeze-commit.json')
    require(freeze['sha'] == header.get('freeze_commit'), 'D6: freeze-commit.json is not the plan\'s freeze commit')
    require((freeze.get('committer') or {}).get('login') == 'web-flow', 'D6: the freeze commit was not committed by web-flow')
    require(freeze['commit']['verification']['verified'] is True, 'D6: the freeze commit has no verified signature')
    comment = load_json(Path(folder) / 'go-ahead.json')
    body = comment['body']
    require(plan['protocol']['sha256'] in body, 'D7: the go-ahead comment does not quote the protocol digest')
    require(header['freeze_commit'] in body, 'D7: the go-ahead comment does not quote the freeze commit')
    require(comment['user']['login'] == approver, f'D7: the go-ahead comment is by {comment["user"]["login"]}, not {approver}')
    require(utc(comment['created_at'], 'go-ahead') < utc(run['created_at'], 'run'), 'D7: the go-ahead comment does not predate the run')
    # The body is read at collect time: a comment edited after the run could say anything the run then "had".
    require(not comment.get('updated_at') or utc(comment['updated_at'], 'go-ahead edit') < utc(run['created_at'], 'run'),
            'D7: the go-ahead comment was edited after the run was created')
    require(comment['issue_url'].endswith(f'/issues/{rule.issue}'), f'D7: the go-ahead comment is not on #{rule.issue}')
    app = comment.get('performed_via_github_app', 'missing')
    require(app != 'missing', 'D7: the go-ahead record lacks performed_via_github_app; collect it again with gh api')
    require(app is None, f'D7: the go-ahead comment was posted through the GitHub App {(app or {}).get("slug")!r}, '
                         'not typed by the owner on github.com')
    require(SESSION_FOOTER not in body, f'D7: the go-ahead comment carries a session\'s "{SESSION_FOOTER}" footer')
    first = next((line.strip() for line in body.splitlines() if line.strip()), '')
    require(first.startswith(rule.prefix), f'D7: the go-ahead comment\'s first line does not begin with "{rule.prefix}"')
    runs = load_json(Path(folder) / 'runs.json')
    require(runs.get('total_count') == len(runs['workflow_runs']), 'D8: runs.json is a partial listing')
    earlier = [r for r in runs['workflow_runs'] if r['display_title'].startswith(rule.title)
               and plan['protocol']['sha256'] in r['display_title'] and r['id'] != run['id']
               # Created in the same second: the lower run ID (GitHub assigns them in order) is the earlier run.
               and (utc(r['created_at'], 'run'), int(r['id'])) < (utc(run['created_at'], 'run'), int(run['id']))]
    for other in earlier:
        jobs = load_json(Path(folder) / 'earlier' / f'{other["id"]}.jobs.json')['jobs']
        started = [job['name'] for job in jobs if job['name'].startswith('shard') and job.get('started_at')]
        require(not started, f'D8: earlier confirm run {other["id"]} started a shard ({", ".join(started)}); this run is a replication')
    return {'D6': f'freeze commit {header["freeze_commit"]} is a web-flow commit with a verified signature',
            'D7': (f'go-ahead comment {comment["id"]} by {approver} on #{rule.issue}, typed on github.com (no app, no session footer), '
                   f'begins "{rule.prefix}", quotes the protocol digest and the freeze commit, and was posted and last edited before the run'),
            'D8': f'{len(earlier)} earlier confirm run(s) under this protocol, none with a started shard'}


@guarded
def dispatch_check(folder, repo=ROOT, ref=None, approver=None):
    folder = Path(folder)
    run = load_json(folder / 'run.json')
    require(run['event'] == 'workflow_dispatch', f'D1: the run was triggered by {run["event"]}, not workflow_dispatch')
    require(run['path'] == DISPATCH_WORKFLOW, f'D1: the run is of {run["path"]}, not {DISPATCH_WORKFLOW}')
    require(run['triggering_actor']['type'] == 'User', 'D1: the run was not triggered by a person')
    require(run['repository']['full_name'] == REPOSITORY, f'D1: the run belongs to {run["repository"]["full_name"]}')
    checks = {'D1': f'run {run["id"]}: workflow_dispatch of {DISPATCH_WORKFLOW} by {run["triggering_actor"]["login"]}'}
    listing, found, aggregate_name = dispatch_artifacts(folder, run)
    checks['D2'] = f'{len(found)} bounded-{run["id"]} artifacts match their API digests and sizes'
    aggregate = found[aggregate_name][1]
    plan = json.loads(zip_member(aggregate, 'plan.json'))
    accounting = json.loads(zip_member(aggregate, 'accounting.json'))
    require(accounting['complete'] is True and accounting['failed'] == 0 and accounting['missing'] == 0,
            f'D3: the run\'s accounting is not complete: {accounting.get("problems")}')
    require(plan['source_commit'] == run['head_sha'], 'D3: the plan was made at another commit than the run\'s head')
    code, errors, files = reaggregate(folder, run, plan, repo)
    require(code == 0, f'D3: re-aggregation refused: {errors.strip()[-500:]}')
    for name in ('ledger.jsonl', 'accounting.json', 'plan.json', 'summary.json'):
        ours = files.get(name)
        theirs = zip_member(aggregate, name)
        if name == 'accounting.json':
            # The size of the aggregate's own ZIP depends on the runner's zip tool, not on the cases.
            ours, theirs = ({k: v for k, v in json.loads(x).items() if k != 'aggregate_compressed_bytes'} for x in (ours, theirs))
        require(ours == theirs, f'D3: re-aggregation gives a different {name} than artifact {aggregate_name}')
    checks['D3'] = (f're-aggregation at {run["head_sha"][:12]} reproduces ledger, accounting, plan and summary: '
                    f'planned {accounting["planned"]} = completed {accounting["completed"]} + censored {accounting["censored"]}')
    ref = main_ref(repo, ref)
    on_main = first_parent_of_main(run['head_sha'], repo, ref)
    if plan['ref'] == 'refs/heads/main' or plan['class'] == 'confirmatory':
        require(plan['ref'] == 'refs/heads/main' and on_main, f'D5: {run["head_sha"]} is not on the first-parent line of {ref}')
    checks['D5'] = f'head {run["head_sha"][:12]} {"is" if on_main else "is not"} on the first-parent line of {ref}'
    summary = json.loads(files['summary.json'])
    require(all(summary.get('checks', {}).values()), f'D9: a study check failed: {summary.get("checks")}')
    checks['D9'] = f'study checks true: {sorted(summary.get("checks", {}))}'
    if plan['class'] == 'confirmatory':
        checks.update(confirm_checks(folder, run, plan, approver_or_owner(approver)))
    return {'run': run, 'plan': plan, 'accounting': accounting, 'files': files, 'summary': summary,
            'aggregate': aggregate_name, 'checks': dict(sorted(checks.items()))}


def default_record_folder(plan, run, repo=ROOT):
    """<study folder>/<record_dir>/<run_id>/ for a confirmatory run with confirm rules; anything else needs --out."""
    rules = [r for r in CONFIRM_RULES if (r.study, r.profile) == (plan['study'], plan['profile'])]
    require(plan['class'] == 'confirmatory' and rules, 'record needs --out except for a confirmatory run with confirm rules')
    return Path(repo) / rules[0].folder / rules[0].record_dir / str(run['id'])


def dispatch_record(folder, out=None, repo=ROOT, ref=None, approver=None):
    result = dispatch_check(folder, repo, ref, approver)
    run, plan, summary = result['run'], result['plan'], result['summary']
    out = Path(out) if out is not None else default_record_folder(plan, run, repo)
    require(not out.exists(), f'{out} already exists')
    (out / 'provenance').mkdir(parents=True)
    files = result['files']
    for name in ('ledger.jsonl', 'attempts.jsonl', 'accounting.json'):
        (out / name).write_bytes(files[name])
    ledger = {row['case_id']: row for row in map(json.loads, files['ledger.jsonl'].decode().splitlines())}
    # A study summary may list per-case outcomes (validator-return does); otherwise the ledger is the outcome list.
    outcomes = summary.get('outcomes') or [{'case_id': row['case_id'], 'status': row['status'], 'trace_sha256': row['output_sha256']}
                                           for row in ledger.values()]
    require(all(ledger[row['case_id']]['output_sha256'] == row['trace_sha256'] for row in outcomes),
            'an outcome digest differs from its ledger row')
    (out / 'outcomes.jsonl').write_text(''.join(json.dumps(row, sort_keys=True) + '\n' for row in outcomes), encoding='utf-8')
    header = plan.get('study_header') or {}
    dump_json(out / 'receipt.json', {
        'run_id': run['id'], 'run_attempt': run['run_attempt'], 'head_sha': run['head_sha'], 'study': plan['study'],
        'profile': plan['profile'], 'class': plan['class'], 'plan_sha256': plan['plan_sha256'], 'protocol': plan['protocol'],
        'freeze_commit': header.get('freeze_commit'), 'block_seeds': header.get('block_seeds'), 'h4': summary.get('h4'),
        'aggregate_artifact': result['aggregate']})
    for name in DISPATCH_PROVENANCE + ('freeze-commit.json', 'go-ahead.json'):
        if (Path(folder) / name).is_file():
            (out / 'provenance' / name).write_bytes(read_bytes(Path(folder) / name))
    if (Path(folder) / 'earlier').is_dir():
        (out / 'provenance' / 'earlier').mkdir()
        for path in sorted((Path(folder) / 'earlier').glob('*.jobs.json')):
            (out / 'provenance' / 'earlier' / path.name).write_bytes(read_bytes(path))
    dump_json(out / 'intake.json', {'schema_version': SCHEMA_VERSION, 'run_id': run['id'], 'checks': result['checks'],
                                    'decision': 'pending_review', 'reviewer': None,
                                    'note': 'Owner review pending; no second editor exists. decision stays pending_review '
                                            'until the owner approves the intake PR.'})
    return out, result['checks']


@guarded
def dispatch_verify(record_folder, repo=ROOT, ref=None):
    """Offline re-check of a committed record: provenance, ledger, outcomes and the confirm rules."""
    record_folder = Path(record_folder)
    receipt = load_json(record_folder / 'receipt.json')
    run = load_json(record_folder / 'provenance' / 'run.json')
    require(run['id'] == receipt['run_id'] and run['head_sha'] == receipt['head_sha'], 'receipt and run record disagree')
    require(record_folder.name == str(run['id']) or record_folder.name.endswith(f'-{run["id"]}'),
            f'the folder name {record_folder.name!r} does not end in the run ID {run["id"]}')
    accounting = load_json(record_folder / 'accounting.json')
    require(accounting['complete'] is True and accounting['plan_sha256'] == receipt['plan_sha256'], 'accounting is incomplete or of another plan')
    ledger = {row['case_id']: row for row in map(json.loads, read_text(record_folder / 'ledger.jsonl').splitlines())}
    require(len(ledger) == accounting['planned'], 'the ledger does not hold every planned case')
    outcomes = [json.loads(line) for line in read_text(record_folder / 'outcomes.jsonl').splitlines()]
    require(len(outcomes) == len(ledger) and all(ledger[o['case_id']]['output_sha256'] == o['trace_sha256'] for o in outcomes),
            'outcomes and ledger disagree')
    lines = [f'{record_folder}: run {run["id"]}, {len(ledger)} cases, accounting complete']
    # A run named as a confirmatory study/profile is held to that rule, whatever its receipt claims: the receipt
    # must say confirmatory and name the same study and profile, and the record must sit in the rule's folder.
    rule = next((r for r in CONFIRM_RULES if (run.get('display_title') or '').startswith(r.title)), None)
    if rule:
        require(receipt['class'] == 'confirmatory',
                f'the run is for {rule.study}/{rule.profile}, but its receipt says class {receipt["class"]!r}')
        require((receipt.get('study'), receipt.get('profile')) == (rule.study, rule.profile),
                f'the run is for {rule.study}/{rule.profile}, but its receipt names '
                f'{receipt.get("study")}/{receipt.get("profile")}')
        expected = f'{rule.folder}/{rule.record_dir}/{run["id"]}'
        require(record_folder.resolve().as_posix().endswith('/' + expected),
                f'{rule.study}/{rule.profile} records belong in {expected}/, not {record_folder.resolve()}')
    if receipt['class'] == 'confirmatory':
        ref = main_ref(repo, ref)
        require(first_parent_of_main(run['head_sha'], repo, ref), f'D5: {run["head_sha"]} is not on the first-parent line of {ref}')
        plan = {'study_header': {'freeze_commit': receipt['freeze_commit']}, 'protocol': receipt['protocol'],
                'study': receipt['study'], 'profile': receipt['profile']}
        lines += [f'{key}: {value}' for key, value in confirm_checks(record_folder / 'provenance', run, plan,
                                                                      approver_or_owner(None)).items()]
    return lines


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
    dc = sub.add_parser('dispatch-collect', help='save a bounded-dispatch run\'s API records and ZIPs (read-only)')
    dc.add_argument('run_id', type=int)
    dc.add_argument('--out', type=Path, required=True)
    dc.add_argument('--go-ahead', type=int, help='confirm runs: ID of the owner\'s go-ahead comment, typed on github.com: '
                    + '; '.join(f'"{r.prefix}" on #{r.issue} for {r.study}/{r.profile}' for r in CONFIRM_RULES))
    dk = sub.add_parser('dispatch-check', help='check a collected bounded-dispatch run; writes nothing')
    dr = sub.add_parser('dispatch-record', help='check, then write the durable record')
    dr.add_argument('--out', type=Path, help='record folder (default for a confirmatory run: '
                    + ', '.join(f'{r.folder}/{r.record_dir}/<run_id>/' for r in CONFIRM_RULES) + ')')
    for p in (dk, dr):
        p.add_argument('folder', type=Path)
        p.add_argument('--approver', help=f'login of the go-ahead author (default: {OWNER_LOGIN}, the owner in .github/research-desk/people.json)')
    dv = sub.add_parser('dispatch-verify', help='re-check committed dispatch records offline')
    dv.add_argument('records', nargs='+', type=Path)
    for p in (v, r, dk, dr, dv):
        p.add_argument('--repo', type=Path, default=ROOT, help='git checkout that holds the run head commits')
        p.add_argument('--main-ref', default=None,
                       help='ref that stands for main in E3 (default: origin/main, else main)')
    args = parser.parse_args(argv)
    try:
        if args.command == 'dispatch-collect':
            print(collect(args.run_id, args.out, args.go_ahead))
            return 0
        if args.command == 'dispatch-check':
            for key, value in dispatch_check(args.folder, args.repo, args.main_ref, args.approver)['checks'].items():
                print(f'{key}: {value}')
            return 0
        if args.command == 'dispatch-record':
            out, checks = dispatch_record(args.folder, args.out, args.repo, args.main_ref, args.approver)
            for key, value in checks.items():
                print(f'{key}: {value}')
            print(f'recorded in {out}')
            return 0
        if args.command == 'dispatch-verify':
            for folder in args.records:
                for line in dispatch_verify(folder, args.repo, args.main_ref):
                    print(line)
            return 0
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
