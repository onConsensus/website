#!/usr/bin/env python3
"""Assemble, verify and stage the release files of a research edition (B8, #127).

    edition_release.py assemble --study S --version M.m --candidate SHA --out DIR [--mode dry-run|release]
    edition_release.py verify-dir DIR [--edition-digest HEX] [--sums-sha256 HEX]
    edition_release.py check-runs --study S --version M.m --candidate SHA --repository OWNER/REPO
    edition_release.py stage DIR --store local:PATH|github:OWNER/REPO --candidate SHA [--publish] [--extra FILE]
    edition_release.py approve DIR --candidate SHA --approvals FILE --triggering-actor LOGIN ... --out FILE
    edition_release.py release-section DIR --candidate SHA --approval FILE --machine-replay FILE ... --out FILE

`assemble` reads every file from the candidate commit (never from the working
tree), checks the edition against its manifest, package, protocol, article and
review records, and writes the release directory deterministically: the same
candidate gives byte-identical files. `verify-dir` re-checks such a directory
on its own. `stage` takes a verified directory to a release store as a draft,
reads every asset back, and then publishes it or deletes the draft.

`check-runs` compares runs[] with the live Actions API, or with the committed
record under provenance/runs/ once a run has expired, and says which it used.

research-release.yml (B9) runs check-runs, assemble and verify-dir with
read-only permissions. Its `promote` job (B12), behind the research-editorial
environment, runs `approve` (the author and bot rules), `stage` and
`release-section`.
The GitHub store only acts when `stage` is called with it, and creates
releases only as drafts unless --publish is given.
"""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import experiment_evidence as evidence  # noqa: E402  (A1's schema validator and claim checks)
from replay_experiment_evidence import verify_package  # noqa: E402

HEX40 = re.compile(r'[0-9a-f]{40}')
VERSION = re.compile(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)')
STUDY = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
SUMS = 'SHA256SUMS'
BUNDLE_MANIFEST = 'bundle-manifest.json'
# Owner decision 12 (#123): generated evidence data is CC0 1.0. Every release section records it, and every
# bundle carries the repository's LICENSE-DATA as it stood at the candidate, so a downloaded bundle states its terms.
DATA_LICENSE = 'CC0-1.0'
DATA_LICENSE_FILE = 'LICENSE-DATA'
REVIEW_FILES = ('methods-review.json', 'replay-receipt.json')
ACCEPTED = ('accept', 'accept_with_limits')
TIME = r'^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?(?:Z|[+-][0-9]{2}:[0-9]{2})$'
LOGIN = r'^[A-Za-z0-9][A-Za-z0-9-]{0,38}(?:\[bot\])?$'
DIGEST = r'^[0-9a-f]{64}$'
TABLE_COLUMNS = ('claim', 'type', 'region', 'field', 'value', 'denominator_field', 'denominator', 'unit', 'expected')

# The second editor's records under methodology/editions/<study>/v<M>.<m>/review/.
# They sit outside the bundle and cite its digests, so a review written after
# reading the bundle cannot change what it reviewed. Same validator subset as A1.
METHODS_REVIEW_SCHEMA = {
    'type': 'object', 'additionalProperties': False,
    'required': ['schema_version', 'study', 'version', 'reviewer', 'decision', 'edition_digest',
                 'bundle_manifest_sha256', 'claim', 'limits', 'replay_evidence', 'at', 'consent_to_credit'],
    'properties': {
        'schema_version': {'const': 1},
        'study': {'type': 'string', 'pattern': '^[a-z0-9]+(?:-[a-z0-9]+)*$'},
        'version': {'type': 'string', 'pattern': '^(?:0|[1-9][0-9]*)\\.(?:0|[1-9][0-9]*)$'},
        'reviewer': {'type': 'string', 'pattern': LOGIN},
        'decision': {'enum': ['accept', 'accept_with_limits', 'reject']},
        'edition_digest': {'type': 'string', 'pattern': DIGEST},
        'bundle_manifest_sha256': {'type': 'string', 'pattern': DIGEST},
        'claim': {'type': 'string', 'minLength': 1},
        'limits': {'type': 'array', 'items': {'type': 'string', 'minLength': 1}},
        'replay_evidence': {'type': 'string', 'minLength': 1},
        'at': {'type': 'string', 'pattern': TIME},
        'consent_to_credit': {'type': 'boolean'},
        # Owner decision on #127: while no second editor exists, the owner may review their own study, recorded
        # with independent false and the disclosure. Absent means independent.
        'independent': {'type': 'boolean'},
        'disclosure': {'const': 'reviewed by the author as owner; no independent reviewer'},
    },
}


class ReleaseError(ValueError):
    """Base class: every refusal names its kind, so a workflow log says which check stopped it."""


class WrongRefError(ReleaseError):
    """The candidate is not the checked-out commit or not on main."""


class ManifestError(ReleaseError):
    """edition.json is absent, invalid, or its digest or identity is wrong."""


class PackageError(ReleaseError):
    """The pinned evidence package is absent, altered, or has a failing control."""


class ArticleError(ReleaseError):
    """The article differs from the manifest or from the result it reports."""


class ReviewError(ReleaseError):
    """A review record is missing, rejects, or cites other bytes."""


class TamperError(ReleaseError):
    """A release file differs from its recorded digest."""


class IncompleteError(ReleaseError):
    """A release file is missing, or an unlisted file is present (a partial upload)."""


class DuplicateReleaseError(ReleaseError):
    """A published release or a tag with this name already exists."""


class RehearsalError(ReleaseError):
    """A manifest marked rehearsal: true may never be published."""


class ApprovalError(ReleaseError):
    """The author rule or the bot rule refuses this release, or no approval exists."""


class ReplayError(ReleaseError):
    """The machine replay receipt was made by another run or attempt than the one recorded."""


class RunRecordError(ReleaseError):
    """runs[] or the protocol registration disagrees with the Actions record, or no record exists."""


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False)


def edition_digest(manifest):
    return sha256(canonical(manifest['edition']).encode('utf-8'))


def pretty(value):
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n').encode('utf-8')


def edition_folder(study, version):
    return f'methodology/editions/{study}/v{version}'


def tag_name(study, version):
    return f'edition/{study}/v{version}'


def asset_names(study, version):
    stem = f'{study}-v{version}'
    return f'{stem}-edition.tar', f'{stem}-tables.csv'


def git(root, *args, binary=False):
    output = subprocess.run(['git', *args], cwd=root, capture_output=True, check=False)
    if output.returncode:
        raise subprocess.CalledProcessError(output.returncode, ['git', *args], output.stdout, output.stderr)
    return output.stdout if binary else output.stdout.decode().strip()


def run_verifier(root, candidate, manifest):
    """experiment_edition.py verify --for-release (A11b) at the candidate; returns its warning lines.

    It reads the repository's history (the protocol's commits, people.json at the release), so it runs in a
    detached git worktree of the candidate, not in the exported Tree, which has no .git. --for-release turns rule
    8's "no confirmation entry" warning and rule 5's stale article or claims into problems, so such a candidate is
    refused here, not after it has been tagged. Other warnings, such as rule 5's checker drift, still pass and are
    returned for the log."""
    with tempfile.TemporaryDirectory(prefix='edition-verify-') as temporary:
        work = Path(temporary) / 'candidate'
        git(root, 'worktree', 'add', '--detach', '--quiet', str(work), candidate)
        try:
            checked = subprocess.run([sys.executable, '-I', 'scripts/experiment_edition.py', 'verify', manifest,
                                      '--for-release'],
                                     cwd=work, capture_output=True, text=True)
        finally:
            subprocess.run(['git', 'worktree', 'remove', '--force', str(work)], cwd=root, capture_output=True)
    if checked.returncode:
        output = '\n'.join(part for part in (checked.stdout.strip(), checked.stderr.strip()) if part)
        raise ManifestError(f'experiment_edition.py verify: {output}')
    return [line for line in checked.stdout.splitlines() if line.startswith('warning:')]


def check_ref(root, candidate, main_ref):
    """Wrong-ref test: the candidate must be the checkout and an ancestor of main."""
    if not HEX40.fullmatch(candidate or ''):
        raise WrongRefError(f'candidate must be a full 40-hex commit, got {candidate!r}')
    try:
        commit = git(root, 'rev-parse', '--verify', '--quiet', f'{candidate}^{{commit}}')
    except subprocess.CalledProcessError:
        raise WrongRefError(f'candidate {candidate} is not a commit in this repository') from None
    head = git(root, 'rev-parse', 'HEAD')
    if commit != head:
        raise WrongRefError(f'candidate {candidate} is not the checked-out commit {head}')
    if subprocess.run(['git', 'merge-base', '--is-ancestor', candidate, main_ref], cwd=root,
                      capture_output=True).returncode:
        raise WrongRefError(f'candidate {candidate} is not on {main_ref}')


class Tree:
    """Read-only view of the repository at one commit, exported to a temporary directory."""

    def __init__(self, root, commit):
        self._temporary = tempfile.TemporaryDirectory(prefix='edition-release-')
        self.path = Path(self._temporary.name)
        archive = git(root, 'archive', '--format=tar', commit, binary=True)
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
            for member in tar.getmembers():
                if member.issym() or member.islnk():
                    raise PackageError(f'symbolic or hard link in the candidate tree: {member.name}')
            tar.extractall(self.path, filter='data')

    def close(self):
        self._temporary.cleanup()

    def file(self, relative, error=ManifestError, what='file'):
        path = PurePosixPath(relative)
        if path.is_absolute() or '..' in path.parts:
            raise error(f'unsafe path for {what}: {relative}')
        target = self.path / relative
        if not target.is_file() or target.is_symlink():
            raise error(f'{what} {relative} is absent at the candidate')
        return target.read_bytes()

    def files_under(self, relative):
        folder = self.path / relative
        return sorted(p.relative_to(self.path).as_posix() for p in folder.rglob('*') if p.is_file())


def load_manifest(raw, study, version, where):
    try:
        manifest = json.loads(raw, parse_constant=evidence.reject_constant)
    except ValueError as error:
        raise ManifestError(f'{where}: not JSON: {error}') from None
    return check_manifest(manifest, study, version, where)


def check_manifest(manifest, study, version, where, schema=None):
    if schema is not None:
        errors = evidence.schema_errors(manifest, schema)
        if errors:
            raise ManifestError(f'{where}: ' + '; '.join(errors))
    if manifest.get('edition_digest') != edition_digest(manifest):
        raise ManifestError(f'{where}: edition_digest {manifest.get("edition_digest")} differs from the '
                            f'recomputed {edition_digest(manifest)}')
    edition = manifest['edition']
    if (edition['study'], edition['version']) != (study, version):
        raise ManifestError(f'{where}: names {edition["study"]} v{edition["version"]}, expected {study} v{version}')
    return manifest


def check_package(tree, edition):
    """The pinned package: present, intact, the right study, every control passing."""
    source, study = edition['source'], edition['study']
    expected = f'methodology/evidence/{source["commit"]}'
    if source['package'] != expected:
        raise PackageError(f'source.package {source["package"]} is not {expected}')
    package = tree.path / expected
    if not (package / 'manifest.json').is_file():
        raise PackageError(f'package {expected} is absent at the candidate')
    try:
        receipt = verify_package(package)
    except (ValueError, KeyError, OSError) as error:
        raise PackageError(f'package {expected}: {error}') from None
    if sha256((package / 'manifest.json').read_bytes()) != source['package_manifest_sha256']:
        raise PackageError(f'package {expected}: manifest.json differs from source.package_manifest_sha256')
    if receipt['source_commit'] != source['commit']:
        raise PackageError(f'package {expected}: receipt names source {receipt["source_commit"]}')
    results = [r for r in receipt['results'] if r['study'] == study]
    if len(results) != 1:
        raise PackageError(f'package {expected}: study {study} is absent')
    result = results[0]
    controls = result['controls']
    failing = sorted(name for name, verdict in controls.items() if verdict is not True)
    if not controls or failing:
        raise PackageError(f'package {expected}: failing control(s) {failing or "none recorded"}')
    analysis = edition['analysis']
    if (analysis['controls'], analysis['controls_passed']) != (len(controls), len(controls)):
        raise PackageError(f'analysis records {analysis["controls_passed"]} of {analysis["controls"]} controls; '
                           f'the package has {len(controls)} passing')
    result_path = package / analysis['result']['path']
    if not result_path.is_file():
        raise PackageError(f'package {expected}: result {analysis["result"]["path"]} is absent')
    raw = result_path.read_bytes()
    if sha256(raw) != analysis['result']['sha256'] or sha256(raw) != result['result_sha256']:
        raise PackageError(f'package {expected}: result digest differs from the manifest or receipt')
    for script in analysis['scripts']:
        if receipt['inputs'].get(script['path']) != script['sha256']:
            raise PackageError(f'analysis script {script["path"]} differs from the package inputs')
    for figure in edition.get('figures') or []:
        path, digest = figure.get('path'), figure.get('sha256')
        if path is None and digest is None:
            continue  # a figure with no committed asset pins nothing
        if path is None or digest is None:
            raise PackageError(f'figure {figure.get("name")!r} records a path or a sha256 without the other')
        if (not path.startswith('images/experiments/') or '..' in PurePosixPath(path).parts
                or PurePosixPath(path).as_posix() != path):
            raise PackageError(f'figure {figure.get("name")!r} asset {path} is not a normalised path under '
                               'images/experiments/')
        copy = package / 'inputs' / path
        if receipt['inputs'].get(path) != digest or not copy.is_file() or sha256(copy.read_bytes()) != digest:
            raise PackageError(f'figure {figure.get("name")!r} asset {path} differs from the package inputs')
    receipt_digest = sha256((package / 'receipt.json').read_bytes())
    for run in edition['runs']:
        if run['role'] == 'primary' and run['receipt_sha256'] not in (None, receipt_digest):
            raise PackageError(f'primary run {run["run_id"]} cites receipt {run["receipt_sha256"]}, '
                               f'the package holds {receipt_digest}')
    # Exact digits, as verify (rule 4) and run_experiments.py read a result: check_article binds this result with
    # evidence.verify_article, which refuses a float, so a bound decimal value would fail assembly otherwise.
    return json.loads(raw, parse_float=evidence.Decimal)


def check_protocol(tree, edition):
    protocol = edition['protocol']
    raw = tree.file(protocol['path'], ManifestError, 'protocol')
    if sha256(raw) != protocol['sha256']:
        raise ManifestError(f'protocol {protocol["path"]} differs from protocol.sha256')
    schema = json.loads(tree.file('methodology/schemas/protocol.schema.json'))
    errors = evidence.schema_errors(json.loads(raw), schema)
    if errors:
        raise ManifestError(f'{protocol["path"]}: ' + '; '.join(errors))
    ledger = edition['case_ledger']
    members = [protocol['path']]
    if ledger['kind'] == 'file':
        if sha256(tree.file(ledger['path'], ManifestError, 'case ledger')) != ledger['sha256']:
            raise ManifestError(f'case ledger {ledger["path"]} differs from case_ledger.sha256')
        members.append(ledger['path'])
    return members


def check_article(tree, edition, result):
    """Article bytes equal the manifest's, and every bound value equals the reviewed result."""
    article, study = edition['article'], edition['study']
    if article['status'] == 'no_article':
        return None, []
    raw = tree.file(article['source_path'], ArticleError, 'article')
    if sha256(raw) != article['sha256']:
        raise ArticleError(f'{article["source_path"]}: digest {sha256(raw)} differs from article.sha256 '
                           f'{article["sha256"]}')
    claims = f'methodology/{study}/claims.json'
    if sha256(tree.file(claims, ArticleError, 'claims file')) != article['claims_sha256']:
        raise ArticleError(f'{claims} differs from article.claims_sha256')
    try:
        coverage = evidence.verify_article(tree.path, study, result)
    except (ValueError, KeyError) as error:
        raise ArticleError(f'{article["source_path"]}: {error}') from None
    if coverage['article'] != article['source_path'] or coverage['status'] != article['status']:
        raise ArticleError(f'claims resolve to {coverage["article"]} ({coverage["status"]}), the manifest names '
                           f'{article["source_path"]} ({article["status"]})')
    rendered = {(r['claim'], r['field']): r['expected'] for r in coverage['records']}
    for primary in article['primary']:
        found = rendered.get((primary['claim'], primary['field']))
        if found != primary['expected']:
            raise ArticleError(f'primary claim {primary["claim"]}: the manifest says {primary["expected"]!r}, '
                               f'the result renders {found!r}')
    return article['source_path'], coverage['records']


def tables_csv(records):
    """Accessible table of every bound value, one row per claim and region."""
    rows = {}
    for record in records:
        rows[(record['claim'], record['region'])] = [
            record['claim'], record.get('type', ''), record['region'], record['field'], record['value'],
            record.get('denominator_field') or '', '' if record.get('denominator') is None else record['denominator'],
            record.get('unit') or '', record['expected']]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(TABLE_COLUMNS)
    for key in sorted(rows):
        writer.writerow(['' if value is None else value for value in rows[key]])
    return buffer.getvalue().encode('utf-8')


def deterministic_tar(members):
    """Plain uncompressed tar: sorted names, files only, zero times, fixed owner and mode."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode='w', format=tarfile.PAX_FORMAT) as tar:
        for name in sorted(members):
            raw = members[name]
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(raw), 0, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ''
            tar.addfile(info, io.BytesIO(raw))
    return buffer.getvalue()


def check_review(folder, study, version, digest, bundle_digest):
    """The second editor's records: present, accepting, and citing exactly these bytes."""
    records = {}
    for name in REVIEW_FILES:
        path = folder / name
        if not path.is_file():
            raise ReviewError(f'{path.name} is absent from the review folder')
        records[name] = path.read_bytes()
    review = json.loads(records['methods-review.json'])
    errors = evidence.schema_errors(review, METHODS_REVIEW_SCHEMA)
    if errors:
        raise ReviewError('methods-review.json: ' + '; '.join(errors))
    if (review['study'], review['version']) != (study, version):
        raise ReviewError(f'methods-review.json reviews {review["study"]} v{review["version"]}')
    if review['edition_digest'] != digest:
        raise ReviewError(f'methods-review.json cites edition digest {review["edition_digest"]}, '
                          f'this edition is {digest}')
    if review['bundle_manifest_sha256'] != bundle_digest:
        raise ReviewError(f'methods-review.json cites bundle manifest {review["bundle_manifest_sha256"]}, '
                          f'this bundle is {bundle_digest}')
    if review['decision'] not in ACCEPTED:
        raise ReviewError(f'methods review decision is {review["decision"]!r}; a release needs accept '
                          'or accept_with_limits')
    if review['decision'] == 'accept_with_limits' and not review['limits']:
        raise ReviewError('accept_with_limits needs at least one stated limit')
    replay = json.loads(records['replay-receipt.json'])
    if not isinstance(replay, dict) or replay.get('outcome') != 'match':
        raise ReviewError('replay-receipt.json does not record a matching replay')
    return records


def assemble(root, study, version, candidate, out, mode='dry-run', main_ref='origin/main', machine_replay=None,
             log=print):
    """Write the release directory for one edition at one candidate commit; return its SHA256SUMS digest."""
    if not STUDY.fullmatch(study) or not VERSION.fullmatch(version):
        raise ManifestError(f'bad study or version: {study!r} {version!r}')
    if mode not in ('dry-run', 'release'):
        raise ReleaseError(f'unknown mode {mode!r}')
    root, out = Path(root), Path(out)
    check_ref(root, candidate, main_ref)
    tree = Tree(root, candidate)
    try:
        folder = edition_folder(study, version)
        manifest_raw = tree.file(f'{folder}/edition.json', ManifestError, 'edition manifest')
        schema = json.loads(tree.file('methodology/schemas/edition.schema.json'))
        manifest = load_manifest(manifest_raw, study, version, f'{folder}/edition.json')
        check_manifest(manifest, study, version, f'{folder}/edition.json', schema)
        if manifest['release'] is not None:
            raise ManifestError(f'{folder}/edition.json already has a release section')
        edition = manifest['edition']
        verifier = tree.path / 'scripts/experiment_edition.py'
        if verifier.is_file():  # A11b, once merged: its rules apply as well as these
            for warning in run_verifier(root, candidate, f'{folder}/edition.json'):
                log(f'experiment_edition.py verify --for-release: {warning}')
            log('experiment_edition.py verify --for-release: passed')
        else:
            log('experiment_edition.py is not in the candidate (A11b); applied this tool\'s checks only')
        result = check_package(tree, edition)
        members = {f'{folder}/edition.json': manifest_raw,
                   DATA_LICENSE_FILE: tree.file(DATA_LICENSE_FILE, PackageError, 'data licence')}
        package = edition['source']['package']
        for name in tree.files_under(package):
            members[name] = tree.file(name, PackageError)
        for name in check_protocol(tree, edition):
            members[name] = tree.file(name)
        article, records = check_article(tree, edition, result)
        if article:
            members[article] = tree.file(article, ArticleError)
        if list((tree.path / 'methodology' / study).rglob('go.mod')):
            for name in tree.files_under('_third_party'):
                members[name] = tree.file(name, PackageError)
        listing = {'schema_version': 1, 'study': study, 'version': version,
                   'edition_digest': manifest['edition_digest'],
                   'members': [{'path': name, 'bytes': len(raw), 'sha256': sha256(raw)}
                               for name, raw in sorted(members.items())]}
        members[BUNDLE_MANIFEST] = pretty(listing)
        bundle_digest = sha256(members[BUNDLE_MANIFEST])
        bundle_name, tables_name = asset_names(study, version)
        files = {bundle_name: deterministic_tar(members), tables_name: tables_csv(records),
                 'edition.json': manifest_raw, BUNDLE_MANIFEST: members[BUNDLE_MANIFEST]}
        review_folder = tree.path / folder / 'review'
        if mode == 'release' or review_folder.is_dir():
            files.update(check_review(review_folder, study, version, manifest['edition_digest'], bundle_digest))
            check_reviewer(tree, edition, json.loads(files['methods-review.json']))
        if machine_replay is not None:
            files['machine-replay.json'] = Path(machine_replay).read_bytes()
    finally:
        tree.close()
    if out.exists() and any(out.iterdir()):
        raise ReleaseError(f'{out} is not empty')
    out.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        (out / name).write_bytes(raw)
    sums = ''.join(f'{sha256(raw)}  {name}\n' for name, raw in sorted(files.items())).encode()
    (out / SUMS).write_bytes(sums)
    for name in sorted(files):
        log(f'{sha256(files[name])}  {len(files[name]):>9}  {name}')
    log(f'edition_digest {manifest["edition_digest"]}')
    log(f'bundle-manifest.json {bundle_digest}')
    log(f'SHA256SUMS {sha256(sums)}')
    return {'edition_digest': manifest['edition_digest'], 'bundle_manifest_sha256': bundle_digest,
            'sums_sha256': sha256(sums), 'tag': tag_name(study, version), 'files': sorted([*files, SUMS])}


def read_sums(directory):
    path = Path(directory) / SUMS
    if not path.is_file():
        raise IncompleteError(f'{SUMS} is absent from {directory}')
    listed = {}
    for line in path.read_text().splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  ([A-Za-z0-9._@+-]+)', line)
        if not match or match.group(2) in listed or match.group(2) == SUMS:
            raise TamperError(f'{SUMS}: malformed or repeated line {line!r}')
        listed[match.group(2)] = match.group(1)
    return listed


def verify_dir(directory, expected_edition_digest=None, expected_sums=None):
    """Check a release directory on its own: sums, bundle members, digests and review citations."""
    directory = Path(directory)
    if expected_sums and sha256((directory / SUMS).read_bytes() if (directory / SUMS).is_file() else b'') != expected_sums:
        raise TamperError(f'{SUMS} differs from the expected digest {expected_sums}')
    listed = read_sums(directory)
    present = {p.name for p in directory.iterdir() if p.is_file()} - {SUMS}
    if any(p.is_dir() or p.is_symlink() for p in directory.iterdir()):
        raise TamperError(f'{directory} holds a folder or link')
    if listed.keys() - present:
        raise IncompleteError(f'missing release file(s): {sorted(listed.keys() - present)}')
    if present - listed.keys():
        raise IncompleteError(f'file(s) not in {SUMS}: {sorted(present - listed.keys())}')
    for name, digest in sorted(listed.items()):
        if sha256((directory / name).read_bytes()) != digest:
            raise TamperError(f'{name} differs from {SUMS}')
    manifest = json.loads((directory / 'edition.json').read_bytes())
    edition = manifest.get('edition', {})
    study, version = edition.get('study', ''), edition.get('version', '')
    check_manifest(manifest, study, version, 'edition.json')
    if expected_edition_digest and manifest['edition_digest'] != expected_edition_digest:
        raise TamperError(f'edition digest {manifest["edition_digest"]} is not the expected {expected_edition_digest}')
    bundle_name, tables_name = asset_names(study, version)
    for name in (bundle_name, tables_name, BUNDLE_MANIFEST):
        if name not in listed:
            raise IncompleteError(f'{name} is not in {SUMS}')
    listing_raw = (directory / BUNDLE_MANIFEST).read_bytes()
    listing = json.loads(listing_raw)
    if listing.get('edition_digest') != manifest['edition_digest']:
        raise TamperError('bundle-manifest.json cites another edition digest')
    expected = {m['path']: m for m in listing['members']}
    if DATA_LICENSE_FILE not in expected:
        raise IncompleteError(f'the bundle does not carry {DATA_LICENSE_FILE} (owner decision 12)')
    seen = set()
    with tarfile.open(directory / bundle_name, mode='r:') as tar:
        for member in tar:
            path = PurePosixPath(member.name)
            if not member.isfile() or path.is_absolute() or '..' in path.parts or member.name in seen:
                raise TamperError(f'bundle member {member.name!r} is not a plain, unique, relative file')
            seen.add(member.name)
            raw = tar.extractfile(member).read()
            if member.name == BUNDLE_MANIFEST:
                if raw != listing_raw:
                    raise TamperError('the bundle holds a different bundle-manifest.json')
                continue
            record = expected.get(member.name)
            if record is None or record['bytes'] != len(raw) or record['sha256'] != sha256(raw):
                raise TamperError(f'bundle member {member.name} differs from bundle-manifest.json')
            if member.name.endswith(f'v{version}/edition.json') and raw != (directory / 'edition.json').read_bytes():
                raise TamperError('the bundle holds a different edition.json')
    if seen != set(expected) | {BUNDLE_MANIFEST}:
        raise IncompleteError(f'bundle members missing: {sorted(set(expected) | {BUNDLE_MANIFEST} - seen)}')
    if 'methods-review.json' in listed:
        check_review(directory, study, version, manifest['edition_digest'], sha256(listing_raw))
    return {'edition_digest': manifest['edition_digest'], 'bundle_manifest_sha256': sha256(listing_raw),
            'sums_sha256': sha256((directory / SUMS).read_bytes()), 'files': sorted(listed),
            'rehearsal': edition.get('rehearsal'), 'tag': tag_name(study, version)}


class ReleaseStore:
    """Where releases live. Drafts have no git tag; publishing creates the tag at the target commit."""

    def lookup(self, tag):
        """Return {'tag_exists': bool, 'release': None or {'draft': bool, 'assets': [names], 'target': sha}}."""
        raise NotImplementedError

    def create_draft(self, tag, target, title, notes):
        raise NotImplementedError

    def upload(self, tag, path):
        raise NotImplementedError

    def download(self, tag, name, destination):
        raise NotImplementedError

    def publish(self, tag):
        raise NotImplementedError

    def delete_draft(self, tag):
        raise NotImplementedError


class LocalStore(ReleaseStore):
    """A directory standing in for GitHub Releases, for tests and fixtures.

    Layout: <root>/tags.json (published tags) and <root>/releases/<tag with / as __>/{release.json, assets/}.
    """

    def __init__(self, root):
        self.root = Path(root)
        (self.root / 'releases').mkdir(parents=True, exist_ok=True)

    def _folder(self, tag):
        return self.root / 'releases' / tag.replace('/', '__')

    def _tags(self):
        path = self.root / 'tags.json'
        return json.loads(path.read_text()) if path.exists() else {}

    def _record(self, tag):
        path = self._folder(tag) / 'release.json'
        return json.loads(path.read_text()) if path.exists() else None

    def _write(self, tag, record):
        (self._folder(tag) / 'release.json').write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')

    def add_tag(self, tag, target):
        """A tag made outside the release flow, as a person with write access could."""
        tags = self._tags()
        tags[tag] = target
        (self.root / 'tags.json').write_text(json.dumps(tags, indent=2, sort_keys=True) + '\n')

    def lookup(self, tag):
        record = self._record(tag)
        release = None
        if record is not None:
            assets = sorted(p.name for p in (self._folder(tag) / 'assets').iterdir())
            release = {'draft': record['draft'], 'assets': assets, 'target': record['target']}
        return {'tag_exists': tag in self._tags(), 'release': release}

    def create_draft(self, tag, target, title, notes):
        if self._record(tag) is not None:
            raise DuplicateReleaseError(f'a release named {tag} exists')
        (self._folder(tag) / 'assets').mkdir(parents=True)
        self._write(tag, {'tag': tag, 'target': target, 'title': title, 'notes': notes, 'draft': True})

    def upload(self, tag, path):
        target = self._folder(tag) / 'assets' / Path(path).name
        if target.exists():
            raise DuplicateReleaseError(f'{tag} already has an asset {target.name}; assets are never replaced')
        shutil.copyfile(path, target)

    def download(self, tag, name, destination):
        source = self._folder(tag) / 'assets' / name
        if not source.is_file():
            raise IncompleteError(f'{tag} has no asset {name}')
        shutil.copyfile(source, Path(destination) / name)

    def publish(self, tag):
        record = self._record(tag)
        if record is None or not record['draft'] or tag in self._tags():
            raise DuplicateReleaseError(f'{tag} is not an unpublished draft')
        record['draft'] = False
        self._write(tag, record)
        self.add_tag(tag, record['target'])

    def delete_draft(self, tag):
        record = self._record(tag)
        if record is None or not record['draft']:
            raise DuplicateReleaseError(f'{tag} is not a draft; a published release is never deleted here')
        shutil.rmtree(self._folder(tag))


class GitHubStore(ReleaseStore):
    """GitHub Releases through the gh CLI. Never uses --clobber; deletes only drafts."""

    def __init__(self, repository, run=None):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
            raise ReleaseError(f'bad repository {repository!r}')
        self.repository = repository
        self.run = run or self._run

    @staticmethod
    def _run(args):
        result = subprocess.run(args, capture_output=True, text=True)
        if result.returncode:
            raise ReleaseError(f'{" ".join(args[:3])} failed: {result.stderr.strip()}')
        return result.stdout

    def _release(self, tag):
        # Drafts are not served by /releases/tags/<tag>, so page through the list.
        page = 1
        while True:
            batch = json.loads(self.run(['gh', 'api', '-X', 'GET',
                                         f'repos/{self.repository}/releases?per_page=100&page={page}']))
            for release in batch:
                if release['tag_name'] == tag:
                    return release
            if len(batch) < 100:
                return None
            page += 1

    def lookup(self, tag):
        refs = json.loads(self.run(['gh', 'api', '-X', 'GET', f'repos/{self.repository}/git/matching-refs/tags/{tag}']))
        release = self._release(tag)
        return {'tag_exists': any(ref['ref'] == f'refs/tags/{tag}' for ref in refs),
                'release': None if release is None else {
                    'draft': release['draft'], 'assets': sorted(a['name'] for a in release['assets']),
                    'target': release['target_commitish']}}

    def create_draft(self, tag, target, title, notes):
        self.run(['gh', 'release', 'create', tag, '--repo', self.repository, '--draft', '--target', target,
                  '--title', title, '--notes', notes])

    def upload(self, tag, path):
        self.run(['gh', 'release', 'upload', tag, str(path), '--repo', self.repository])

    def download(self, tag, name, destination):
        self.run(['gh', 'release', 'download', tag, '--repo', self.repository, '--pattern', name,
                  '--dir', str(destination)])

    def publish(self, tag):
        self.run(['gh', 'release', 'edit', tag, '--repo', self.repository, '--draft=false'])

    def delete_draft(self, tag):
        release = self._release(tag)
        if release is None or not release['draft']:
            raise DuplicateReleaseError(f'{tag} is not a draft; a published release is never deleted here')
        self.run(['gh', 'api', '-X', 'DELETE', f'repos/{self.repository}/releases/{release["id"]}'])


def open_store(spec):
    kind, _, value = spec.partition(':')
    if kind == 'local' and value:
        return LocalStore(value)
    if kind == 'github' and value:
        return GitHubStore(value)
    raise ReleaseError(f'unknown store {spec!r}; use local:PATH or github:OWNER/REPO')


def stage(store, directory, candidate, publish=False, expected_edition_digest=None, expected_sums=None, log=print,
          extras=()):
    """Draft, upload, read back, then publish or delete the draft. A failure leaves no draft behind.

    extras are files added by the promote job after assembly (approval.json, its attestation bundle,
    machine-replay.json). They are outside SHA256SUMS, so each is read back and compared by digest.
    """
    checked = verify_dir(directory, expected_edition_digest, expected_sums)
    extras = {Path(path).name: Path(path) for path in extras}
    if not HEX40.fullmatch(candidate or ''):
        raise WrongRefError(f'candidate must be a full 40-hex commit, got {candidate!r}')
    if publish and checked['rehearsal'] is not False:
        raise RehearsalError('this manifest is marked rehearsal: true and may not be published')
    tag = checked['tag']
    found = store.lookup(tag)
    if found['tag_exists'] or (found['release'] and not found['release']['draft']):
        raise DuplicateReleaseError(f'{tag}: a published release or git tag already exists')
    if found['release']:
        log(f'{tag}: deleting a leftover draft from an earlier attempt')
        store.delete_draft(tag)
    listed = read_sums(directory)
    names = sorted([*listed, SUMS])
    if len(extras) != len({Path(p).name for p in extras.values()}) or set(extras) & set(names):
        raise IncompleteError(f'extra file names {sorted(extras)} repeat or collide with the release files')
    extra_digests = {name: sha256(path.read_bytes()) for name, path in extras.items()}
    store.create_draft(tag, candidate, tag, f'edition_digest {checked["edition_digest"]}\n'
                                            f'SHA256SUMS {checked["sums_sha256"]}')
    try:
        for name in names:
            store.upload(tag, Path(directory) / name)
        for name, path in sorted(extras.items()):
            store.upload(tag, path)
        expected = sorted([*names, *extras])
        release = store.lookup(tag)['release']
        if release is None or release['assets'] != expected:
            raise IncompleteError(f'{tag}: the draft holds {release and release["assets"]}, expected {expected}')
        with tempfile.TemporaryDirectory(prefix='edition-roundtrip-') as temporary, \
                tempfile.TemporaryDirectory(prefix='edition-roundtrip-extra-') as extra_folder:
            for name in extras:
                store.download(tag, name, extra_folder)
                if sha256((Path(extra_folder) / name).read_bytes()) != extra_digests[name]:
                    raise TamperError(f'{tag}: {name} read back differs from the one uploaded')
            for name in names:
                store.download(tag, name, temporary)
            if sha256((Path(temporary) / SUMS).read_bytes()) != checked['sums_sha256']:
                raise TamperError(f'{tag}: {SUMS} read back differs from the one uploaded')
            verify_dir(temporary, checked['edition_digest'], checked['sums_sha256'])
    except Exception:
        store.delete_draft(tag)
        raise
    if publish:
        store.publish(tag)
        log(f'{tag}: published at {candidate}')
    else:
        store.delete_draft(tag)
        log(f'{tag}: draft round trip passed; draft deleted (publish not requested)')
    return {**checked, 'published': bool(publish), 'extras': extra_digests}


# ------------------------------------------------------------- promote (B12): who may release
EDITORIAL_ENVIRONMENT = 'research-editorial'
PEOPLE = '.github/research-desk/people.json'


def is_bot(login):
    return not login or login.endswith('[bot]')


def article_authors(raw):
    """Author slugs from an article's front matter (`author:` as a string or a list)."""
    front, _ = evidence.front_matter(raw.decode('utf-8') if isinstance(raw, bytes) else raw)
    value = front.get('author')
    slugs = [value] if isinstance(value, str) and value else list(value or [])
    if not slugs or not all(isinstance(s, str) and STUDY.fullmatch(s) for s in slugs):
        raise ApprovalError(f'the article names no usable author slug: {value!r}')
    return slugs


# Owner decision on #127 (7 December 2026): while no second editor exists, the owner may approve an article they
# wrote. The approval then says so in approval.json, in release.editorial_approval and in the appendix.
OWNER_DISCLOSURE = 'approved by the author as owner; no independent approver'
REVIEW_DISCLOSURE = 'reviewed by the author as owner; no independent reviewer'


def authorize(approvals, slugs, people, triggering_actor, owner=None, second_editors=()):
    """GitHub stops only the person who started the run from approving; this also stops every author.

    The one exception (owner decision on #127): the owner, as the only approver, while `second_editors` in
    people.json is empty. Every other approval by an author is refused.

    approvals is GET /repos/{owner}/{repo}/actions/runs/{run_id}/approvals.
    Returns (logins by slug, approver, independent).
    """
    if is_bot(triggering_actor):
        raise ApprovalError(f'the run was triggered by {triggering_actor!r}; a bot may not start a release')
    unmapped = [slug for slug in slugs if slug not in people]
    if unmapped:
        raise ApprovalError(f'author(s) {unmapped} are not in {PEOPLE}; an unmapped author is a refusal')
    authors = {slug: people[slug] for slug in slugs}
    relevant = [a for a in approvals
                if any(e.get('name') == EDITORIAL_ENVIRONMENT for e in a.get('environments', []))]
    if any(a.get('state') != 'approved' for a in relevant):
        raise ApprovalError(f'a reviewer rejected the {EDITORIAL_ENVIRONMENT} deployment')
    approvers = sorted({a['user']['login'] for a in relevant})
    if not approvers:
        raise ApprovalError(f'no approval for {EDITORIAL_ENVIRONMENT} on this run')
    if any(is_bot(login) for login in approvers):
        raise ApprovalError(f'a bot approved: {approvers}')
    conflicted = sorted(set(approvers) & set(authors.values()))
    if not conflicted:
        return authors, approvers[0], True
    if owner_may_approve(approvers, owner, second_editors):
        return authors, owner, False
    raise ApprovalError(f'{conflicted} approved but wrote the article; an author never approves their own '
                        'edition, whoever dispatched the run (the owner alone may, and only while '
                        f'{PEOPLE} names no second editor)')


def owner_may_approve(approvers, owner, second_editors):
    """The owner is the only approver and no second editor exists."""
    return bool(owner) and not is_bot(owner) and list(approvers) == [owner] and not list(second_editors or [])


def approval_problems(approver, authors, independent, disclosure, owner=None, second_editors=None,
                      role='approver', expected=OWNER_DISCLOSURE):
    """The recorded approval (or, with role='reviewer' and expected=REVIEW_DISCLOSURE, the methods review) obeys
    the author rule. owner and second_editors are None where people.json is not at hand; the record alone is then
    checked."""
    problems = []
    if independent is None:
        independent = True
    if approver not in set(authors):
        if not independent or disclosure is not None:
            problems.append(f'{role} {approver} is not an author, so the record is independent and carries no '
                            'disclosure')
        return problems
    if independent:
        problems.append(f'{role} {approver} is an author of the article')
        return problems
    if disclosure != expected:
        problems.append(f'{role} {approver} is an author; the record must say {expected!r}')
    if owner is not None and approver != owner:
        problems.append(f'{role} {approver} is an author and not the owner {owner}')
    if second_editors:
        problems.append(f'{role} {approver} is an author, and a second editor exists: {sorted(second_editors)}')
    return problems


def check_reviewer(tree, edition, review):
    """The methods reviewer is not an author of the article, except the owner while no second editor exists
    (owner decision on #127), and then the review says so."""
    source = (edition.get('article') or {}).get('source_path')
    if not source:
        return
    slugs = article_authors(tree.file(source, ArticleError, 'article'))
    roster = json.loads(tree.file(PEOPLE, ReviewError, 'people file'))
    unmapped = [slug for slug in slugs if slug not in roster['authors']]
    if unmapped:
        raise ReviewError(f'author(s) {unmapped} are not in {PEOPLE}; an unmapped author is a refusal')
    authors = {roster['authors'][slug] for slug in slugs}
    problems = approval_problems(review['reviewer'], authors, review.get('independent'), review.get('disclosure'),
                                 roster.get('owner') or '', roster.get('second_editors') or [],
                                 role='reviewer', expected=REVIEW_DISCLOSURE)
    if problems:
        raise ReviewError('methods-review.json: ' + '; '.join(problems))


def approval_record(directory, candidate, authors, approver, approvals, triggering_actor, run_id, attempt,
                    extras, at, independent=True):
    """approval.json: what was approved, by whom, for which bytes. Attested by the promote job."""
    checked = verify_dir(directory)
    edition = json.loads((Path(directory) / 'edition.json').read_text())['edition']
    comments = [a.get('comment') or '' for a in approvals if a['user']['login'] == approver]
    return {'schema_version': 1, 'study': edition['study'], 'version': edition['version'], 'tag': checked['tag'],
            'candidate': candidate, 'edition_digest': checked['edition_digest'],
            'bundle_manifest_sha256': checked['bundle_manifest_sha256'], 'sums_sha256': checked['sums_sha256'],
            'extras': {Path(p).name: sha256(Path(p).read_bytes()) for p in extras},
            'authors': authors, 'approver': approver, 'comment': comments[0] if comments else '',
            'approvals': approvals, 'triggering_actor': triggering_actor, 'run_id': str(run_id),
            'attempt': int(attempt), 'at': at, **approval_basis(independent)}


def review_basis(independent):
    """The methods review's two fields, as approval_basis gives the approval's."""
    return {'independent': True} if independent else {'independent': False, 'disclosure': REVIEW_DISCLOSURE}


def approval_basis(independent):
    """The two fields that say whether the approver is independent of the article's authors."""
    return {'independent': True} if independent else {'independent': False, 'disclosure': OWNER_DISCLOSURE}


def release_section(directory, approval, machine_replay, run_id, attempt, deployment_id, published_at, schema):
    """The exact `release` object for edition.json, written by experiment_edition.py release (A11b)."""
    directory = Path(directory)
    review = json.loads((directory / 'methods-review.json').read_text())
    replay = json.loads(Path(machine_replay).read_text())
    made = replay.get('host') or {}
    if (str(made.get('run_id')), str(made.get('attempt'))) != (str(run_id), str(attempt)):
        raise ReplayError(f'the machine replay was made in run {made.get("run_id")} attempt {made.get("attempt")}, '
                          f'not run {run_id} attempt {attempt}')
    edition = json.loads((directory / 'edition.json').read_text())['edition']
    bundle, _ = asset_names(edition['study'], edition['version'])
    raw = (directory / bundle).read_bytes()
    section = {
        'tag': approval['tag'],
        'asset': {'name': bundle, 'sha256': sha256(raw), 'bytes': len(raw)},
        'machine_replay': {'run_id': str(run_id), 'attempt': int(attempt), 'matched': replay.get('outcome') == 'match',
                           'at': replay['replayed_at']},
        'methods_review': {**{key: review[key] for key in ('reviewer', 'decision', 'edition_digest',
                                                           'replay_evidence', 'at', 'consent_to_credit')},
                           **({'limits': review['limits']} if review['limits'] else {}),
                           **review_basis(review.get('independent', True))},
        'editorial_approval': {'authors': sorted(set(approval['authors'].values())), 'approver': approval['approver'],
                               'decision': 'approve', 'edition_digest': approval['edition_digest'],
                               'deployment_id': deployment_id, 'at': approval['at'],
                               **approval_basis(approval.get('independent', True))},
        'data_license': DATA_LICENSE, 'published_at': published_at, 'superseded_by': None}
    errors = evidence.schema_errors(section, schema['properties']['release'])
    if errors:
        raise ManifestError('release section: ' + '; '.join(errors))
    return section


def gh_fetch(path):
    """GET an API path with gh; None when GitHub answers 404 or 410 (the run is gone)."""
    result = subprocess.run(['gh', 'api', '-X', 'GET', '-H', 'X-GitHub-Api-Version: 2022-11-28', path],
                            capture_output=True, text=True)
    if result.returncode == 0:
        return json.loads(result.stdout)
    if re.search(r'HTTP 404|HTTP 410|Not Found', result.stderr):
        return None
    raise RunRecordError(f'GET {path} failed: {result.stderr.strip()}')


def run_record(repository, run_id, attempts, fetch, provenance):
    """The run and the wanted attempts, from the live API or else from the committed provenance record.

    A committed record is provenance/runs/<run_id>.json holding {"run": <GET runs/{id}>,
    "attempts": {"<n>": <GET runs/{id}/attempts/{n}>}}, as the API returned them.
    """
    run = fetch(f'repos/{repository}/actions/runs/{run_id}')
    if run is not None:
        count = run.get('run_attempt', 1)
        found = {}
        for number in sorted(set(range(1, count + 1)) | set(attempts)):
            found[number] = fetch(f'repos/{repository}/actions/runs/{run_id}/attempts/{number}')
        return run, found, 'live Actions API'
    path = Path(provenance) / 'runs' / f'{run_id}.json'
    if not path.is_file():
        raise RunRecordError(f'run {run_id} is no longer served by the API and {path.name} is not committed '
                             f'under provenance/runs/')
    record = json.loads(path.read_text())
    return record['run'], {int(n): a for n, a in record['attempts'].items()}, f'committed record provenance/runs/{path.name}'


def check_runs(manifest, repository, fetch, provenance, log=print):
    """runs[] omits no attempt of a listed run and matches each attempt; the registration run exists."""
    edition = manifest['edition']
    listed = {}
    for run in edition['runs']:
        if run['run_id'] is not None:
            listed.setdefault(run['run_id'], {})[run['attempt']] = run
    registration = edition['protocol']['registration']
    for run_id in sorted(set(listed) | {registration['run_id']}, key=int):
        wanted = listed.get(run_id, {})
        run, attempts, source = run_record(repository, run_id, wanted, fetch, provenance)
        log(f'run {run_id}: {source}')
        if run_id == registration['run_id'] and run.get('head_sha') != registration['commit']:
            raise RunRecordError(f'registration run {run_id} ran at {run.get("head_sha")}, the protocol was '
                                 f'registered at {registration["commit"]}')
        if not wanted:
            continue
        expected = set(range(1, run.get('run_attempt', 1) + 1))
        if set(wanted) != expected:
            raise RunRecordError(f'run {run_id} has attempt(s) {sorted(expected)}; runs[] lists {sorted(wanted)}')
        for number, entry in sorted(wanted.items()):
            attempt = attempts.get(number)
            if attempt is None:
                raise RunRecordError(f'run {run_id} attempt {number}: no record')
            observed = {'source_commit': attempt.get('head_sha'), 'event': attempt.get('event'),
                        'conclusion': attempt.get('conclusion'),
                        'actor': (attempt.get('actor') or {}).get('login'),
                        'started_at': attempt.get('run_started_at')}
            for key, value in observed.items():
                if entry[key] != value:
                    raise RunRecordError(f'run {run_id} attempt {number}: {key} is {value!r} in the Actions record, '
                                         f'{entry[key]!r} in runs[]')


def main(argv=None, fetch=gh_fetch):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    build = commands.add_parser('assemble', help='write the release directory for one candidate')
    build.add_argument('--root', type=Path, default=Path.cwd())
    build.add_argument('--study', required=True)
    build.add_argument('--version', required=True)
    build.add_argument('--candidate', required=True)
    build.add_argument('--out', type=Path, required=True)
    build.add_argument('--mode', choices=('dry-run', 'release'), default='dry-run')
    build.add_argument('--main-ref', default='origin/main')
    build.add_argument('--machine-replay', type=Path)
    build.add_argument('--outputs', type=Path, help='append the digests as KEY=VALUE lines (GITHUB_OUTPUT)')
    check = commands.add_parser('verify-dir', help='verify a release directory')
    check.add_argument('directory', type=Path)
    check.add_argument('--edition-digest')
    check.add_argument('--sums-sha256')
    runs = commands.add_parser('check-runs', help='compare runs[] with the Actions API or committed records')
    runs.add_argument('--root', type=Path, default=Path.cwd())
    runs.add_argument('--study', required=True)
    runs.add_argument('--version', required=True)
    runs.add_argument('--candidate', required=True)
    runs.add_argument('--repository', required=True)
    push = commands.add_parser('stage', help='draft, upload, read back, then publish or delete the draft')
    push.add_argument('directory', type=Path)
    push.add_argument('--store', required=True)
    push.add_argument('--candidate', required=True)
    push.add_argument('--edition-digest')
    push.add_argument('--sums-sha256')
    push.add_argument('--publish', action='store_true')
    push.add_argument('--extra', type=Path, action='append', default=[], help='a file added after assembly')
    grant = commands.add_parser('approve', help='apply the author and bot rules; write approval.json')
    grant.add_argument('directory', type=Path)
    grant.add_argument('--root', type=Path, default=Path.cwd())
    grant.add_argument('--candidate', required=True)
    grant.add_argument('--approvals', type=Path, required=True, help='GET .../actions/runs/{id}/approvals')
    grant.add_argument('--triggering-actor', required=True)
    grant.add_argument('--run-id', required=True)
    grant.add_argument('--attempt', required=True)
    grant.add_argument('--extra', type=Path, action='append', default=[])
    grant.add_argument('--at', required=True)
    grant.add_argument('--out', type=Path, required=True)
    section = commands.add_parser('release-section', help='write the release object for edition.json')
    section.add_argument('directory', type=Path)
    section.add_argument('--root', type=Path, default=Path.cwd())
    section.add_argument('--candidate', required=True)
    section.add_argument('--approval', type=Path, required=True)
    section.add_argument('--machine-replay', type=Path, required=True)
    section.add_argument('--replay-run-id', required=True)
    section.add_argument('--replay-attempt', required=True)
    section.add_argument('--deployment-id', type=int)
    section.add_argument('--published-at')
    section.add_argument('--out', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == 'assemble':
            outcome = assemble(args.root, args.study, args.version, args.candidate, args.out, args.mode,
                               args.main_ref, args.machine_replay)
            if args.outputs:
                with args.outputs.open('a') as handle:
                    for key in ('edition_digest', 'bundle_manifest_sha256', 'sums_sha256', 'tag'):
                        handle.write(f'{key}={outcome[key]}\n')
        elif args.command == 'verify-dir':
            outcome = verify_dir(args.directory, args.edition_digest, args.sums_sha256)
            print(f'verified {len(outcome["files"])} files; edition_digest {outcome["edition_digest"]}; '
                  f'SHA256SUMS {outcome["sums_sha256"]}')
        elif args.command == 'check-runs':
            if not STUDY.fullmatch(args.study) or not VERSION.fullmatch(args.version):
                raise ManifestError(f'bad study or version: {args.study!r} {args.version!r}')
            folder = edition_folder(args.study, args.version)
            tree = Tree(args.root, args.candidate)
            try:
                manifest = load_manifest(tree.file(f'{folder}/edition.json'), args.study, args.version,
                                         f'{folder}/edition.json')
                check_runs(manifest, args.repository, fetch, tree.path / folder / 'provenance')
            finally:
                tree.close()
        elif args.command == 'approve':
            edition = json.loads((args.directory / 'edition.json').read_text())['edition']
            tree = Tree(args.root, args.candidate)
            try:
                slugs = article_authors(tree.file(edition['article']['source_path'], ArticleError, 'article'))
                roster = json.loads(tree.file(PEOPLE, ApprovalError, 'people file'))
            finally:
                tree.close()
            approvals = json.loads(args.approvals.read_text())
            authors, approver, independent = authorize(approvals, slugs, roster['authors'], args.triggering_actor,
                                                       roster.get('owner'), roster.get('second_editors') or [])
            record = approval_record(args.directory, args.candidate, authors, approver, approvals,
                                     args.triggering_actor, args.run_id, args.attempt, args.extra, args.at,
                                     independent)
            args.out.write_bytes(pretty(record))
            basis = 'independent' if independent else OWNER_DISCLOSURE
            print(f'approved by {approver} ({basis}); authors {sorted(authors.values())}; '
                  f'triggered by {args.triggering_actor}')
        elif args.command == 'release-section':
            tree = Tree(args.root, args.candidate)
            try:
                schema = json.loads(tree.file('methodology/schemas/edition.schema.json'))
            finally:
                tree.close()
            written = release_section(args.directory, json.loads(args.approval.read_text()), args.machine_replay,
                                      args.replay_run_id, args.replay_attempt, args.deployment_id, args.published_at,
                                      schema)
            args.out.write_bytes(pretty(written))
        else:
            stage(open_store(args.store), args.directory, args.candidate, args.publish,
                  args.edition_digest, args.sums_sha256, extras=args.extra)
    except ReleaseError as error:
        print(f'edition_release: {type(error).__name__}: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
