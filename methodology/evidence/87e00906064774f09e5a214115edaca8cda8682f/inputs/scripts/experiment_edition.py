#!/usr/bin/env python3
"""Build, verify, digest, index and release research editions (A11b, #126). Standard library only.

    experiment_edition.py build --study S --version M.m --source SHA [--rehearsal] [options]
    experiment_edition.py verify MANIFEST [--for-release]
    experiment_edition.py digest MANIFEST [--check]
    experiment_edition.py index [--check]
    experiment_edition.py release MANIFEST --record DIR

A research edition is one (study, MAJOR.MINOR) manifest at
methodology/editions/<study>/v<M>.<m>/edition.json. It pins a protocol
version, the evidence package archived for one source commit, the article and
claims bytes in that package, and the runs that produced it. `edition` is the
digest-covered section; `edition_digest` is the SHA-256 of its canonical JSON
(methodology/schemas/README.md); `release` is filled once, at promotion, and
never changes the digest.

`build` derives every field from the repository, the package, its receipt and
the committed Actions records in the edition's provenance/runs/<id>.json
(written by scripts/collect_run_record.py): the primary run's, and one for each
registered dispatch given with --dispatch ROLE RUN_ID NOTE. The only
hand-typed inputs are the --dispatch NOTE, the --deviation text, the
--supersedes NOTICE and the --case-counts RESULT_FIELD name (whose per-cell
counts build reads and verify re-derives); verify checks that a note is
present, not what it says.
The same inputs give byte-identical output.

`verify` applies the rules of the #126 plan ("What experiment_edition.py
verify rejects", 1 to 9) plus the K4 and K9 additions and the slip rule of
owner decision 14. A released edition is held to its own package, never to
today's checker (design decision 6); for a candidate the current checker runs
too and a difference is reported as a warning. A candidate whose article or
claims.json has changed since it was built is reported as stale: a warning for
plain verify, a problem for verify --for-release (the release gate). Checks that
read git history pass trivially on a history that does not reach the commits
they need, as in a one-commit replay checkout.

`index` writes _data/research_editions.json, derived from the manifests. Each
study's entry carries the fields scripts/edition_gate.py reads (version,
edition_digest, package, status) for its current edition, and `versions` for
every edition of the study.

`release` writes the `release` section from the record the promote job of
.github/workflows/research-release.yml uploads (release-section.json,
approval.json, approval.sigstore.json, SHA256SUMS), copies the last three
into the edition's release/ folder, marks a superseded edition, and rewrites
the index. It refuses a rehearsal edition, an exploratory edition, a section
that cites another digest, a manifest that already has a different release
section, and an unpublished release.
"""
import argparse
from datetime import datetime, timedelta, timezone
from fractions import Fraction
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment_evidence as evidence  # noqa: E402
import edition_release as release_tools  # noqa: E402  (B8's canonical JSON, package and protocol checks)

ROOT = Path(__file__).resolve().parents[1]
INDEX = '_data/research_editions.json'
EDITION_SCHEMA = 'methodology/schemas/edition.schema.json'
PROTOCOL_SCHEMA = 'methodology/schemas/protocol.schema.json'
MANIFEST_PATH = re.compile(r'methodology/editions/([a-z0-9]+(?:-[a-z0-9]+)*)/v((?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*))/edition\.json')
PROTOCOL_PATH = re.compile(r'methodology/([a-z0-9]+(?:-[a-z0-9]+)*)/protocol/v([1-9][0-9]*)\.json')
RECORD_FILES = ('approval.json', 'approval.sigstore.json', release_tools.SUMS)
# Owner decision 14 (#123): a release published more than this many days after the article's `date:` needs a
# new minor version with the corrected date. The owner set the number at seven.
SLIP_DAYS = 7
# Owner decisions: while no second editor exists, the owner may approve, and be the methods reviewer of, their own
# article. The record then says so: independent false and these exact disclosures (fields agreed with the release
# tooling, edition_release.py).
PEOPLE = '.github/research-desk/people.json'
APPROVAL_DISCLOSURE = 'approved by the author as owner; no independent approver'
REVIEW_DISCLOSURE = 'reviewed by the author as owner; no independent reviewer'
SOURCE_CODE = re.compile(r'[^/]+\.(?:py|go|mod|sum)')
STATUSES = ('rehearsal', 'candidate', 'released', 'superseded', 'withdrawn')


class EditionError(ValueError):
    pass


# ---------------------------------------------------------------- small helpers

def sha256(raw):
    return release_tools.sha256(raw)


def pretty(value):
    return release_tools.pretty(value)


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'), parse_constant=evidence.reject_constant)


def git(root, *args):
    """Text output of a git command, or None when git or the history cannot answer."""
    try:
        result = subprocess.run(['git', *args], cwd=root, capture_output=True, text=True)
    except OSError:
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def changed_by(root, commit):
    """Every path a commit changes against its first parent: both sides of a move, and names as they are (#280)."""
    listing = ('--name-only', '--no-renames', '-z')
    parent = git(root, 'rev-parse', '--verify', '--quiet', f'{commit}^1')
    names = (git(root, 'diff', *listing, parent, commit) if parent else
             git(root, 'diff-tree', '--root', '-r', *listing, '--no-commit-id', commit)) or ''
    return [name for name in names.split('\0') if name]


def has_commit(root, commit):
    return bool(commit) and git(root, 'cat-file', '-e', f'{commit}^{{commit}}') is not None


def is_ancestor(root, older, newer):
    try:
        return subprocess.run(['git', 'merge-base', '--is-ancestor', older, newer], cwd=root,
                              capture_output=True).returncode == 0
    except OSError:
        return False


def utc(text):
    """An RFC 3339 time as an aware datetime."""
    return datetime.fromisoformat(text.replace('Z', '+00:00'))


def people_at(root, commit=None):
    """people.json at a commit (the working tree when the commit is absent or lacks the file); {} if none."""
    if commit and has_commit(root, commit):
        text = git(root, 'show', f'{commit}:{PEOPLE}')
        if text is not None:
            return json.loads(text)
    path = Path(root) / PEOPLE
    return read_json(path) if path.is_file() else {}


def author_rule(label, role, decision, person, authors, disclosure, people):
    """The author rule for one decision: never an author, except the owner while no second editor exists.

    The record must then read independent false with the exact disclosure. people is people.json as it stood
    when release was first set ({} when absent); when it names an owner, the person must be that owner and
    second_editors must have been empty.
    """
    independent = decision.get('independent', True)
    stated = decision.get('disclosure')
    if person not in authors:
        if independent is not True or stated is not None:
            return [f'rule 9: release.{label} records independent false or a disclosure, but {role} {person} is not '
                    'an author']
        return []
    if independent is not False or stated != disclosure:
        return [f'rule 9: {role} {person} is an author; only the owner, while no second editor exists, may be, '
                f'recorded with independent false and the disclosure {disclosure!r}']
    if people:
        if people.get('owner') != person:
            return [f'rule 9: {role} {person} is an author and not the owner named in {PEOPLE}']
        if people.get('second_editors'):
            return [f'rule 9: {role} {person} is an author, but {PEOPLE} names second editor(s) '
                    f'{people["second_editors"]}; the owner exception holds only while there is none']
    return []


def committed_at(root, commit):
    stamp = git(root, 'show', '-s', '--format=%ct', commit)
    return datetime.fromtimestamp(int(stamp), timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def first_parent_adding(root, path):
    """The oldest commit on HEAD's first-parent line that adds path (merges compared with their first parent)."""
    found = git(root, 'log', '--first-parent', '-m', '--diff-filter=A', '--format=%H', 'HEAD', '--', path)
    return found.splitlines()[-1] if found else None


def manifest_path(study, version):
    return f'{release_tools.edition_folder(study, version)}/edition.json'


def manifests(root):
    found = []
    for path in sorted(Path(root).glob('methodology/editions/*/v*/edition.json')):
        relative = path.relative_to(root).as_posix()
        match = MANIFEST_PATH.fullmatch(relative)
        if match:
            found.append((match.group(1), match.group(2), relative))
    return found


def version_key(version):
    major, minor = version.split('.')
    return int(major), int(minor)


def front_matter_date(raw):
    """The `date:` of an article's front matter as a UTC date, or None."""
    text = raw.decode('utf-8', 'replace')
    if not text.startswith('---'):
        return None
    head = text.split('\n---', 1)[0]
    match = re.search(r'^date:\s*["\']?([0-9]{4}-[0-9]{2}-[0-9]{2})(?:[ T]([0-9]{2}:[0-9]{2}(?::[0-9]{2})?))?'
                      r'\s*([+-][0-9]{2}:?[0-9]{2}|Z)?', head, re.MULTILINE)
    if not match:
        return None
    day, clock, offset = match.group(1), match.group(2) or '00:00:00', match.group(3) or '+00:00'
    if len(clock) == 5:
        clock += ':00'
    if offset != 'Z' and ':' not in offset:
        offset = offset[:3] + ':' + offset[3:]
    return utc(f'{day}T{clock}{"+00:00" if offset == "Z" else offset}')


def current_article(root, slug):
    """The article of a slug in the working tree: its draft, or its one post."""
    draft = Path(root) / '_drafts' / f'{slug}.md'
    posts = sorted(Path(root).glob(f'_posts/*-{slug}.md'))
    found = ([draft] if draft.is_file() else []) + posts
    return found[0] if len(found) == 1 else None


def denominator_value(result, field):
    return evidence.exact_number(evidence.lookup(result, field))


def case_counts(result, field, planned):
    """(completed, censored) summed from a result field mapping each cell to integer completed, censored and trials.

    Opt-in (build --case-counts): the protocol schema has no machine-readable censored count, so an edition names the
    field whose per-cell counts its enumerated ledger records. Each cell must satisfy completed + censored = trials,
    and the trials must sum to the protocol's planned_cases."""
    try:
        cells = evidence.lookup(result, field)
    except (KeyError, IndexError, TypeError, ValueError) as error:
        raise EditionError(f'case counts field {field} is not in the result ({type(error).__name__}: {error})') from None
    if not isinstance(cells, dict) or not cells:
        raise EditionError(f'case counts field {field} is not a non-empty mapping of cells')
    completed = censored = trials = 0
    for name, cell in sorted(cells.items()):
        counts = [cell.get(key) if isinstance(cell, dict) else None for key in ('completed', 'censored', 'trials')]
        if any(type(value) is not int or value < 0 for value in counts):
            raise EditionError(f'case counts field {field}.{name} needs non-negative integer completed, censored and '
                               'trials')
        if counts[0] + counts[1] != counts[2]:
            raise EditionError(f'case counts field {field}.{name}: completed {counts[0]} + censored {counts[1]} is not '
                               f'trials {counts[2]}')
        completed, censored, trials = completed + counts[0], censored + counts[1], trials + counts[2]
    if trials != planned:
        raise EditionError(f'case counts field {field} sums to {trials} trials; the protocol plans {planned} cases')
    return completed, censored


# ---------------------------------------------------------------- digest

def edition_digest(manifest):
    return release_tools.edition_digest(manifest)


# ---------------------------------------------------------------- build

def primary_run(root, receipt, provenance):
    """runs[] entry and dates for the run that archived the package, from the committed Actions record.

    The record must be the record of that run (its run_id and the id of every attempt listed), only artifacts
    whose workflow_run is that run are listed, and a malformed record is an EditionError, never a traceback.
    """
    run_id, attempt = str(receipt.get('run_id')), str(receipt.get('attempt'))
    if not RUN_ID.fullmatch(run_id) or not ATTEMPT_KEY.fullmatch(attempt):
        raise EditionError(f'the package receipt names run {receipt.get("run_id")!r} attempt '
                           f'{receipt.get("attempt")!r}, which is not a run id and attempt number')
    attempt = int(attempt)
    path = Path(provenance) / 'runs' / f'{run_id}.json'
    if not path.is_file():
        raise EditionError(f'{path} is absent: save the Actions record of run {run_id} first with '
                           f'scripts/collect_run_record.py {run_id} --repository OWNER/REPO --out {provenance}')
    try:
        record = read_json(path)
    except ValueError as error:
        raise EditionError(f'{path} is not JSON: {error}') from None
    try:
        return _primary_entries(path, record, receipt, run_id, attempt)
    except EditionError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise EditionError(f'{path} is not a well-formed Actions record: {type(error).__name__}: {error}') from None


def _primary_entries(path, record, receipt, run_id, attempt):
    if not isinstance(record, dict):
        raise EditionError(f'{path} is not a JSON object')
    if str(record.get('run_id')) != run_id:
        raise EditionError(f'{path} is the record of run {record.get("run_id")!r}, not run {run_id}')
    attempts = record.get('attempts')
    if not isinstance(attempts, dict):
        raise EditionError(f'{path} records no attempt')
    bad = sorted(str(key) for key in attempts if not ATTEMPT_KEY.fullmatch(str(key)))
    if bad:
        raise EditionError(f'{path} has attempt key(s) {bad} that are not attempt numbers')
    for key, found in attempts.items():
        if not isinstance(found, dict):
            raise EditionError(f'{path}: attempt {key} is not an object')
        if str(found.get('id')) != run_id:
            raise EditionError(f'{path}: attempt {key} is of run {found.get("id")!r}, not run {run_id}')
    for n in range(1, attempt + 1):
        if str(n) not in attempts:
            raise EditionError(f'{path} has no attempt {n}')
    found = attempts[str(attempt)]
    jobs = (record.get('jobs') or {}).get(str(attempt)) or []
    labels = sorted({label for job in jobs if job.get('name') == 'reproduce' for label in job.get('labels') or []})
    host = {'kind': 'github_hosted', **({'runner': labels[0]} if len(labels) == 1 else {})}
    started, completed = found.get('run_started_at'), found.get('updated_at')
    if found.get('head_sha') != receipt['source_commit']:
        raise EditionError(f'run {run_id} attempt {attempt} ran at {found.get("head_sha")}, the package was built '
                           f'from {receipt["source_commit"]}')
    entry = {'run_id': run_id, 'attempt': attempt, 'event': found.get('event'),
             'actor': (found.get('actor') or {}).get('login'), 'host': host,
             'workflow_sha': receipt.get('workflow_sha') or found.get('head_sha'),
             'source_commit': receipt['source_commit'], 'started_at': started, 'completed_at': completed,
             'conclusion': found.get('conclusion'), 'role': 'primary', 'receipt_sha256': None,
             'artifacts': [], 'note': ''}
    artifacts_in = record.get('artifacts') or []
    if not isinstance(artifacts_in, list) or not all(isinstance(a, dict) for a in artifacts_in):
        raise EditionError(f'{path}: artifacts is not a list of objects')
    artifacts = [{'name': a['name'], 'id': a['id'], 'zip_sha256': (a.get('digest') or '').removeprefix('sha256:') or None,
                  'bytes': a['size_in_bytes'], 'expires_at': a['expires_at']}
                 for a in artifacts_in if str((a.get('workflow_run') or {}).get('id')) == run_id]
    entry['artifacts'] = [a for a in artifacts if a['zip_sha256']]
    earlier = [{**entry, 'attempt': n, 'role': 'failed_attempt', 'receipt_sha256': None, 'artifacts': [],
                'event': attempts[str(n)].get('event'),
                'actor': (attempts[str(n)].get('actor') or {}).get('login'),
                'started_at': attempts[str(n)].get('run_started_at'),
                'completed_at': attempts[str(n)].get('updated_at'),
                'conclusion': attempts[str(n)].get('conclusion'),
                'note': f'attempt {n} of run {run_id}; the package was archived by attempt {attempt}'}
               for n in range(1, attempt)]
    return earlier, entry


# Roles of registered dispatches (#130): the runs of a bounded-dispatch profile under the protocol, listed beside
# the primary run that archived the package. Each needs a note and its own committed Actions record.
DISPATCH_ROLES = ('grid', 'confirmation')


ATTEMPT_KEY = RUN_ID = re.compile(r'[1-9][0-9]*')


def dispatch_runs(provenance, role, run_id, note):
    """runs[] entries, one per attempt, for a registered dispatch, from its committed Actions record.

    The record must be the record of run_id (its run_id and every attempt's id), and only artifacts whose
    workflow_run is that run are listed. Any malformed record is an EditionError, never a traceback.
    """
    if role not in DISPATCH_ROLES:
        raise EditionError(f'dispatch role {role!r} is not one of {list(DISPATCH_ROLES)}')
    if not RUN_ID.fullmatch(str(run_id)):
        raise EditionError(f'dispatch run id {run_id!r} is not a GitHub Actions run id')
    if not (note or '').strip():
        raise EditionError(f'dispatch run {run_id} ({role}) needs a note')
    path = Path(provenance) / 'runs' / f'{run_id}.json'
    if not path.is_file():
        raise EditionError(f'{path} is absent: save the Actions record of run {run_id} first with '
                           f'scripts/collect_run_record.py {run_id} --repository OWNER/REPO --out {provenance}')
    try:
        record = read_json(path)
    except ValueError as error:
        raise EditionError(f'{path} is not JSON: {error}') from None
    try:
        return _dispatch_entries(path, record, role, str(run_id), note.strip())
    except EditionError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as error:
        raise EditionError(f'{path} is not a well-formed Actions record: {type(error).__name__}: {error}') from None


def _dispatch_entries(path, record, role, run_id, note):
    if not isinstance(record, dict):
        raise EditionError(f'{path} is not a JSON object')
    if str(record.get('run_id')) != run_id:
        raise EditionError(f'{path} is the record of run {record.get("run_id")!r}, not run {run_id}')
    attempts = record.get('attempts')
    if not isinstance(attempts, dict) or not attempts:
        raise EditionError(f'{path} records no attempt')
    bad = sorted(str(key) for key in attempts if not ATTEMPT_KEY.fullmatch(str(key)))
    if bad:
        raise EditionError(f'{path} has attempt key(s) {bad} that are not attempt numbers')
    artifacts_in = record.get('artifacts') or []
    if not isinstance(artifacts_in, list) or not all(isinstance(a, dict) for a in artifacts_in):
        raise EditionError(f'{path}: artifacts is not a list of objects')
    for artifact in artifacts_in:
        missing = [k for k in ('name', 'id', 'size_in_bytes', 'expires_at')
                   if str((artifact.get('workflow_run') or {}).get('id')) == run_id and k not in artifact]
        if missing:
            raise EditionError(f'{path}: an artifact of run {run_id} lacks {missing}')
    entries = []
    for number in sorted(int(key) for key in attempts):
        found = attempts[str(number)]
        if not isinstance(found, dict):
            raise EditionError(f'{path}: attempt {number} is not an object')
        if str(found.get('id')) != run_id:
            raise EditionError(f'{path}: attempt {number} is of run {found.get("id")!r}, not run {run_id}')
        artifacts = [{'name': a['name'], 'id': a['id'], 'zip_sha256': a['digest'].removeprefix('sha256:'),
                      'bytes': a['size_in_bytes'], 'expires_at': a['expires_at']}
                     for a in artifacts_in
                     if str((a.get('workflow_run') or {}).get('id')) == run_id and a.get('digest')
                     and str(a.get('name', '')).endswith(f'-{number}')]
        entries.append({'run_id': run_id, 'attempt': number, 'event': found.get('event'),
                        'actor': (found.get('actor') or {}).get('login'), 'host': {'kind': 'github_hosted'},
                        'workflow_sha': found.get('head_sha'), 'source_commit': found.get('head_sha'),
                        'started_at': found.get('run_started_at'), 'completed_at': found.get('updated_at'),
                        'conclusion': found.get('conclusion'), 'role': role, 'receipt_sha256': None,
                        'artifacts': artifacts, 'note': note})
    return entries


def analysis_scripts(study, receipt):
    """The study's own code files among the package's hashed inputs."""
    return [{'path': path, 'sha256': digest} for path, digest in sorted(receipt['inputs'].items())
            if path.startswith(f'methodology/{study}/') and SOURCE_CODE.fullmatch(path.split('/', 2)[2])]


def primary_claims(claims, records, package):
    """article.primary: every primary claim of claims.json with the value the package's receipt verified."""
    primary = []
    for name in claims['primary']:
        record = next((r for r in records if r['claim'] == name), None)
        if record is None:
            raise EditionError(f'primary claim {name} has no verified record in {package}')
        primary.append({'claim': name, 'field': record['field'], 'expected': record['expected']})
    return primary


def analysis_command(study):
    return f'python3 scripts/run_experiments.py --study {study}'


def replay_command(package, study):
    return f'python3 scripts/replay_experiment_evidence.py {package} --study {study}'


def build(root, study, version, source, rehearsal=False, protocol_version=None, provenance=None,
          supersedes=None, deviations=(), raw_data=(), case_ledger=None, dispatches=(), case_counts_field=None):
    """The manifest for one edition, derived from the repository at its current state."""
    root = Path(root)
    if not release_tools.STUDY.fullmatch(study) or not release_tools.VERSION.fullmatch(version):
        raise EditionError(f'study {study!r} or version {version!r} is malformed')
    if not release_tools.HEX40.fullmatch(source or ''):
        raise EditionError(f'source must be a full 40-hex commit, got {source!r}')
    folder = release_tools.edition_folder(study, version)
    own = root / folder / 'provenance'
    provenance = Path(provenance) if provenance else own
    if dispatches and provenance.resolve() != own.resolve():
        raise EditionError(f'--dispatch reads Actions records from the edition\'s own {folder}/provenance/, which '
                           f'verify checks; save them there instead of {provenance}')
    package = f'methodology/evidence/{source}'
    receipt_path = root / package / 'receipt.json'
    if not receipt_path.is_file():
        raise EditionError(f'{package} is not archived in this checkout')
    receipt = read_json(receipt_path)
    results = [r for r in receipt['results'] if r['study'] == study]
    if len(results) != 1:
        raise EditionError(f'{package}: study {study} is absent')
    entry = results[0]

    # Protocol: the newest version unless one is named, and where it was registered.
    versions = sorted(int(m.group(2)) for p in root.glob(f'methodology/{study}/protocol/v*.json')
                      if (m := PROTOCOL_PATH.fullmatch(p.relative_to(root).as_posix())))
    if not versions:
        raise EditionError(f'methodology/{study}/protocol/ holds no registered protocol')
    number = protocol_version or versions[-1]
    protocol_relative = f'methodology/{study}/protocol/v{number}.json'
    protocol_raw = (root / protocol_relative).read_bytes()
    protocol = json.loads(protocol_raw)
    registered = first_parent_adding(root, protocol_relative)
    if registered is None:
        raise EditionError(f'{protocol_relative} has not reached the first-parent history of HEAD')
    registration_package = f'methodology/evidence/{registered}'
    if not (root / registration_package / 'receipt.json').is_file():
        raise EditionError(f'{registration_package}, the package for the registering commit, is not archived')
    registration_receipt = read_json(root / registration_package / 'receipt.json')
    archive_commit = first_parent_adding(root, f'{package}/manifest.json')
    if archive_commit is None:
        raise EditionError(f'{package} has not reached the first-parent history of HEAD')

    # Result, article and claims: the package's copies.
    result_relative = f'results/{study}.json'
    result_raw = (root / package / result_relative).read_bytes()
    result = json.loads(result_raw, parse_float=evidence.Decimal)
    inputs = root / package / 'inputs'
    claims_relative = f'methodology/{study}/claims.json'
    claims = json.loads((inputs / claims_relative).read_bytes())
    coverage = evidence.verify_article(inputs, study, result)
    records = entry['verified_article_values']
    primary = primary_claims(claims, records, package)
    article_path = coverage['article']
    article = {'slug': claims['article_slug'] or study, 'source_path': article_path,
               'sha256': receipt['inputs'][article_path] if article_path else None,
               'claims_sha256': receipt['inputs'][claims_relative], 'status': claims['status'],
               'primary': primary, 'bindings': len(records),
               'unmarked_body_numerals': coverage['unmarked_body_numerals']}

    # Cases: an enumerated study completes every planned case; a ledger file is counted.
    metric, inclusion = protocol['primary_metric'], protocol['inclusion']
    denominator = denominator_value(result, metric['denominator_field'])
    ledger = {'kind': 'enumerated', 'path': None, 'sha256': None, 'planned': inclusion['planned_cases'],
              'completed': inclusion['planned_cases'], 'censored': 0, 'failed': 0, 'missing': 0, 'excluded': [],
              'result_denominator_field': metric['denominator_field'],
              'result_denominator': int(denominator) if denominator.denominator == 1 else str(denominator)}
    if case_counts_field and case_ledger:
        raise EditionError('--case-counts records an enumerated ledger; it cannot be combined with --case-ledger')
    if case_counts_field:
        completed, censored = case_counts(result, case_counts_field, inclusion['planned_cases'])
        ledger.update({'completed': completed, 'censored': censored, 'counts_field': case_counts_field})
    if case_ledger:
        rows = ledger_rows(root, case_ledger)
        counts = {status: sum(r['status'] == status for r in rows) for status in ('completed', 'censored', 'failed', 'missing')}
        ledger.update({'kind': 'file', 'path': case_ledger, 'sha256': sha256((root / case_ledger).read_bytes()),
                       'planned': len(rows), **counts,
                       'excluded': [{'case_id': r['case_id'], 'protocol_exclusion': r['exclusion']}
                                    for r in rows if r.get('exclusion')]})

    earlier, run = primary_run(root, receipt, provenance)
    run['receipt_sha256'] = sha256(receipt_path.read_bytes())
    scripts = analysis_scripts(study, receipt)
    figures = figure_records(claims, receipt['inputs'])
    edition = {
        'study': study, 'version': version, 'rehearsal': bool(rehearsal), 'class': protocol['class'],
        'supersedes': supersedes,
        'protocol': {'path': protocol_relative, 'version': number, 'sha256': sha256(protocol_raw),
                     'registration': {'commit': registered, 'committed_at': committed_at(root, registered),
                                      'package': registration_package,
                                      'run_id': str(registration_receipt['run_id'])}},
        'source': {'commit': source, 'package': package,
                   'package_manifest_sha256': sha256((root / package / 'manifest.json').read_bytes()),
                   'archive_commit': archive_commit},
        'runs': earlier + [run] + [entry for role, run_id, note in dispatches
                                   for entry in dispatch_runs(provenance, role, run_id, note)],
        'case_ledger': ledger,
        'raw_data': [{'path': p, 'sha256': sha256((root / p).read_bytes()), 'bytes': (root / p).stat().st_size}
                     for p in sorted(raw_data)],
        'analysis': {'command': analysis_command(study),
                     'scripts': scripts,
                     'result': {'path': result_relative, 'sha256': sha256(result_raw)},
                     'controls': len(entry['controls']),
                     'controls_passed': sum(v is True for v in entry['controls'].values())},
        'figures': figures,
        'article': article,
        'deviations': [{'from_protocol': a, 'reason': b} for a, b in deviations],
        'dates': {'subject': (protocol.get('dates') or {}).get('subject'),
                  'run_started_at': run['started_at'], 'run_completed_at': run['completed_at']},
        'replay': replay_command(package, study)}
    manifest = {'schema_version': 1, 'edition': edition, 'edition_digest': '', 'release': None}
    manifest['edition_digest'] = edition_digest(manifest)
    schema = read_json(root / EDITION_SCHEMA)
    errors = evidence.schema_errors(manifest, schema)
    if errors:
        raise EditionError('built manifest fails the schema: ' + '; '.join(errors))
    return manifest


def ledger_rows(root, relative):
    rows = []
    for number, line in enumerate((Path(root) / relative).read_text(encoding='utf-8').splitlines(), 1):
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError as error:
                raise EditionError(f'{relative}:{number}: not JSON: {error}') from None
    return rows


# ---------------------------------------------------------------- verify

def manifest_history(root, relative):
    """(commit, manifest) for each first-parent commit of HEAD that changed relative, oldest first."""
    commits = git(root, 'log', '--first-parent', '-m', '--format=%H', 'HEAD', '--', relative)
    found = []
    for commit in reversed((commits or '').splitlines()):
        raw = git(root, 'show', f'{commit}:{relative}')
        if raw is not None:
            try:
                found.append((commit, json.loads(raw)))
            except ValueError:
                continue
    return found


def verify(root, relative, for_release=False):
    """(problems, warnings) for one manifest. An empty problem list means the edition verifies.

    for_release: check a candidate as the release gate must. Three warnings of an unreleased candidate become
    problems: rule 8's ledger run with no confirmation entry, rule 5's stale article, claims or pinned figure
    asset (the candidate must be rebuilt from the current files before it is released), and rule 5's leftover
    draft markers in the pinned article.
    """
    root = Path(root)
    problems, warnings = [], []
    match = MANIFEST_PATH.fullmatch(relative)
    if not match:
        return [f'{relative}: a manifest lives at methodology/editions/<study>/v<M>.<m>/edition.json'], warnings
    study, version = match.groups()
    try:
        manifest = read_json(root / relative)
    except (OSError, ValueError) as error:
        return [f'{relative}: {error}'], warnings

    # Rule 1: schema, digest, identity, frozen once released.
    errors = evidence.schema_errors(manifest, read_json(root / EDITION_SCHEMA))
    if errors:
        return [f'rule 1: {relative}: ' + '; '.join(errors)], warnings
    edition, digest, section = manifest['edition'], manifest['edition_digest'], manifest['release']
    if digest != edition_digest(manifest):
        problems.append(f'rule 1: edition_digest {digest} differs from the recomputed {edition_digest(manifest)}')
    if (edition['study'], edition['version']) != (study, version):
        problems.append(f'rule 1: names {edition["study"]} v{edition["version"]}; the path says {study} v{version}')
    history = manifest_history(root, relative)
    first_release = next(((c, m) for c, m in history if m.get('release') is not None), None)
    if first_release and (first_release[1].get('edition'), first_release[1].get('edition_digest')) != (edition, digest):
        problems.append(f'rule 1: edition or edition_digest changed after release was set at {first_release[0][:12]}; '
                        'a change needs a new version')

    # Rule 2: the protocol, its copies and its registration.
    reference = edition['protocol']
    protocol_path = root / reference['path']
    protocol = None
    if not protocol_path.is_file():
        problems.append(f'rule 2: protocol {reference["path"]} is absent')
    else:
        raw = protocol_path.read_bytes()
        protocol = json.loads(raw)
        if sha256(raw) != reference['sha256']:
            problems.append(f'rule 2: protocol {reference["path"]} differs from protocol.sha256')
        found = PROTOCOL_PATH.fullmatch(reference['path'])
        if not found or (found.group(1), int(found.group(2))) != (study, reference['version']) \
                or (protocol.get('study'), protocol.get('version')) != (study, reference['version']):
            problems.append(f'rule 2: protocol {reference["path"]} is not version {reference["version"]} of {study}')
    try:
        evidence.verify_protocols(root)
    except ValueError as error:
        mine = [line for line in str(error).splitlines() if reference['path'] in line]
        if mine:
            problems.append('rule 2: ' + '; '.join(mine))
    registration = reference['registration']
    for label, package in (('source', edition['source']['package']), ('registration', registration['package'])):
        copy = root / package / 'inputs' / reference['path']
        if not copy.is_file():
            problems.append(f'rule 2: the {label} package {package} holds no copy of {reference["path"]}')
        elif sha256(copy.read_bytes()) != reference['sha256']:
            problems.append(f'rule 2: the {label} package copy of {reference["path"]} differs from protocol.sha256')
    if registration['package'] != f'methodology/evidence/{registration["commit"]}':
        problems.append(f'rule 2: registration.package is not methodology/evidence/{registration["commit"]}')
    receipt_path = root / registration['package'] / 'receipt.json'
    if not receipt_path.is_file():
        problems.append(f'rule 2: no registration package at {registration["package"]}')
    elif str(read_json(receipt_path).get('run_id')) != registration['run_id']:
        problems.append(f'rule 2: the registration package was archived by run '
                        f'{read_json(receipt_path).get("run_id")}, not {registration["run_id"]}')
    if has_commit(root, registration['commit']):
        added = first_parent_adding(root, reference['path'])
        if added is not None and added != registration['commit']:
            problems.append(f'rule 2: {reference["path"]} reached main at {added[:12]}, not at '
                            f'registration.commit {registration["commit"][:12]}')
        if committed_at(root, registration['commit']) != registration['committed_at']:
            problems.append('rule 2: registration.committed_at is not the committer date of the registering commit')

    # Rule 4 (before 3 and 5, which read the result): the pinned package.
    result = None
    receipt = None
    try:
        release_tools.check_package(SimpleNamespace(path=root), edition)
        raw = (root / edition['source']['package'] / edition['analysis']['result']['path']).read_bytes()
        result = json.loads(raw, parse_float=evidence.Decimal)
        receipt = read_json(root / edition['source']['package'] / 'receipt.json')
    except (release_tools.ReleaseError, ValueError, KeyError, OSError) as error:
        problems.append(f'rule 4: {error}')
    if receipt is not None:
        primaries = [run for run in edition['runs'] if run['role'] == 'primary']
        if len(primaries) == 1 and (primaries[0]['run_id'], primaries[0]['attempt']) != \
                (str(receipt['run_id']), int(receipt['attempt'])):
            problems.append(f'rule 4: the package was archived by run {receipt["run_id"]} attempt {receipt["attempt"]}; '
                            f'the primary run is {primaries[0]["run_id"]} attempt {primaries[0]["attempt"]}')
        archive = edition['source']['archive_commit']
        # With the source commit present the history reaches the archive commit too, so an unknown one is wrong.
        if has_commit(root, archive) or has_commit(root, edition['source']['commit']):
            added = first_parent_adding(root, f'{edition["source"]["package"]}/manifest.json')
            if added is not None and added != archive:
                problems.append(f'rule 4: the package reached main at {added[:12]}, not at source.archive_commit')

    if receipt is not None:
        found_problems, found_warnings = derived_rules(root, edition, protocol, receipt,
                                                       Path(relative).parent / 'provenance', for_release)
        problems += found_problems
        warnings += found_warnings

    # Rule 3: class rules, and the K4 seed rule.
    if protocol is not None:
        problems += class_rules(root, edition, protocol, section, result)

    # Rule 5: article and claims bytes, and the reviewed values.
    if receipt is not None and result is not None:
        found_problems, found_warnings = article_rules(root, edition, receipt, result, section, for_release)
        problems += found_problems
        warnings += found_warnings

    # Rules 6 and 7: cases, denominators and exclusions.
    if protocol is not None and result is not None:
        problems += case_rules(root, edition, protocol, result)

    # Rule 8: runs.
    problems += run_rules(edition)
    found_problems, found_warnings = dispatch_rules(root, edition, Path(relative).parent / 'provenance',
                                                    section if section is not None or not for_release else 'release')
    problems += found_problems
    warnings += found_warnings

    # Rule 9: the release section, rehearsal and slip rules.
    problems += release_rules(root, edition, digest, section, version,
                              people_at(root, first_release[0] if first_release else None))
    if edition['supersedes'] is not None:
        older = root / manifest_path(study, edition['supersedes']['version'])
        if not older.is_file() or read_json(older).get('edition_digest') != edition['supersedes']['edition_digest']:
            problems.append(f'rule 9: supersedes names v{edition["supersedes"]["version"]} at a digest no committed '
                            'manifest has')
    return problems, warnings


def derived_rules(root, edition, protocol, receipt, provenance, for_release):
    """Rules 4, 5 and 8 for the fields build derives: a hand edit fails even with edition_digest recomputed.

    Everything is compared with the pinned package or the edition's committed Actions record, never with today's
    checker, so a released edition stays held to what was approved.
    """
    problems, warnings = [], []
    study, source, article = edition['study'], edition['source'], edition['article']
    differs = lambda rule, field, origin: problems.append(f'rule {rule}: {field} differs from what {origin} gives')
    if edition['analysis']['scripts'] != analysis_scripts(study, receipt):
        differs(4, 'analysis.scripts', 'the package receipt')
    if edition['analysis']['command'] != analysis_command(study):
        differs(4, 'analysis.command', 'the study name')
    if edition['replay'] != replay_command(source['package'], study):
        differs(4, 'replay', 'the pinned package')

    entry = next((r for r in receipt['results'] if r['study'] == study), None)
    claims_path = Path(root) / source['package'] / 'inputs/methodology' / study / 'claims.json'
    if entry is not None and claims_path.is_file():
        claims, records = read_json(claims_path), entry['verified_article_values']
        try:
            if article['primary'] != primary_claims(claims, records, source['package']):
                differs(5, 'article.primary', "the package's claims.json and receipt")
        except EditionError as error:
            problems.append(f'rule 5: {error}')
        try:
            if (edition.get('figures') or []) != figure_records(claims, receipt['inputs']):
                differs(5, 'figures', "the package's claims.json and receipt")
        except EditionError as error:
            problems.append(f'rule 5: {error}')
        if article['slug'] != (claims['article_slug'] or study):
            differs(5, 'article.slug', "the package's claims.json")
        if article['bindings'] != len(records):
            differs(5, 'article.bindings', 'the package receipt')
        # The count the owner signs. Receipts written before the claims block existed do not hold it.
        if 'claims' in entry and article['unmarked_body_numerals'] != entry['claims']['unmarked_body_numerals']:
            differs(5, 'article.unmarked_body_numerals', 'the package receipt')

    if protocol is not None and edition['dates']['subject'] != (protocol.get('dates') or {}).get('subject'):
        differs(2, 'dates.subject', 'the protocol')
    record = Path(root) / provenance / 'runs' / f'{receipt.get("run_id")}.json'
    if not record.is_file():
        message = (f'rule 8: the primary run has no committed Actions record at {provenance}/runs/{record.name}, so '
                   'its entry cannot be checked')
        (problems if for_release else warnings).append(message)
        return problems, warnings
    try:
        earlier, run = primary_run(root, receipt, Path(root) / provenance)
    except EditionError as error:
        return [*problems, f'rule 8: primary run: {error}'], warnings
    run['receipt_sha256'] = sha256((Path(root) / source['package'] / 'receipt.json').read_bytes())
    listed = [r for r in edition['runs'] if r['role'] == 'primary' or r['run_id'] == run['run_id']]
    if listed != [*earlier, run]:
        differs(8, f'the primary run entry ({run["run_id"]})', 'its committed Actions record')
    if (edition['dates']['run_started_at'], edition['dates']['run_completed_at']) != \
            (run['started_at'], run['completed_at']):
        differs(8, 'dates.run_started_at or run_completed_at', "the primary run's Actions record")
    return problems, warnings


def class_rules(root, edition, protocol, section, result):
    problems = []
    kind = protocol['class']
    registration = edition['protocol']['registration']
    commit = registration['commit']
    history = has_commit(root, commit)
    if edition['class'] != kind:
        problems.append(f'rule 3: edition class {edition["class"]} differs from the protocol class {kind}')
    if kind == 'retrospective':
        if not protocol['prior_exploration'].strip():
            problems.append('rule 3: a retrospective protocol needs prior_exploration')
        if history and not any(git(root, 'cat-file', '-e', f'{commit}:{path}') is not None
                               for path in protocol['outputs']):
            problems.append('rule 3: a retrospective protocol needs outputs that already existed at registration')
    elif kind == 'confirmatory':
        if history:
            others = [p for p in changed_by(root, commit) if p != edition['protocol']['path']
                      and (p.startswith(f'methodology/{edition["study"]}/') or p == edition['article']['source_path'])]
            if others:
                problems.append(f'rule 3: the confirmatory registering commit also changes {others}')
            existing = [p for p in protocol['outputs'] if git(root, 'cat-file', '-e', f'{commit}:{p}') is not None]
            if existing:
                problems.append(f'rule 3: confirmatory outputs already existed at registration: {existing}')
            source = edition['source']['commit']
            if source == commit or not is_ancestor(root, commit, source):
                problems.append('rule 3: the registering commit must be an earlier ancestor of source.commit')
        start = utc(registration['committed_at'])
        if any(utc(run['started_at']) <= start for run in edition['runs']):
            problems.append('rule 3: a run started before the confirmatory protocol was registered')
        seed = protocol.get('seed_derivation')
        if seed and any(commit.startswith(item) or item.startswith(commit[:12]) for item in seed['depends_on']
                        if re.fullmatch(r'[0-9a-f]{7,40}', item)):
            problems.append('rule 3: seed_derivation depends on the registering commit itself')
    elif kind == 'exploratory':
        if section is not None:
            problems.append('rule 3: an exploratory edition is never released')
    elif kind == 'independent_replication':
        named = (protocol.get('replicates') or {}).get('edition_digest')
        originals = [read_json(Path(root) / path) for _, _, path in manifests(root)]
        original = next((m for m in originals if m.get('edition_digest') == named), None)
        if original is None:
            problems.append(f'rule 3: replicates names {named}, which no committed edition has')
        else:
            actor = lambda e: {r['actor'] for r in e['runs'] if r['role'] == 'primary'}
            if actor(edition) & actor(original['edition']) and not edition['deviations']:
                problems.append('rule 3: the replication ran under the original actor and deviations does not say why')
    # K4: a sampled study's seed commit is the registration commit.
    if protocol['inclusion']['kind'] == 'sample' and result is not None:
        if result.get('seed_commit') != commit:
            problems.append(f'rule 3 (K4): result.seed_commit {result.get("seed_commit")} is not the registration '
                            f'commit {commit}')
    return problems


def figure_records(claims, inputs):
    """edition.figures from claims.json and the package receipt's inputs: a declared asset is pinned by its digest."""
    records = []
    for name, figure in sorted((claims.get('figures') or {}).items()):
        asset = figure.get('asset')
        if asset is not None and asset not in inputs:
            raise EditionError(f'figure {name!r} declares asset {asset}, which the package inputs do not hold')
        records.append({'name': name, 'path': asset, 'sha256': inputs[asset] if asset else None,
                        'data_table': figure['data_table']})
    return records


# Notes a draft leaves for its author. In capitals only, so ordinary prose never matches.
DRAFT_MARKER = re.compile(r'\bTO (?:WRITE|CHECK|RECORD|DRAW)\b')


def draft_markers(text):
    """['line N: TO CHECK', ...] for every leftover draft marker, HTML comments included."""
    return [f'line {number}: {found}' for number, line in enumerate(text.splitlines(), 1)
            for found in DRAFT_MARKER.findall(line)]


def article_rules(root, edition, receipt, result, section, for_release=False):
    problems, warnings = [], []
    article, study = edition['article'], edition['study']
    if article['status'] == 'no_article':
        if edition.get('figures'):
            problems.append('rule 5: a no_article edition records figures; a figure belongs to an article')
        return problems, warnings
    package = root / edition['source']['package']
    claims = f'methodology/{study}/claims.json'
    for label, path, expected in (('article', article['source_path'], article['sha256']),
                                  ('claims', claims, article['claims_sha256'])):
        copy = package / 'inputs' / path
        if not copy.is_file() or sha256(copy.read_bytes()) != expected or receipt['inputs'].get(path) != expected:
            problems.append(f'rule 5: the package copy of {path} does not hash to the recorded {label} digest')
    current = current_article(root, article['slug'])
    stale = []
    if current is None or sha256(current.read_bytes()) != article['sha256']:
        stale.append(f'the current article ({current.relative_to(root).as_posix() if current else "absent"})')
    if not (root / claims).is_file() or sha256((root / claims).read_bytes()) != article['claims_sha256']:
        stale.append(claims)
    for figure in edition.get('figures') or []:
        if figure.get('path') and (not (root / figure['path']).is_file()
                                   or sha256((root / figure['path']).read_bytes()) != figure.get('sha256')):
            stale.append(f'the figure asset {figure["path"]}')
    if stale:
        message = f'rule 5: stale: {" and ".join(stale)} no longer hash to the recorded values'
        # A released edition is held to its package; the publication gate restores its approved bytes (the article,
        # methodology/<study>/ and each pinned figure asset). An unreleased candidate may fall behind an article
        # that is still being edited: its rebuild needs the archived package of the merge that changed the article,
        # so it cannot land in the same pull request.
        # The release gate (--for-release) refuses a stale candidate.
        if section is None and for_release:
            problems.append(f'{message}; rebuild the candidate from the current article before release')
        else:
            warnings.append(message if section is not None else f'{message}; rebuild the candidate before release')
    pinned = package / 'inputs' / article['source_path']
    markers = draft_markers(pinned.read_text(encoding='utf-8')) if section is None and pinned.is_file() else []
    if markers:
        message = f'rule 5: the pinned article still has draft markers ({"; ".join(markers)})'
        (problems if for_release else warnings).append(f'{message}; settle them and rebuild before release')
    entry = next(r for r in receipt['results'] if r['study'] == study)
    rendered = {(r['claim'], r['field']): r['expected'] for r in entry['verified_article_values']}
    for primary in article['primary']:
        found = rendered.get((primary['claim'], primary['field']))
        if found != primary['expected']:
            problems.append(f'rule 5: primary claim {primary["claim"]}: the manifest says {primary["expected"]!r}, '
                            f'the package receipt says {found!r}')
    if section is None:
        try:
            records = evidence.verify_article(root, study, result)['records']
            now = [(r['claim'], r['region'], r['expected']) for r in records]
            then = [(r['claim'], r['region'], r['expected']) for r in entry['verified_article_values']]
            if now != then:
                warnings.append('rule 5: the current checker renders the article differently from the package; '
                                'rebuild the candidate')
        except (ValueError, KeyError) as error:
            warnings.append(f'rule 5: the current checker rejects the article: {error}')
    return problems, warnings


def case_rules(root, edition, protocol, result):
    problems = []
    ledger, inclusion, metric = edition['case_ledger'], protocol['inclusion'], protocol['primary_metric']
    total = ledger['completed'] + ledger['censored'] + ledger['failed'] + ledger['missing']
    if ledger['planned'] != total:
        problems.append(f'rule 6: planned {ledger["planned"]} is not completed + censored + failed + missing ({total})')
    if ledger['planned'] != inclusion['planned_cases']:
        problems.append(f'rule 6: planned {ledger["planned"]} differs from the protocol planned_cases '
                        f'{inclusion["planned_cases"]}')
    if ledger['missing']:
        problems.append(f'rule 6: {ledger["missing"]} planned case(s) are missing')
    if ledger.get('counts_field') is not None:
        try:
            counted = case_counts(result, ledger['counts_field'], inclusion['planned_cases'])
        except EditionError as error:
            problems.append(f'rule 6: {error}')
        else:
            if ledger['kind'] != 'enumerated':
                problems.append(f'rule 6: case_ledger.counts_field is for an enumerated ledger; this one is '
                                f'{ledger["kind"]}')
            elif counted != (ledger['completed'], ledger['censored']):
                problems.append(f'rule 6: case_ledger records completed {ledger["completed"]} and censored '
                                f'{ledger["censored"]}; {ledger["counts_field"]} in the result gives {counted[0]} and '
                                f'{counted[1]}')
    exclusions = {item['id'] for item in protocol['exclusions']}
    excluded = list(ledger['excluded'])
    if ledger['kind'] == 'file':
        path = root / (ledger['path'] or '')
        if not ledger['path'] or not path.is_file() or sha256(path.read_bytes()) != ledger['sha256']:
            problems.append('rule 6: the case ledger file is absent or differs from case_ledger.sha256')
        else:
            try:
                rows = ledger_rows(root, ledger['path'])
            except EditionError as error:
                rows, _ = [], problems.append(f'rule 6: {error}')
            if any(not isinstance(row, dict) for row in rows):
                problems.append(f'rule 6: {ledger["path"]} has rows that are not JSON objects')
                rows = [row for row in rows if isinstance(row, dict)]
            if len(rows) != ledger['planned']:
                problems.append(f'rule 6: the case ledger has {len(rows)} rows; planned is {ledger["planned"]}')
            ids = [row.get('case_id') for row in rows]
            duplicates = sorted({i for i in ids if ids.count(i) > 1})
            if duplicates:
                problems.append(f'rule 6: duplicate case_id {duplicates}')
            for status in ('completed', 'censored', 'failed', 'missing'):
                count = sum(row.get('status') == status for row in rows)
                if count != ledger[status]:
                    problems.append(f'rule 6: the ledger has {count} {status} case(s); case_ledger says {ledger[status]}')
            excluded += [{'case_id': row['case_id'], 'protocol_exclusion': row['exclusion']}
                         for row in rows if row.get('exclusion')]
    for item in excluded:
        if item['protocol_exclusion'] not in exclusions:
            problems.append(f'rule 7: case {item["case_id"]} is excluded under {item["protocol_exclusion"]!r}, '
                            'which the protocol does not declare')
    if ledger['result_denominator_field'] != metric['denominator_field']:
        problems.append(f'rule 6: result_denominator_field {ledger["result_denominator_field"]} is not the protocol '
                        f'denominator_field {metric["denominator_field"]}')
    try:
        value = denominator_value(result, metric['denominator_field'])
    except (KeyError, IndexError, ValueError, TypeError) as error:
        problems.append(f'rule 6: denominator field {metric["denominator_field"]}: {error}')
    else:
        recorded = Fraction(str(ledger['result_denominator']))
        if value != metric['planned_denominator'] or recorded != value:
            problems.append(f'rule 6: the result denominator is {value}; the protocol planned '
                            f'{metric["planned_denominator"]} and case_ledger records {ledger["result_denominator"]}')
    claims_path = root / edition['source']['package'] / 'inputs' / f'methodology/{edition["study"]}/claims.json'
    if claims_path.is_file():
        claims = read_json(claims_path)
        for name in claims.get('primary', []):
            field = claims['claims'].get(name, {}).get('denominator')
            if field is not None and field != metric['denominator_field']:
                problems.append(f'rule 6: primary claim {name} uses denominator {field}, not the protocol\'s '
                                f'{metric["denominator_field"]}')
    return problems


def ledger_runs_of(root, ledger):
    """(run ids named by the pinned case ledger's rows, problems). Rows are read only when the file matches
    case_ledger.sha256 (rule 6 reports a mismatch); a row that is not a JSON object is a problem."""
    if ledger['kind'] != 'file' or not ledger['path']:
        return set(), []
    path = Path(root) / ledger['path']
    if not path.is_file() or sha256(path.read_bytes()) != ledger['sha256']:
        return set(), []
    try:
        rows = ledger_rows(root, ledger['path'])
    except EditionError as error:
        return set(), [f'rule 8: {error}']
    bad = [number for number, row in enumerate(rows, 1) if not isinstance(row, dict)]
    if bad:
        return set(), [f'rule 8: {ledger["path"]}: row(s) {bad[:5]} are not JSON objects']
    runs, malformed = set(), []
    for number, row in enumerate(rows, 1):
        value = row.get('run_id')
        if value is None:
            continue
        text = str(value) if type(value) is int else value
        if not isinstance(text, str) or not RUN_ID.fullmatch(text):
            malformed.append(number)
        else:
            runs.add(text)
    if malformed:
        return set(), [f'rule 8: {ledger["path"]}: row(s) {malformed[:5]} have a run_id that is not a GitHub Actions '
                       'run id (digits, no sign, space or leading zero)']
    return runs, []


def dispatch_rules(root, edition, provenance, released=None):
    """Rule 8 for registered dispatches: each grid or confirmation entry must match its source.

    (a) When the pinned case ledger's rows name runs, the confirmation runs are exactly those runs, and no ledger
        run is listed under another role. Only an unreleased edition with no dispatch entry at all (a candidate
        built before these roles existed) is let off with a warning when it lists no confirmation run.
    (b) Every dispatch entry needs its Actions record in the edition's provenance/runs/, and must equal what
        build derives from it.
    """
    problems, warnings = [], []
    dispatched = [run for run in edition['runs'] if run['role'] in DISPATCH_ROLES]
    ledger = edition['case_ledger']
    ledger_runs, found = ledger_runs_of(root, ledger)
    problems += found
    confirmations = {run['run_id'] for run in dispatched if run['role'] == 'confirmation'}
    if ledger_runs:
        others = sorted({(run['role'], run['run_id']) for run in edition['runs']
                         if run['role'] != 'confirmation' and run['run_id'] in ledger_runs})
        for role, run_id in others:
            problems.append(f'rule 8: run {run_id} of the pinned case ledger is listed as {role}, not confirmation')
        if not confirmations:
            message = (f'rule 8: the pinned case ledger {ledger["path"]} names run(s) '
                       f'{", ".join(sorted(ledger_runs))}, but runs[] has no confirmation entry; rebuild with '
                       '--dispatch confirmation')
            # Only a candidate built before the dispatch roles existed (no dispatch entry at all) is let off.
            (warnings if not dispatched and released is None else problems).append(message)
        elif confirmations != ledger_runs:
            problems.append(f'rule 8: the confirmation runs ({", ".join(sorted(confirmations))}) are not the runs of '
                            f'the pinned case ledger {ledger["path"]} ({", ".join(sorted(ledger_runs))})')
    for role, run_id in sorted({(run['role'], run['run_id']) for run in dispatched}):
        listed = [run for run in dispatched if (run['role'], run['run_id']) == (role, run_id)]
        if not (Path(root) / provenance / 'runs' / f'{run_id}.json').is_file():
            problems.append(f'rule 8: {role} run {run_id} has no committed Actions record under {provenance}/runs/; '
                            f'save it with scripts/collect_run_record.py {run_id} and rebuild')
            continue
        try:
            derived = dispatch_runs(Path(root) / provenance, role, run_id, listed[0]['note'])
        except EditionError as error:
            problems.append(f'rule 8: {role} run {run_id}: {error}')
            continue
        if listed != derived:
            problems.append(f'rule 8: the {role} entries of run {run_id} differ from what its committed Actions '
                            f'record gives; rebuild the candidate')
    return problems, warnings


def run_rules(edition):
    problems = []
    attempts = {}
    for run in edition['runs']:
        if run['run_id'] is not None:
            attempts.setdefault(run['run_id'], set()).add(run['attempt'])
        if run['role'] != 'primary' and not run['note'].strip():
            problems.append(f'rule 8: run {run["run_id"]} attempt {run["attempt"]} ({run["role"]}) needs a note')
    listed = [(run['run_id'], run['attempt']) for run in edition['runs'] if run['run_id'] is not None]
    for run_id, attempt in sorted({item for item in listed if listed.count(item) > 1}):
        roles = sorted(run['role'] for run in edition['runs'] if (run['run_id'], run['attempt']) == (run_id, attempt))
        problems.append(f'rule 8: run {run_id} attempt {attempt} is listed more than once ({", ".join(roles)})')
    for run_id, numbers in sorted(attempts.items()):
        if numbers != set(range(1, max(numbers) + 1)):
            problems.append(f'rule 8: run {run_id} lists attempt(s) {sorted(numbers)} without every predecessor')
    primaries = [run for run in edition['runs'] if run['role'] == 'primary']
    if len(primaries) != 1:
        problems.append(f'rule 8: {len(primaries)} primary runs; exactly one is required')
    return problems


def release_rules(root, edition, digest, section, version, people):
    problems = []
    if edition['rehearsal'] and section is not None:
        problems.append('rule 9 (K9): a rehearsal edition never has a release section')
    if version_key(version)[1] > 0 and edition['supersedes'] is None:
        problems.append(f'rule 9: minor version {version} needs supersedes')
    if section is None:
        return problems
    review, approval = section['methods_review'], section['editorial_approval']
    for label, cited in (('methods_review', review['edition_digest']), ('editorial_approval', approval['edition_digest'])):
        if cited != digest:
            problems.append(f'rule 9: release.{label} cites {cited}, not this edition_digest')
    if review['decision'] not in release_tools.ACCEPTED or approval['decision'] != 'approve':
        problems.append('rule 9: the release section records no acceptance and approval')
    if review['decision'] == 'accept_with_limits' and not review.get('limits'):
        problems.append('rule 9: release.methods_review accepts with limits but states none')
    authors = set(approval.get('authors') or [])
    problems += author_rule('editorial_approval', 'approver', approval, approval['approver'], authors,
                            APPROVAL_DISCLOSURE, people)
    problems += author_rule('methods_review', 'reviewer', review, review['reviewer'], authors,
                            REVIEW_DISCLOSURE, people)
    if not section['machine_replay']['matched']:
        problems.append('rule 9: release.machine_replay did not match')
    published = section['published_at']
    if published is None:
        problems.append('rule 9: release.published_at is null; an unpublished release is not recorded')
        return problems
    if utc(published) < utc(approval['at']):
        problems.append('rule 9: published_at precedes the editorial approval')
    package = root / edition['source']['package'] / 'inputs' / (edition['article']['source_path'] or '')
    planned = front_matter_date(package.read_bytes()) if package.is_file() else None
    if planned is not None and utc(published) > planned + timedelta(days=SLIP_DAYS):
        problems.append(f'rule 9 (slip): published {published}, more than {SLIP_DAYS} days after the article date '
                        f'{planned.isoformat()}; publish a new minor version with the corrected date')
    return problems


# ---------------------------------------------------------------- index

def status_of(manifest, by_digest):
    edition, section = manifest['edition'], manifest['release']
    if edition['rehearsal']:
        return 'rehearsal'
    if section is None or section.get('published_at') is None:
        return 'candidate'
    successor = section.get('superseded_by')
    if successor:
        newer = by_digest.get(successor['edition_digest'])
        kind = ((newer or {}).get('edition', {}).get('supersedes') or {}).get('kind')
        return 'withdrawn' if kind == 'withdrawal' else 'superseded'
    return 'released'


def build_index(root):
    root = Path(root)
    loaded = [(study, version, path, read_json(root / path)) for study, version, path in manifests(root)]
    by_digest = {m['edition_digest']: m for *_, m in loaded}
    index = {}
    for study, version, path, manifest in loaded:
        edition, section = manifest['edition'], manifest['release'] or {}
        index.setdefault(study, {'versions': {}})['versions'][version] = {
            'path': f'/{path}', 'edition_digest': manifest['edition_digest'], 'class': edition['class'],
            'status': status_of(manifest, by_digest), 'article_sha256': edition['article']['sha256'],
            'result_sha256': edition['analysis']['result']['sha256'], 'package': f'/{edition["source"]["package"]}',
            'release_tag': section.get('tag'), 'published_at': section.get('published_at'),
            'supersedes': (edition['supersedes'] or {}).get('version'),
            'superseded_by': (section.get('superseded_by') or {}).get('version')}
    for study, entry in index.items():
        ordered = sorted(entry['versions'], key=version_key)
        released = [v for v in ordered if entry['versions'][v]['status'] == 'released']
        current = released[-1] if released else ordered[-1]
        chosen = entry['versions'][current]
        # The fields scripts/edition_gate.py reads, for the current edition.
        entry.update({'latest': ordered[-1], 'version': current, 'edition_digest': chosen['edition_digest'],
                      'package': chosen['package'], 'status': chosen['status']})
    return {study: index[study] for study in sorted(index)}


def write_index(root):
    raw = pretty(build_index(root))
    (Path(root) / INDEX).write_bytes(raw)
    return raw


# ---------------------------------------------------------------- release

def release(root, relative, record):
    """Write the release section from the promote job's record. Returns the updated manifest."""
    root, record = Path(root), Path(record)
    match = MANIFEST_PATH.fullmatch(relative)
    if not match:
        raise EditionError(f'{relative} is not a manifest path')
    study, version = match.groups()
    manifest = read_json(root / relative)
    edition, digest = manifest['edition'], manifest['edition_digest']
    if edition['rehearsal']:
        raise EditionError(f'{relative} is a rehearsal edition (K9); it is never released')
    if edition['class'] == 'exploratory':
        raise EditionError(f'{relative} is exploratory; it is never released')
    if digest != edition_digest(manifest):
        raise EditionError(f'{relative}: edition_digest does not match the edition section')
    missing = [name for name in ('release-section.json', *RECORD_FILES) if not (record / name).is_file()]
    if missing:
        raise EditionError(f'{record} lacks {missing}')
    section = read_json(record / 'release-section.json')
    schema = read_json(root / EDITION_SCHEMA)
    errors = evidence.schema_errors(section, schema['properties']['release'])
    if section is None or errors:
        raise EditionError('release-section.json: ' + ('; '.join(errors) or 'null'))
    approval = read_json(record / 'approval.json')
    sums = (record / release_tools.SUMS).read_bytes()
    tag = release_tools.tag_name(study, version)
    if (section['tag'], approval.get('tag')) != (tag, tag):
        raise EditionError(f'the record names tag {section["tag"]} / {approval.get("tag")}, not {tag}')
    if {approval.get('edition_digest'), section['methods_review']['edition_digest'],
            section['editorial_approval']['edition_digest']} != {digest}:
        raise EditionError('the record cites another edition_digest')
    if approval.get('sums_sha256') != sha256(sums):
        raise EditionError(f'approval.json cites another {release_tools.SUMS}')
    listed = dict(reversed(line.split('  ', 1)) for line in sums.decode().splitlines() if line)
    if listed.get(section['asset']['name']) != section['asset']['sha256']:
        raise EditionError(f'{release_tools.SUMS} does not list {section["asset"]["name"]} at its digest')
    if manifest['release'] is not None and manifest['release'] != section:
        raise EditionError(f'{relative} already has a different release section')
    candidate = {**manifest, 'release': section}
    problems = release_rules(root, edition, digest, section, version, people_at(root))
    for key in ('independent', 'disclosure'):
        if approval.get(key) != section['editorial_approval'].get(key):
            problems.append(f'approval.json and release-section.json record different {key} values')
    if problems:
        raise EditionError('; '.join(problems))
    folder = root / release_tools.edition_folder(study, version) / 'release'
    folder.mkdir(parents=True, exist_ok=True)
    for name in RECORD_FILES:
        shutil.copyfile(record / name, folder / name)
    (root / relative).write_bytes(pretty(candidate))
    if edition['supersedes'] is not None:
        older_path = root / manifest_path(study, edition['supersedes']['version'])
        older = read_json(older_path)
        if older['release'] is not None and older['release'].get('superseded_by') is None:
            older['release']['superseded_by'] = {'version': version, 'edition_digest': digest}
            older_path.write_bytes(pretty(older))
    write_index(root)
    return candidate


# ---------------------------------------------------------------- command line

def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--root', type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest='command', required=True)
    make = commands.add_parser('build', help='write the manifest for one edition and rewrite the index')
    make.add_argument('--study', required=True)
    make.add_argument('--version', required=True)
    make.add_argument('--source', required=True, help='the 40-hex commit whose package the edition pins')
    make.add_argument('--rehearsal', action='store_true')
    make.add_argument('--protocol-version', type=int)
    make.add_argument('--provenance', help='folder holding runs/<id>.json (default: the edition\'s own provenance/ '
                      'subfolder; with --dispatch only that folder is accepted)')
    make.add_argument('--supersedes', nargs=3, metavar=('VERSION', 'KIND', 'NOTICE'))
    make.add_argument('--deviation', nargs=2, action='append', default=[], metavar=('FROM_PROTOCOL', 'REASON'))
    make.add_argument('--raw-data', action='append', default=[])
    make.add_argument('--case-ledger')
    make.add_argument('--case-counts', metavar='RESULT_FIELD',
                      help='record the enumerated ledger\'s completed and censored counts from this result field, a '
                           'mapping of cells to integer completed, censored and trials (verify re-derives them)')
    make.add_argument('--dispatch', nargs=3, action='append', default=[], metavar=('ROLE', 'RUN_ID', 'NOTE'),
                      help=f'a registered dispatch run to list in runs[]; ROLE is one of {list(DISPATCH_ROLES)}; '
                           'save its Actions record with collect_run_record.py first')
    check = commands.add_parser('verify', help='check one manifest; exit 1 on any problem')
    check.add_argument('manifest')
    check.add_argument('--for-release', action='store_true',
                       help='check a candidate as the release gate does: rule 8\'s "no confirmation entry" '
                            'and rule 5\'s "stale" (article, claims or figure asset) and draft-marker warnings '
                            'become problems; '
                            'rule 5\'s checker drift stays a warning')
    show = commands.add_parser('digest', help='print the edition_digest of a manifest')
    show.add_argument('manifest')
    show.add_argument('--check', action='store_true', help='exit 1 unless the stored digest matches')
    index = commands.add_parser('index', help=f'write {INDEX} from the manifests')
    index.add_argument('--check', action='store_true', help=f'exit 1 if {INDEX} differs from what index writes')
    promote = commands.add_parser('release', help='write the release section from a promote record')
    promote.add_argument('manifest')
    promote.add_argument('--record', required=True, type=Path)
    arguments = parser.parse_args(argv)
    root = arguments.root.resolve()
    relative = lambda path: Path(path).resolve().relative_to(root).as_posix() if Path(path).is_absolute() \
        else PurePosixPath(path).as_posix()
    try:
        if arguments.command == 'build':
            supersedes = None
            if arguments.supersedes:
                old_version, kind, notice = arguments.supersedes
                old = read_json(root / manifest_path(arguments.study, old_version))
                supersedes = {'version': old_version, 'edition_digest': old['edition_digest'], 'kind': kind,
                              'notice': notice}
            manifest = build(root, arguments.study, arguments.version, arguments.source, arguments.rehearsal,
                             arguments.protocol_version, arguments.provenance, supersedes, arguments.deviation,
                             arguments.raw_data, arguments.case_ledger, arguments.dispatch,
                             case_counts_field=arguments.case_counts)
            target = root / manifest_path(arguments.study, arguments.version)
            if target.is_file() and read_json(target)['release'] is not None:
                raise EditionError(f'{target.relative_to(root)} is released; a change needs a new version')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(pretty(manifest))
            write_index(root)
            print(f'{target.relative_to(root)}: edition_digest {manifest["edition_digest"]}')
        elif arguments.command == 'verify':
            problems, warnings = verify(root, relative(arguments.manifest), arguments.for_release)
            for warning in warnings:
                print(f'warning: {warning}')
            for problem in problems:
                print(problem, file=sys.stderr)
            if problems:
                return 1
            print(f'{relative(arguments.manifest)}: verified')
        elif arguments.command == 'digest':
            manifest = read_json(root / relative(arguments.manifest))
            computed = edition_digest(manifest)
            print(computed)
            if arguments.check and manifest.get('edition_digest') != computed:
                print(f'stored edition_digest {manifest.get("edition_digest")} differs', file=sys.stderr)
                return 1
        elif arguments.command == 'index':
            expected = pretty(build_index(root))
            path = root / INDEX
            if arguments.check:
                if not path.is_file() or path.read_bytes() != expected:
                    print(f'{INDEX} differs from what `experiment_edition.py index` writes', file=sys.stderr)
                    return 1
                print(f'{INDEX}: up to date')
            else:
                path.write_bytes(expected)
                print(f'{INDEX}: {len(json.loads(expected))} stud(y/ies)')
        elif arguments.command == 'release':
            manifest = release(root, relative(arguments.manifest), arguments.record)
            print(f'{relative(arguments.manifest)}: released as {manifest["release"]["tag"]}')
    except (EditionError, OSError, KeyError, ValueError) as error:
        print(f'experiment_edition.py: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
