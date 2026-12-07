#!/usr/bin/env python3
"""Deploy-time checks for the published site (B5, #125). Standard library only.

    edition_gate.py editions --commit SHA --clock TIME [--data FILE] --out SITE/research-editions.json
    edition_gate.py build-record --site SITE --commit SHA --attempt N --clock TIME [--data DIR] --out DIR
    edition_gate.py unpack --tar ARTIFACT.tar --out DIR
    edition_gate.py site-digest --site SITE [--record DIR]
    edition_gate.py postverify --url URL --sha256 HEX [--timeout SECONDS] [--interval SECONDS]
    edition_gate.py gate --mode report [--root DIR] [--source github|DIR] [--repository OWNER/NAME]
                         [--served-url URL|auto|none] [--allow-mutable] [--summary FILE]

`build` in .github/workflows/deploy.yml writes research-editions.json into the site and a deploy record
beside it: the run's single clock, the commit it built, the run attempt, the embargo and Bitcoin data the
build used, and a sorted SHA-256 list of every file in the site. `verify` unpacks the Pages artifact with
`unpack`, checks it against that list with `site-digest --record`, and runs scripts/assert_embargo.rb on
those bytes with the recorded clock and data. `postverify` fetches the served research-editions.json and
compares it with the bytes the build wrote.

`gate --mode report` (B10) classifies every post and checks every released research edition, then prints
what an enforcing gate would do; it changes nothing and always exits 0. The rules are design points 3 and 4
of the #125 plan: a research edition is a post whose slug is in STUDIES in scripts/run_experiments.py or
has methodology/<slug>/experiment.py; it is released when methodology/editions/<study>/v<M>.<m>/edition.json
has `rehearsal: false` and a filled `release` section; each released edition must pass the chain.

The file list follows actions/upload-pages-artifact v3: files only, symbolic links followed, and any path
with a `.git` or `.github` component left out, because its tar step excludes those names.
"""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.request

RECORD = 'record.json'
FILES = 'files.sha256'
DATA_FILES = ('embargoes.yml', 'bitcoin.yml')
SKIPPED_NAMES = {'.git', '.github'}
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')
CLOCK = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z')


class GateError(ValueError):
    pass


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def pretty(document):
    return json.dumps(document, indent=2, sort_keys=True, ensure_ascii=False) + '\n'


def check_clock(clock):
    if not CLOCK.fullmatch(clock or ''):
        raise GateError(f'clock {clock!r} is not a UTC time like 2026-12-15T14:00:00Z')
    return clock


def check_commit(commit):
    if not SHA.fullmatch(commit or ''):
        raise GateError(f'commit {commit!r} is not a full lowercase SHA-1')
    return commit


def site_files(site):
    """Map each served path (POSIX, relative to SITE) to the SHA-256 of its bytes."""
    site = Path(site)
    if not site.is_dir():
        raise GateError(f'no site directory at {site}')
    files = {}
    for folder, directories, names in os.walk(site, followlinks=True):
        directories[:] = sorted(name for name in directories if name not in SKIPPED_NAMES)
        for name in names:
            if name in SKIPPED_NAMES:
                continue
            path = Path(folder) / name
            if not path.is_file():
                continue
            relative = PurePosixPath(*path.relative_to(site).parts).as_posix()
            files[relative] = sha256(path.read_bytes())
    return dict(sorted(files.items()))


def file_list(files):
    return ''.join(f'{digest}  {path}\n' for path, digest in sorted(files.items()))


def parse_file_list(text):
    files = {}
    for number, line in enumerate(text.splitlines(), 1):
        digest, separator, path = line.partition('  ')
        if not separator or not DIGEST.fullmatch(digest) or not path or path in files:
            raise GateError(f'{FILES} line {number} is malformed or repeated')
        files[path] = digest
    return files


def compare(expected, actual, limit=20):
    """Return lines describing every difference between two file maps; empty when they match."""
    problems = []
    for path in sorted(set(expected) | set(actual)):
        if path not in actual:
            problems.append(f'missing from the artifact: {path}')
        elif path not in expected:
            problems.append(f'not in the build record: {path}')
        elif expected[path] != actual[path]:
            problems.append(f'bytes differ from the build record: {path}')
    if len(problems) > limit:
        problems = problems[:limit] + [f'… and {len(problems) - limit} more']
    return problems


def released_editions(index_path):
    """Released editions from _data/research_editions.json; an absent index means none."""
    index_path = Path(index_path)
    if not index_path.exists():
        return []
    index = json.loads(index_path.read_text(encoding='utf-8'))
    if not isinstance(index, dict):
        raise GateError(f'{index_path} must map each study to its edition')
    editions = []
    for study, entry in sorted(index.items()):
        if not isinstance(entry, dict):
            raise GateError(f'{index_path}: entry for {study} is not an object')
        if entry.get('status', 'released') != 'released':
            continue
        editions.append({'study': study, **{key: entry[key] for key in
                                            ('version', 'edition_digest', 'package', 'status') if key in entry}})
    return editions


def editions_document(commit, clock, index_path):
    return {'schema_version': 1, 'site_commit': check_commit(commit), 'built_at': check_clock(clock),
            'editions': released_editions(index_path)}


def write_editions(commit, clock, index_path, out):
    raw = pretty(editions_document(commit, clock, index_path)).encode()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    return sha256(raw)


def build_record(site, commit, attempt, clock, data, out):
    """Write the deploy record for SITE into OUT and return the record."""
    if not str(attempt).isdigit() or int(attempt) < 1:
        raise GateError(f'run attempt {attempt!r} is not a positive integer')
    files = site_files(site)
    editions = files.get('research-editions.json')
    if editions is None:
        raise GateError('the site has no research-editions.json; write it before the record')
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise GateError(f'{out} is not empty')
    out.mkdir(parents=True, exist_ok=True)
    listing = file_list(files)
    (out / FILES).write_text(listing, encoding='utf-8')
    data_files = {}
    for name in DATA_FILES:
        source = Path(data) / name
        if source.is_file():
            shutil.copyfile(source, out / name)
            data_files[name] = sha256(source.read_bytes())
    record = {'schema_version': 1, 'site_commit': check_commit(commit), 'run_attempt': int(attempt),
              'clock': check_clock(clock), 'file_count': len(files), 'files_sha256': sha256(listing.encode()),
              'research_editions_sha256': editions, 'data': data_files}
    (out / RECORD).write_text(pretty(record), encoding='utf-8')
    return record


def read_record(folder):
    folder = Path(folder)
    try:
        record = json.loads((folder / RECORD).read_text(encoding='utf-8'))
        listing = (folder / FILES).read_text(encoding='utf-8')
    except (OSError, ValueError) as error:
        raise GateError(f'cannot read the deploy record in {folder}: {error}') from error
    if record.get('schema_version') != 1:
        raise GateError('deploy record has an unknown schema_version')
    check_commit(record.get('site_commit'))
    check_clock(record.get('clock'))
    if sha256(listing.encode()) != record.get('files_sha256'):
        raise GateError(f'{FILES} does not match files_sha256 in {RECORD}')
    for name, digest in record.get('data', {}).items():
        if name not in DATA_FILES or not (folder / name).is_file() or sha256((folder / name).read_bytes()) != digest:
            raise GateError(f'recorded data file {name} is missing or altered')
    return record, parse_file_list(listing)


def verify_site(site, folder):
    """Check SITE byte for byte against the deploy record in FOLDER; return the record."""
    record, expected = read_record(folder)
    actual = site_files(site)
    problems = compare(expected, actual)
    if problems:
        raise GateError('the artifact is not the tree the build recorded:\n  ' + '\n  '.join(problems))
    served = json.loads((Path(site) / 'research-editions.json').read_text(encoding='utf-8'))
    if served.get('site_commit') != record['site_commit'] or served.get('built_at') != record['clock']:
        raise GateError('research-editions.json names a different commit or clock than the deploy record')
    return record


def unpack(tar_path, out):
    """Extract a Pages artifact tar into an empty OUT, refusing links, devices and paths outside OUT."""
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise GateError(f'{out} is not empty')
    out.mkdir(parents=True, exist_ok=True)
    count = 0
    with tarfile.open(tar_path) as archive:
        for member in archive.getmembers():
            if not (member.isfile() or member.isdir()):
                raise GateError(f'artifact member {member.name!r} is not a regular file or directory')
            parts = PurePosixPath(member.name).parts
            if PurePosixPath(member.name).is_absolute() or '..' in parts:
                raise GateError(f'artifact member {member.name!r} escapes the site directory')
        for member in archive.getmembers():
            archive.extract(member, out, filter='data')
            count += member.isfile()
    return count


def fetch(url, timeout=20):
    request = urllib.request.Request(url, headers={'Cache-Control': 'no-cache', 'User-Agent': 'edition-gate'})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def postverify(url, expected, timeout=300, interval=15, get=fetch, sleep=time.sleep, clock=time.monotonic):
    """Fetch URL until its bytes hash to EXPECTED; raise after TIMEOUT seconds. Return the attempts used."""
    if not DIGEST.fullmatch(expected or ''):
        raise GateError(f'expected digest {expected!r} is not a SHA-256')
    deadline = clock() + timeout
    attempt = 0
    while True:
        attempt += 1
        separator = '&' if '?' in url else '?'
        try:
            actual = sha256(get(f'{url}{separator}postverify={attempt}-{int(time.time())}'))
            note = f'served digest {actual}'
        except (OSError, ValueError) as error:
            actual, note = None, f'fetch failed: {error}'
        print(f'[postverify] attempt {attempt}: {note}; expected {expected}', flush=True)
        if actual == expected:
            return attempt
        if clock() + interval > deadline:
            raise GateError(f'{url} still differs from the deployed artifact after {attempt} attempts')
        sleep(interval)


# --- B10: the edition gate, report mode ---------------------------------------------------------------------

POST_NAME = re.compile(r'(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.(?:md|markdown|html)')
MANIFEST_PATH = re.compile(r'methodology/editions/([a-z0-9]+(?:-[a-z0-9]+)*)/v(\d+\.\d+)/edition\.json')
SIGNER_WORKFLOW = '.github/workflows/research-release.yml'
WALK_SKIPPED = {'.git', '.bundle', '_site', 'vendor', 'node_modules', '.jekyll-cache', '.sass-cache'}
DERIVED_KEPT = {'methodology', 'timestamps', '_drafts', '_posts'}


def release_tools():
    """B8's checks (scripts/edition_release.py), imported only when a released edition needs them."""
    import edition_release
    return edition_release


def studies(root):
    """STUDIES from scripts/run_experiments.py, read without importing it."""
    path = Path(root) / 'scripts/run_experiments.py'
    if not path.is_file():
        return set()
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'STUDIES' for t in node.targets):
            return set(ast.literal_eval(node.value))
    return set()


def posts(root):
    """{slug: post path relative to ROOT} for every post in _posts/."""
    found = {}
    folder = Path(root) / '_posts'
    for path in sorted(folder.iterdir()) if folder.is_dir() else ():
        match = POST_NAME.fullmatch(path.name)
        if match and path.is_file():
            found.setdefault(match.group(2), []).append(f'_posts/{path.name}')
    return found


def is_research(root, slug, registered):
    return slug in registered or (Path(root) / 'methodology' / slug / 'experiment.py').is_file()


def derived_files(root, slug):
    """Committed files an enforcing gate would remove with a withheld post (design point 3)."""
    root = Path(root)
    found = []
    for folder, directories, names in os.walk(root):
        relative = Path(folder).relative_to(root)
        if relative == Path('.'):
            directories[:] = [d for d in directories if d not in WALK_SKIPPED and d not in DERIVED_KEPT]
        else:
            directories[:] = [d for d in directories if d not in WALK_SKIPPED]
        for name in names:
            if name == slug or name.startswith(slug + '.'):
                found.append((relative / name).as_posix())
    audio = root / '_data/audio.yml'
    if audio.is_file() and re.search(rf'^{re.escape(slug)}:', audio.read_text(encoding='utf-8'), re.M):
        found.append(f'_data/audio.yml (entry {slug})')
    return sorted(found)


class WorkTree:
    """The CI workspace, read the way B8's checks read a candidate tree."""

    def __init__(self, root):
        self.path = Path(root)

    def file(self, relative, error=GateError, what='file'):
        path = PurePosixPath(relative)
        if path.is_absolute() or '..' in path.parts:
            raise error(f'unsafe path for {what}: {relative}')
        target = self.path / relative
        if not target.is_file() or target.is_symlink():
            raise error(f'{what} {relative} is absent on main')
        return target.read_bytes()

    def files_under(self, relative):
        folder = self.path / relative
        return sorted(p.relative_to(self.path).as_posix() for p in folder.rglob('*') if p.is_file())


class ReleaseSource:
    """Where the gate looks up releases. `release` returns None when the tag has no release.

    release(tag) -> {'draft': bool, 'immutable': bool, 'assets': {name: sha256 hex or None}}
    attestation(path) -> {'signer_workflow': ..., 'source_ref': ...} when verified, else None
    run(run_id) -> {'run': GET actions/runs/{id}, 'approvals': GET .../approvals} or None
    release_verified(tag) -> bool  (gh release verify)
    """

    def release(self, tag):
        raise NotImplementedError

    def attestation(self, path):
        raise NotImplementedError

    def run(self, run_id):
        raise NotImplementedError

    def release_verified(self, tag):
        raise NotImplementedError


class LocalSource(ReleaseSource):
    """A directory standing in for GitHub, for tests and the unpublished rehearsal.

    Layout: releases/<tag with / as __>.json, attestations.json ({sha256 of the file: identity}), runs/<id>.json.
    """

    def __init__(self, folder):
        self.folder = Path(folder)

    def _json(self, *parts):
        path = self.folder.joinpath(*parts)
        return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else None

    def release(self, tag):
        record = self._json('releases', tag.replace('/', '__') + '.json')
        if record is None:
            return None
        return {'draft': bool(record.get('draft')), 'immutable': bool(record.get('immutable')),
                'assets': dict(record.get('assets', {}))}

    def attestation(self, path):
        return (self._json('attestations.json') or {}).get(sha256(Path(path).read_bytes()))

    def run(self, run_id):
        return self._json('runs', f'{run_id}.json')

    def release_verified(self, tag):
        record = self._json('releases', tag.replace('/', '__') + '.json')
        return bool(record and record.get('verified'))


class GitHubSource(ReleaseSource):
    """GitHub through the gh CLI. One release lookup per edition, three tries with back-off."""

    def __init__(self, repository, root='.', run=None, sleep=time.sleep):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository or ''):
            raise GateError(f'bad repository {repository!r}')
        self.repository, self.root = repository, Path(root)
        self.execute = run or (lambda args: subprocess.run(args, capture_output=True, text=True))
        self.sleep = sleep

    def _api(self, path):
        outcome = self.execute(['gh', 'api', '-X', 'GET', path])
        if outcome.returncode:
            raise GateError(f'gh api {path}: {(outcome.stderr or outcome.stdout).strip()}')
        return json.loads(outcome.stdout)

    def release(self, tag):
        for attempt in range(3):
            if attempt:
                self.sleep(2 ** attempt)
            outcome = self.execute(['gh', 'api', '-X', 'GET', f'repos/{self.repository}/releases/tags/{tag}'])
            if not outcome.returncode:
                data = json.loads(outcome.stdout)
                assets = {}
                for asset in data.get('assets', []):
                    digest = asset.get('digest') or ''
                    assets[asset['name']] = digest[len('sha256:'):] if digest.startswith('sha256:') else None
                return {'draft': bool(data.get('draft')), 'immutable': bool(data.get('immutable')),
                        'assets': assets}
            if 'HTTP 404' in (outcome.stderr or ''):
                return None
            error = (outcome.stderr or outcome.stdout).strip()
        raise GateError(f'release lookup for {tag} failed three times: {error}')

    def attestation(self, path):
        signer = f'{self.repository}/{SIGNER_WORKFLOW}'
        outcome = self.execute(['gh', 'attestation', 'verify', str(path), '--repo', self.repository,
                                '--signer-workflow', signer, '--source-ref', 'refs/heads/main'])
        return None if outcome.returncode else {'signer_workflow': signer, 'source_ref': 'refs/heads/main'}

    def run(self, run_id):
        try:
            return {'run': self._api(f'repos/{self.repository}/actions/runs/{run_id}'),
                    'approvals': self._api(f'repos/{self.repository}/actions/runs/{run_id}/approvals')}
        except (GateError, ValueError):
            saved = self.root / 'provenance/runs' / f'{run_id}.json'  # B15's collector keeps run records
            if not saved.is_file():
                return None
            record = json.loads(saved.read_text(encoding='utf-8'))
            return {'run': record.get('run', {}), 'approvals': record.get('approvals', [])}

    def release_verified(self, tag):
        return not self.execute(['gh', 'release', 'verify', tag, '--repo', self.repository]).returncode


def served_digests(url, get=fetch):
    """edition_digest values the served research-editions.json lists; None when it cannot be read."""
    if not url:
        return None
    try:
        document = json.loads(get(url.rstrip('/') + '/research-editions.json'))
        return {entry.get('edition_digest') for entry in document.get('editions', [])} - {None}
    except (OSError, ValueError, AttributeError):
        return None


def manifests(root):
    found = []
    for path in sorted((Path(root) / 'methodology/editions').glob('*/v*/edition.json')):
        relative = path.relative_to(root).as_posix()
        match = MANIFEST_PATH.fullmatch(relative)
        if match:
            found.append((match.group(1), match.group(2), relative))
    return found


def released(manifest):
    edition = manifest.get('edition') or {}
    return edition.get('rehearsal') is False and manifest.get('release') is not None


def article_slug(source_path):
    """The slug an article path names: _drafts/<slug>.md or _posts/<date>-<slug>.md."""
    name = PurePosixPath(source_path).name
    match = POST_NAME.fullmatch(name)
    return match.group(2) if match else PurePosixPath(name).stem


def check_contents(root, study, version, relative, manifest, tools):
    """Chain link 1. A11b's verify when it is on main; until then B8's checks on the pinned package.

    Returns (problems, notes). Article and claims digests are checked against the package's copies, not main's,
    because main is the working copy (design point 3)."""
    problems, notes = [], []
    tree = WorkTree(root)
    try:
        schema = json.loads(tree.file('methodology/schemas/edition.schema.json'))
        tools.check_manifest(manifest, study, version, relative, schema)
    except (tools.ReleaseError, GateError, ValueError, KeyError) as error:
        return [f'manifest: {error}'], notes
    edition = manifest['edition']
    if (Path(root) / 'scripts/experiment_edition.py').is_file():
        checked = subprocess.run([sys.executable, '-I', 'scripts/experiment_edition.py', 'verify', relative],
                                 cwd=root, capture_output=True, text=True)
        if checked.returncode:
            message = (checked.stderr.strip() or checked.stdout.strip()).splitlines()
            problems.append('experiment_edition.py verify: ' + (message[-1] if message else f'exit {checked.returncode}'))
        notes.append('experiment_edition.py verify ran')
    else:
        notes.append('experiment_edition.py (A11b) is not on main; B8 checks only')
    try:
        tools.check_package(tree, edition)
        tools.check_protocol(tree, edition)
    except (tools.ReleaseError, GateError, ValueError, KeyError, OSError) as error:
        problems.append(f'package: {error}')
        return problems, notes
    article = edition['article']
    package = Path(root) / edition['source']['package']
    receipt = json.loads((package / 'receipt.json').read_text(encoding='utf-8'))
    if article['status'] != 'no_article':
        copy = package / 'inputs' / article['source_path']
        if article['slug'] != study or article_slug(article['source_path']) != study:
            problems.append(f'article {article["source_path"]} (slug {article["slug"]}) is not the article of {study}')
        if not copy.is_file() or sha256(copy.read_bytes()) != article['sha256'] \
                or receipt['inputs'].get(article['source_path']) != article['sha256']:
            problems.append(f'article.sha256 is not the package copy of {article["source_path"]}')
        claims = f'methodology/{study}/claims.json'
        claims_copy = package / 'inputs' / claims
        if not claims_copy.is_file() or sha256(claims_copy.read_bytes()) != article['claims_sha256']:
            problems.append(f'article.claims_sha256 is not the package copy of {claims}')
    return problems, notes


def check_release(root, study, version, manifest, source, allow_mutable, tools):
    """Chain links 2 and 3: the release on GitHub and the committed approval."""
    problems = []
    section, digest = manifest['release'], manifest['edition_digest']
    folder = Path(root) / tools.edition_folder(study, version) / 'release'
    tag = tools.tag_name(study, version)
    if section.get('tag') != tag:
        problems.append(f'release.tag {section.get("tag")} is not {tag}')
    committed = {}
    for name in (tools.SUMS, 'approval.json'):
        path = folder / name
        if path.is_file():
            committed[name] = path.read_bytes()
        else:
            problems.append(f'release/{name} is not committed')
    try:
        found = source.release(tag)
    except GateError as error:
        return problems + [str(error)]
    if found is None:
        problems.append(f'no release for {tag}')
    else:
        if found['draft']:
            problems.append(f'{tag} is a draft')
        if not found['immutable'] and not allow_mutable:
            problems.append(f'{tag} is not immutable')
        asset = section['asset']
        if found['assets'].get(asset['name']) != asset['sha256']:
            problems.append(f'asset {asset["name"]} digest {found["assets"].get(asset["name"])} is not '
                            f'release.asset.sha256')
        for name, raw in committed.items():
            if found['assets'].get(name) != sha256(raw):
                problems.append(f'asset {name} differs from the committed release/{name}')
    if tools.SUMS in committed:
        listed = dict(reversed(line.split('  ', 1)) for line in committed[tools.SUMS].decode().splitlines() if line)
        if listed.get(section['asset']['name']) != section['asset']['sha256']:
            problems.append(f'committed {tools.SUMS} does not list {section["asset"]["name"]} at its digest')
    approval = json.loads(committed['approval.json']) if 'approval.json' in committed else None
    granted = section.get('editorial_approval') or {}
    if granted.get('decision') != 'approve' or granted.get('edition_digest') != digest:
        problems.append('release.editorial_approval does not approve this edition_digest')
    review = section.get('methods_review') or {}
    if review.get('decision') != 'accept' or review.get('edition_digest') != digest:
        problems.append('release.methods_review does not accept this edition_digest')
    if not (section.get('machine_replay') or {}).get('matched'):
        problems.append('release.machine_replay did not match')
    if approval is not None:
        authors = sorted(set((approval.get('authors') or {}).values()))
        if approval.get('edition_digest') != digest:
            problems.append('approval.json cites another edition_digest')
        if tools.SUMS in committed and approval.get('sums_sha256') != sha256(committed[tools.SUMS]):
            problems.append(f'approval.json cites another {tools.SUMS}')
        if approval.get('tag') != tag:
            problems.append(f'approval.json names tag {approval.get("tag")}')
        if (approval.get('approver'), authors) != (granted.get('approver'), sorted(granted.get('authors') or [])):
            problems.append('approval.json and release.editorial_approval disagree on approver or authors')
        if approval.get('approver') in set(authors) | set(granted.get('authors') or []):
            problems.append(f'approver {approval.get("approver")} is an author of the article')
    return problems


def check_new(root, study, version, manifest, source, tools):
    """Checks 5-7, for an edition the served site does not list yet."""
    problems = []
    folder = Path(root) / tools.edition_folder(study, version) / 'release'
    approval_path = folder / 'approval.json'
    if not approval_path.is_file():
        return ['release/approval.json is not committed']
    identity = source.attestation(approval_path)
    if not identity or identity.get('signer_workflow', '').split('/', 2)[-1] != SIGNER_WORKFLOW \
            or identity.get('source_ref') != 'refs/heads/main':
        problems.append(f'approval.json has no attestation from {SIGNER_WORKFLOW} on main')
    approval = json.loads(approval_path.read_text(encoding='utf-8'))
    record = source.run(approval.get('run_id'))
    if not record:
        problems.append(f'run {approval.get("run_id")} named in approval.json cannot be read')
    else:
        run = record.get('run') or {}
        if (run.get('event'), run.get('path', '').split('@')[0], run.get('head_branch')) != \
                ('workflow_dispatch', SIGNER_WORKFLOW, 'main'):
            problems.append(f'run {approval.get("run_id")} is not a workflow_dispatch of {SIGNER_WORKFLOW} on main')
        approvers = {a.get('user', {}).get('login') for a in record.get('approvals') or []
                     if a.get('state') == 'approved' and any(e.get('name') == tools.EDITORIAL_ENVIRONMENT
                                                              for e in a.get('environments', []))}
        if approval.get('approver') not in approvers:
            problems.append(f'run {approval.get("run_id")} has no {tools.EDITORIAL_ENVIRONMENT} approval by '
                            f'{approval.get("approver")}')
    if not source.release_verified(manifest['release'].get('tag', '')):
        problems.append('gh release verify failed')
    return problems


def gate(root, source, served=None, allow_mutable=False):
    """Classify every post and check every released edition. Returns the report; changes nothing."""
    root = Path(root)
    registered = studies(root)
    found_posts = posts(root)
    rows, editions = [], {}
    index_path = root / '_data/research_editions.json'
    index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.is_file() else None
    for study, version, relative in manifests(root):
        try:
            manifest = json.loads((root / relative).read_text(encoding='utf-8'))
        except ValueError as error:
            rows.append({'subject': relative, 'verdict': 'would fail', 'detail': [f'not JSON: {error}']})
            continue
        if not released(manifest):
            continue
        tools = release_tools()
        problems, notes = check_contents(root, study, version, relative, manifest, tools)
        if not problems:
            problems += check_release(root, study, version, manifest, source, allow_mutable, tools)
        new = served is None or manifest.get('edition_digest') not in served
        if not problems and new:
            notes.append('new to the site: checks 5-7 ran')
            problems += check_new(root, study, version, manifest, source, tools)
        if index is not None and (index.get(study) or {}).get('status', 'released') != 'released':
            problems.append('_data/research_editions.json does not give this study status released')
        post = found_posts.get(study, [])
        if len(post) != 1:
            problems.append(f'{len(post)} post files for {study} in _posts/; exactly one is required')
        elif not problems:
            article = manifest['edition']['article']
            if sha256((root / post[0]).read_bytes()) != article['sha256']:
                notes.append(f'main is ahead: {post[0]} differs from the approved bytes (would restore)')
        editions.setdefault(study, []).append(version)
        rows.append({'subject': f'{study} v{version}', 'verdict': 'would fail' if problems else 'pass',
                     'detail': problems + notes, 'edition_digest': manifest.get('edition_digest')})
    for slug, paths in sorted(found_posts.items()):
        if not is_research(root, slug, registered):
            rows.append({'subject': paths[0], 'verdict': 'not a research edition', 'detail': []})
        elif slug not in editions:
            rows.append({'subject': paths[0], 'verdict': 'would withhold',
                         'detail': ['no released edition'] + [f'would remove {p}' for p in
                                                              paths[1:] + derived_files(root, slug)]})
    counts = {verdict: sum(row['verdict'] == verdict for row in rows)
              for verdict in ('pass', 'would fail', 'would withhold', 'not a research edition')}
    return {'posts': sum(len(p) for p in found_posts.values()),
            'editions': counts['pass'] + counts['would fail'], 'counts': counts, 'rows': rows}


def report_markdown(report):
    counts = report['counts']
    lines = ['### Edition gate (report only; changes nothing)', '',
             f"{report['posts']} posts, {report['editions']} released editions: {counts['pass']} pass, "
             f"{counts['would fail']} would fail, {counts['would withhold']} would be withheld.", '',
             '| Subject | Verdict | Detail |', '|---|---|---|']
    for row in report['rows']:
        detail = '<br>'.join(str(item).replace('|', '\\|') for item in row['detail']) or ''
        lines.append(f"| `{row['subject']}` | {row['verdict']} | {detail} |")
    return '\n'.join(lines) + '\n'



def run_gate(arguments, get=fetch):
    """Report mode never fails the deploy: an error in the gate itself is printed as a warning."""
    try:
        if arguments.source == 'github':
            source = GitHubSource(arguments.repository, arguments.root)
        else:
            source = LocalSource(arguments.source)
        url = arguments.served_url
        if url == 'auto':
            try:
                url = source._api(f'repos/{arguments.repository}/pages').get('html_url') \
                    if isinstance(source, GitHubSource) else None
            except (GateError, ValueError):
                url = None
        served = served_digests(None if url in (None, 'none') else url, get)
        report = gate(arguments.root, source, served, arguments.allow_mutable)
    except Exception as error:  # noqa: BLE001 - report mode must not stop a deploy
        print(f'::warning title=Edition gate::the report could not be produced: {type(error).__name__}: {error}')
        return 0
    text = report_markdown(report)
    print(text, end='')
    for row in report['rows']:
        if row['verdict'] in ('would fail', 'would withhold'):
            print(f"::warning title=Edition gate (report only)::{row['subject']} {row['verdict']}")
    if arguments.summary:
        with open(arguments.summary, 'a', encoding='utf-8') as summary:
            summary.write(text)
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    editions = commands.add_parser('editions')
    editions.add_argument('--commit', required=True)
    editions.add_argument('--clock', required=True)
    editions.add_argument('--data', default='_data/research_editions.json')
    editions.add_argument('--out', required=True)
    record = commands.add_parser('build-record')
    record.add_argument('--site', required=True)
    record.add_argument('--commit', required=True)
    record.add_argument('--attempt', required=True)
    record.add_argument('--clock', required=True)
    record.add_argument('--data', default='_data')
    record.add_argument('--out', required=True)
    unpacking = commands.add_parser('unpack')
    unpacking.add_argument('--tar', required=True)
    unpacking.add_argument('--out', required=True)
    digest = commands.add_parser('site-digest')
    digest.add_argument('--site', required=True)
    digest.add_argument('--record')
    post = commands.add_parser('postverify')
    post.add_argument('--url', required=True)
    post.add_argument('--sha256', required=True)
    post.add_argument('--timeout', type=float, default=300)
    post.add_argument('--interval', type=float, default=15)
    checking = commands.add_parser('gate')
    checking.add_argument('--mode', choices=['report'], required=True)
    checking.add_argument('--root', default='.')
    checking.add_argument('--source', default='github', help='github, or a LocalSource directory')
    checking.add_argument('--repository', default=os.environ.get('GITHUB_REPOSITORY', ''))
    checking.add_argument('--served-url', default='auto', help='site URL, auto (from the Pages API) or none')
    checking.add_argument('--allow-mutable', action='store_true')
    checking.add_argument('--summary', help='append the Markdown report here (e.g. $GITHUB_STEP_SUMMARY)')
    arguments = parser.parse_args(argv)
    if arguments.command == 'gate':
        return run_gate(arguments)
    try:
        if arguments.command == 'editions':
            print(write_editions(arguments.commit, arguments.clock, arguments.data, arguments.out))
        elif arguments.command == 'build-record':
            outcome = build_record(arguments.site, arguments.commit, arguments.attempt, arguments.clock,
                                   arguments.data, arguments.out)
            print(f"[deploy-record] {outcome['file_count']} files, list digest {outcome['files_sha256']}")
        elif arguments.command == 'unpack':
            print(f'[unpack] {unpack(arguments.tar, arguments.out)} files')
        elif arguments.command == 'site-digest':
            if arguments.record:
                outcome = verify_site(arguments.site, arguments.record)
                print(f"[site-digest] artifact matches the build record: {outcome['file_count']} files, "
                      f"list digest {outcome['files_sha256']}, commit {outcome['site_commit']}")
            else:
                print(sha256(file_list(site_files(arguments.site)).encode()))
        else:
            attempts = postverify(arguments.url, arguments.sha256, arguments.timeout, arguments.interval)
            print(f'[postverify] served research-editions.json matches the artifact ({attempts} attempts)')
    except GateError as error:
        print(f'::error::{error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
