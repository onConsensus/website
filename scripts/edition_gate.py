#!/usr/bin/env python3
"""Deploy-time checks for the published site (B5, #125). Standard library only.

    edition_gate.py editions --commit SHA --clock TIME [--data FILE] --out SITE/research-editions.json
    edition_gate.py build-record --site SITE --commit SHA --attempt N --clock TIME [--data DIR] --out DIR
    edition_gate.py unpack --tar ARTIFACT.tar --out DIR
    edition_gate.py site-digest --site SITE [--record DIR]
    edition_gate.py postverify --url URL --sha256 HEX [--timeout SECONDS] [--interval SECONDS]
    edition_gate.py postverify-files --url SITE_URL --record DIR [--path PATTERN ...] [--timeout SECONDS]
                                     [--interval SECONDS]
    edition_gate.py gate --mode report|enforce [--root DIR] [--source github|DIR] [--repository OWNER/NAME]
                         [--served-url URL|auto|none] [--allow-mutable] [--summary FILE] [--state FILE]
    edition_gate.py assert-site --site SITE --state FILE
    edition_gate.py check-dispatch [--fixture NAME] [--publish true|false] [--rollback-run-id ID]
    edition_gate.py edition-change --site SITE --url URL
    edition_gate.py rollback-source --run-id ID [--repository OWNER/NAME]
    edition_gate.py rollback-check --site SITE [--root DIR]
    edition_gate.py release-guard --base SHA --head SHA --build-type TYPE

`build` in .github/workflows/deploy.yml writes research-editions.json into the site and a deploy record
beside it: the run's single clock, the commit it built, the run attempt, the embargo and Bitcoin data the
build used, and a sorted SHA-256 list of every file in the site. `verify` unpacks the Pages artifact with
`unpack`, checks it against that list with `site-digest --record`, and runs scripts/assert_embargo.rb on
those bytes with the recorded clock and data. `postverify` fetches the served research-editions.json and
compares it with the bytes the build wrote. That proves the deployment is live, not that every file a reader
receives comes from it, so `postverify-files` (#282) then fetches a fixed set of reader-facing files (SERVED_FILES,
plus the article page of every slug in the recorded embargoes.yml) and compares each with the deploy record.

`gate --mode report` (B10) classifies every post and checks every released research edition, then prints
what an enforcing gate would do; it changes nothing and always exits 0. `gate --mode enforce` (B11) does it
in the CI workspace, never committing: it restores the approved bytes of each current released edition (the
post, the study folder's files held by the package, and the matching archived proof), removes research posts
without a released edition and every file derived from them, writes the gate state for `editions` and
`assert-site`, writes _data/research_edition_appendix.json for the article appendix (B13) from the manifests
it has just verified, and exits 1 without changing anything when a released edition cannot be verified, lacks a
field the appendix prints, or was released more than SLIP_DAYS after the article's date. The rules are design points 3 and 4
of the #125 plan: a research edition is a post whose slug is in STUDIES in scripts/run_experiments.py or
has methodology/<slug>/experiment.py; it is released when methodology/editions/<study>/v<M>.<m>/edition.json
has `rehearsal: false` and a filled `release` section; each released edition must pass the chain.

The file list follows actions/upload-pages-artifact v3: files only, symbolic links followed, and any path
with a `.git` or `.github` component left out, because its tar step excludes those names.
"""
import argparse
import ast
import fnmatch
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
import urllib.parse
import urllib.request

RECORD = 'record.json'
FILES = 'files.sha256'
DATA_FILES = ('embargoes.yml', 'bitcoin.yml')
GATE_STATE = 'edition-gate.json'
RECORDED_FILES = DATA_FILES + (GATE_STATE,)
# Written by `gate --mode enforce` for _includes/methodology-appendix.html (B13): one entry per post that has a
# verified, current released edition. Absent when there are none, so a site without editions builds unchanged.
APPENDIX_DATA = '_data/research_edition_appendix.json'
REPOSITORY = 'onConsensus/website'
# A release published more than this many days after the article's `date:` needs a new minor version with
# the corrected date (#125 plan, owner decision 14; the number of days is the owner's to set).
SLIP_DAYS = 7
SKIPPED_NAMES = {'.git', '.github'}
# The only files the site publishes under a name that starts with a dot (#282). Add a new one here on purpose.
HIDDEN_FILES = ('.well-known/openpgpkey/onconsensus.com/index.html', '.well-known/openpgpkey/onconsensus.com/policy')
SHA = re.compile(r'[0-9a-f]{40}')
DIGEST = re.compile(r'[0-9a-f]{64}')
CLOCK = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z')
# Reader-facing files `postverify-files` compares with the deploy record after publish (#282, C3): patterns over
# the record's paths, matched one path segment at a time. Every pattern must match at least one recorded file,
# so a renamed or missing file fails loudly. Articles are `feed/<slug>.html` (`permalink: /feed/:slug` in
# _config.yml); the article page of each slug in the recorded embargoes.yml is added to these.
SERVED_FILES = ('research-editions.json', 'search.json', 'feed.xml', 'corrections/index.html',
                'corrections/feed.xml', 'lists/*.pdf', 'lists/*.epub', 'print/*.pdf', 'assets/css/main.css')
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')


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


def check_hidden_files(site, expected=HIDDEN_FILES):
    """Refuse a site whose files on hidden paths are not exactly EXPECTED; return them."""
    if not Path(site).is_dir():
        raise GateError(f'no site directory at {site}')
    found = sorted(relative.as_posix() for relative in
                   (path.relative_to(site) for path in Path(site).rglob('*') if not path.is_dir())
                   if any(part.startswith('.') for part in relative.parts))
    problems = [f'{path}: not an allowed hidden path' for path in found if path not in expected]
    problems += [f'{path}: missing' for path in expected if path not in found]
    if problems:
        raise GateError('hidden paths of the site:\n  ' + '\n  '.join(problems))
    return found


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


def gate_editions(state_path):
    """The current editions the enforced gate verified, with `main_ahead` (B11)."""
    state = read_state(state_path)
    return [{key: edition[key] for key in ('study', 'version', 'edition_digest', 'main_ahead')}
            for edition in sorted(state['editions'], key=lambda e: e['study']) if edition['current']]


def editions_document(commit, clock, index_path, state_path=None):
    editions = gate_editions(state_path) if state_path else released_editions(index_path)
    return {'schema_version': 1, 'site_commit': check_commit(commit), 'built_at': check_clock(clock),
            'editions': editions}


def write_editions(commit, clock, index_path, out, state_path=None):
    raw = pretty(editions_document(commit, clock, index_path, state_path)).encode()
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(raw)
    return sha256(raw)


def build_record(site, commit, attempt, clock, data, out, gate_state=None):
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
    if gate_state:
        read_state(gate_state)
        shutil.copyfile(gate_state, out / GATE_STATE)
        data_files[GATE_STATE] = sha256(Path(gate_state).read_bytes())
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
        if name not in RECORDED_FILES or not (folder / name).is_file() or sha256((folder / name).read_bytes()) != digest:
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


def embargo_slugs(folder):
    """The post slugs in FOLDER/embargoes.yml, the top-level keys build_embargoes.rb writes; [] when absent."""
    path = Path(folder) / 'embargoes.yml'
    if not path.is_file():
        return []
    slugs = []
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if not line.strip() or line[0] in ' #' or line.rstrip() in ('---', '--- {}'):
            continue
        key, colon, rest = line.partition(':')
        key = key.strip().strip('\'"')
        if not colon or rest.strip() or not SLUG.fullmatch(key):
            raise GateError(f'embargoes.yml line {number} is not a post slug: {line!r}')
        slugs.append(key)
    return slugs


def path_matches(path, pattern):
    """True when PATH matches PATTERN segment by segment, so `lists/*.pdf` never reaches into a subfolder."""
    parts, wanted = path.split('/'), pattern.split('/')
    return len(parts) == len(wanted) and all(fnmatch.fnmatchcase(part, want) for part, want in zip(parts, wanted))


def served_selection(folder, patterns=None):
    """Map each deploy-record path selected by PATTERNS (default: SERVED_FILES and the recorded embargoed
    articles) to its recorded SHA-256. Refuse an empty selection and any pattern that matches no recorded file."""
    record, files = read_record(folder)
    if patterns is None:
        slugs = embargo_slugs(folder) if 'embargoes.yml' in record.get('data', {}) else []
        patterns = list(SERVED_FILES) + [f'feed/{slug}.html' for slug in slugs]
    if not patterns:
        raise GateError('no served files were selected for checking')
    selected, unmatched = {}, []
    for pattern in patterns:
        hits = [path for path in files if path_matches(path, pattern)]
        if not hits:
            unmatched.append(pattern)
        selected.update((path, files[path]) for path in hits)
    if unmatched:
        raise GateError('the deploy record has no file matching: ' + ', '.join(unmatched))
    return dict(sorted(selected.items()))


def postverify_files(url, expected, timeout=300, interval=15, get=None, sleep=time.sleep, clock=time.monotonic):
    """Fetch each path of EXPECTED ({path: SHA-256}) under the site URL until it hashes to its recorded digest;
    a path that matches is not fetched again. Raise after TIMEOUT seconds naming every path that still differs.
    Return the rounds used."""
    get = get or fetch
    if not expected:
        raise GateError('no served files were selected for checking')
    base = url.rstrip('/') + '/'
    pending, notes = dict(expected), {}
    deadline = clock() + timeout
    attempt = 0
    while True:
        attempt += 1
        stamp = f'{attempt}-{int(time.time())}'
        for path, digest in list(pending.items()):
            try:
                actual = sha256(get(f"{base}{urllib.parse.quote(path)}?postverify={stamp}"))
                notes[path] = f'served digest {actual}, recorded {digest}'
            except (OSError, ValueError) as error:
                actual, notes[path] = None, f'fetch failed: {error}'
            if actual == digest:
                del pending[path]
        waiting = ', '.join(sorted(pending)[:5]) + (' …' if len(pending) > 5 else '')
        print(f'[postverify-files] round {attempt}: {len(expected) - len(pending)} of {len(expected)} served files '
              f'match the deploy record' + (f'; still differing: {waiting}' if pending else ''), flush=True)
        if not pending:
            return attempt
        if clock() + interval > deadline:
            raise GateError(f'{len(pending)} of {len(expected)} served files still differ from the deployed artifact '
                            f'after {attempt} rounds:\n  ' +
                            '\n  '.join(f'{path}: {notes[path]}' for path in sorted(pending)))
        sleep(interval)


# --- B10: the edition gate, report mode ---------------------------------------------------------------------

POST_NAME = re.compile(r'(\d{4}-\d{2}-\d{2})-([a-z0-9]+(?:-[a-z0-9]+)*)\.(?:md|markdown|html)')
MANIFEST_PATH = re.compile(r'methodology/editions/([a-z0-9]+(?:-[a-z0-9]+)*)/v(\d+\.\d+)/edition\.json')
SIGNER_WORKFLOW = '.github/workflows/research-release.yml'
WALK_SKIPPED = {'.git', '.bundle', '_site', 'vendor', 'node_modules', '.jekyll-cache', '.sass-cache'}
# Top-level folders derived_files() does not enter: the post and its sources.
DERIVED_KEPT = {'methodology', 'timestamps', '_drafts', '_posts'}


# The gate's own test fixtures. Jekyll does not serve this folder (an underscore folder inside the ordinary folder
# tests/), and its files are named like a study's slug, so a withheld post must not remove them. Only this exact
# path is skipped: an underscore folder inside a collection (say _papers/sub/_x/) is served, so no general rule is.
FIXTURE_ROOTS = {'tests/_research_editions'}
# Folders the enforcing gate reads from or writes to. A symlink anywhere in them, or at the folder itself, makes
# enforce fail closed before any file changes (scan_symlinks): restore, withhold, the audio entry, the proof copy
# and the appendix write must only ever touch the repository's own files. When a post is withheld, the whole tree
# but WALK_SKIPPED is scanned too (walked_symlinks), since its derived files can sit anywhere. That scan is wider
# than derived_files()' walk: it also enters the top-level DERIVED_KEPT folders and FIXTURE_ROOTS.
GATE_FOLDERS = ('_posts', '_data', 'timestamps', 'methodology', 'images')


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
            directories[:] = [d for d in directories if d not in WALK_SKIPPED
                              and (relative / d).as_posix() not in FIXTURE_ROOTS]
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
    if review.get('decision') not in tools.ACCEPTED or review.get('edition_digest') != digest:
        problems.append('release.methods_review does not accept this edition_digest')
    if review.get('decision') == 'accept_with_limits' and not review.get('limits'):
        problems.append('release.methods_review accepts with limits but states none')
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
        basis = (approval.get('independent', True), approval.get('disclosure'))
        if basis != (granted.get('independent', True), granted.get('disclosure')):
            problems.append('approval.json and release.editorial_approval disagree on whether the approval is '
                            'independent')
        roster = roster_at_release(root, folder.parent / 'edition.json', tools.PEOPLE)
        # The owner exception (#127) holds only while people.json names the owner and no second editor, judged
        # as people.json stood when the release was recorded, so naming a second editor later voids nothing.
        everyone = set(authors) | set(granted.get('authors') or [])
        problems += tools.approval_problems(approval.get('approver'), everyone,
                                            *basis, owner=roster.get('owner') or '',
                                            second_editors=roster.get('second_editors') or [])
        # The same exception for the methods reviewer (owner decision on #127).
        problems += tools.approval_problems(review.get('reviewer'), everyone, review.get('independent', True),
                                            review.get('disclosure'), owner=roster.get('owner') or '',
                                            second_editors=roster.get('second_editors') or [],
                                            role='reviewer', expected=tools.REVIEW_DISCLOSURE)
    return problems


def roster_at_release(root, manifest_path, people):
    """people.json as it stood at the first commit whose copy of manifest_path has a release section; the working
    tree's copy when there is no such history (a shallow or non-git checkout). The same point in time as
    experiment_edition.py rule 9."""
    root = Path(root)

    def git(*args):
        found = subprocess.run(['git', *args], cwd=root, capture_output=True, text=True)
        return found.stdout if found.returncode == 0 else None

    relative = Path(manifest_path).relative_to(root).as_posix()
    for commit in (git('log', '--reverse', '--format=%H', '--', relative) or '').split():
        try:
            recorded = json.loads(git('show', f'{commit}:{relative}') or 'null')
        except ValueError:
            continue
        if isinstance(recorded, dict) and recorded.get('release') is not None:
            text = git('show', f'{commit}:{people}')
            return json.loads(text) if text else {}
    path = root / people
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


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
        problems += appendix_problems(manifest)
        post = found_posts.get(study, [])
        current = (manifest.get('release') or {}).get('superseded_by') is None
        if len(post) != 1:
            problems.append(f'{len(post)} post files for {study} in _posts/; exactly one is required')
        elif current and not problems:
            problems += slip_problems(root, post[0], manifest)
        if len(post) == 1 and not problems:
            article = manifest['edition']['article']
            if sha256((root / post[0]).read_bytes()) != article['sha256']:
                notes.append(f'main is ahead: {post[0]} differs from the approved bytes (would restore)')
        editions.setdefault(study, []).append(version)
        edition = manifest.get('edition') or {}
        rows.append({'subject': f'{study} v{version}', 'verdict': 'would fail' if problems else 'pass',
                     'detail': problems + notes, 'edition_digest': manifest.get('edition_digest'),
                     'study': study, 'version': version, 'manifest': relative,
                     'post': post[0] if len(post) == 1 else None,
                     'current': current,
                     'result_sha256': ((edition.get('analysis') or {}).get('result') or {}).get('sha256')})
    for study in sorted(editions):
        current = [row for row in rows if row.get('study') == study and row.get('current')]
        if len(current) != 1:
            for row in rows:
                if row.get('study') == study:
                    row['verdict'] = 'would fail'
                    row['detail'].append(f'{len(current)} current (not superseded) released editions of {study}; '
                                         'exactly one is required')
    for slug, paths in sorted(found_posts.items()):
        if not is_research(root, slug, registered):
            rows.append({'subject': paths[0], 'verdict': 'not a research edition', 'detail': []})
        elif slug not in editions:
            removed = [*paths[1:], *(f'{p}.ots' for p in paths if (root / f'{p}.ots').is_file()),
                       *derived_files(root, slug)]
            rows.append({'subject': paths[0], 'verdict': 'would withhold', 'slug': slug, 'posts': paths,
                         'detail': ['no released edition'] + [f'would remove {p}' for p in removed]})
    counts = {verdict: sum(row['verdict'] == verdict for row in rows)
              for verdict in ('pass', 'would fail', 'would withhold', 'not a research edition')}
    return {'posts': sum(len(p) for p in found_posts.values()),
            'editions': counts['pass'] + counts['would fail'], 'counts': counts, 'rows': rows}


def report_markdown(report, mode='report'):
    counts = report['counts']
    title = 'report only; changes nothing' if mode == 'report' else 'enforced'
    lines = [f'### Edition gate ({title})', '',
             f"{report['posts']} posts, {report['editions']} released editions: {counts['pass']} pass, "
             f"{counts['would fail']} would fail, {counts['would withhold']} would be withheld.", '',
             '| Subject | Verdict | Detail |', '|---|---|---|']
    for row in report['rows']:
        detail = '<br>'.join(str(item).replace('|', '\\|') for item in row['detail']) or ''
        lines.append(f"| `{row['subject']}` | {row['verdict']} | {detail} |")
    return '\n'.join(lines) + '\n'



def refuse_symlinks(root, relative, action='write through'):
    """Fail closed if RELATIVE, or any folder on the way to it, is a symlink: the gate writes and removes only the
    repository's own files (restore, withhold, the audio entry, the appendix), never through a link. restore() also
    calls it, with ACTION 'read through', on the proof it copies from timestamps/history/."""
    current = Path(root)
    for part in PurePosixPath(relative).parts:
        current = current / part
        if current.is_symlink():
            raise GateError(f'{relative}: refusing to {action} the symlink {current.relative_to(root)}')


def scan_symlinks(root, folders=GATE_FOLDERS):
    """Every symlink at or under FOLDERS (relative paths, sorted). os.walk does not follow links, so a linked
    folder is reported and not entered."""
    root = Path(root)
    found = []
    for name in folders:
        top = root / name
        if top.is_symlink():
            found.append(name)
            continue
        for folder, directories, files in os.walk(top) if top.is_dir() else ():
            for entry in [*directories, *files]:
                path = Path(folder) / entry
                if path.is_symlink():
                    found.append(path.relative_to(root).as_posix())
    return sorted(found)


def check_figure_paths(root, row):
    """Raise GateError unless every pinned figure of ROW's edition is a normalised path under images/experiments/."""
    edition = json.loads((Path(root) / row['manifest']).read_text(encoding='utf-8'))['edition']
    for figure in edition.get('figures') or []:
        path = figure.get('path')
        if path and (not path.startswith('images/experiments/') or '\0' in path
                     or '..' in PurePosixPath(path).parts or PurePosixPath(path).as_posix() != path):
            raise GateError(f'figure {figure.get("name")!r}: asset {path} is not a normalised path under '
                            'images/experiments/')


def walked_symlinks(root):
    """Every symlink in the tree but WALK_SKIPPED: a superset of derived_files()' walk, which also skips the top-level
    DERIVED_KEPT folders (_drafts, _posts, methodology, timestamps) and FIXTURE_ROOTS (tests/_research_editions). A
    linked folder there would hide a withheld post's derived files from the walk; a linked file would be removed
    through. Relative paths, sorted."""
    root = Path(root)
    found = []
    for folder, directories, names in os.walk(root):
        relative = Path(folder).relative_to(root)
        directories[:] = [d for d in directories if d not in WALK_SKIPPED]
        for entry in [*directories, *names]:
            if (Path(folder) / entry).is_symlink():
                found.append((relative / entry).as_posix())
    return sorted(found)


def restore(root, row, tools, log=print):
    """Overwrite main's working copy with the approved bytes of one passing edition. Returns main_ahead."""
    root = Path(root)
    manifest = json.loads((root / row['manifest']).read_text(encoding='utf-8'))
    edition = manifest['edition']
    package = root / edition['source']['package'] / 'inputs'
    study = row['study']
    restored = []
    article = edition['article']
    if article['status'] != 'no_article':
        approved = (package / article['source_path']).read_bytes()
        post = root / row['post']
        refuse_symlinks(root, row['post'])
        refuse_symlinks(root, f"{row['post']}.ots")  # copyfile below would follow a link at the proof's name
        if post.read_bytes() != approved:
            post.write_bytes(approved)
            restored.append(row['post'])
            history = sorted((root / 'timestamps/history' / study).glob(f"{article['sha256']}*.ots"),
                             key=lambda path: (path.stem != article['sha256'], path.name))
            proof = Path(f'{post}.ots')
            if history:
                refuse_symlinks(root, history[0].relative_to(root).as_posix(), 'read through')
                shutil.copyfile(history[0], proof)
                restored.append(f"{row['post']}.ots (from {history[0].relative_to(root).as_posix()})")
            elif proof.exists():
                proof.unlink()
                log(f'::warning title=Edition gate::no archived proof for the approved bytes of {study}; '
                    f'removed the proof of the newer text so the build does not present it')
    study_inputs = package / 'methodology' / study
    for source in sorted(study_inputs.rglob('*')) if study_inputs.is_dir() else ():
        if not source.is_file():
            continue
        relative = source.relative_to(package)
        target = root / relative
        refuse_symlinks(root, relative.as_posix())
        if not target.is_file() or target.read_bytes() != source.read_bytes():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            restored.append(relative.as_posix())
    # Pinned figure assets live outside methodology/<study>/ (under images/experiments/), so restore each one the
    # edition records; a redrawn figure is not served beside the approved article.
    for figure in edition.get('figures') or []:
        path = figure.get('path')
        if not path:
            continue
        if (not path.startswith('images/experiments/') or '\0' in path or '..' in PurePosixPath(path).parts
                or PurePosixPath(path).as_posix() != path):
            raise GateError(f'figure {figure.get("name")!r}: asset {path} is not a normalised path under '
                            'images/experiments/')
        refuse_symlinks(root, path)
        source, target = package / path, root / path
        if not target.is_file() or target.read_bytes() != source.read_bytes():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            restored.append(path)
    if restored:
        log(f"::warning title=Edition gate::main is ahead of approved {study} v{row['version']}; served the "
            f"approved bytes of: {', '.join(restored)}")
    return bool(restored)


def remove_audio_entry(root, slug):
    path = Path(root) / '_data/audio.yml'
    refuse_symlinks(root, '_data/audio.yml')
    if not path.is_file():
        return False
    lines = path.read_text(encoding='utf-8').splitlines(keepends=True)
    kept, skipping, removed = [], False, False
    for line in lines:
        if re.match(rf'{re.escape(slug)}:\s*$', line):
            skipping = removed = True
            continue
        if skipping and (line.startswith((' ', '\t')) or not line.strip()):
            continue
        skipping = False
        kept.append(line)
    if removed:
        path.write_text(''.join(kept), encoding='utf-8')
    return removed


def withhold(root, row, log=print):
    """Remove a research-edition post without a released edition, and every file derived from it."""
    root = Path(root)
    slug = row['slug']
    removed = []
    for relative in [*row['posts'], *(f'{p}.ots' for p in row['posts'])]:
        refuse_symlinks(root, relative)
        if (root / relative).is_file():
            (root / relative).unlink()
            removed.append(relative)
    for relative in derived_files(root, slug):
        if relative.startswith('_data/audio.yml'):
            if remove_audio_entry(root, slug):
                removed.append(relative)
        else:
            refuse_symlinks(root, relative)
            if (root / relative).is_file():
                (root / relative).unlink()
                removed.append(relative)
    log(f"::notice title=Edition gate::withheld {slug} (no released edition): removed {', '.join(removed)}")
    return removed


def enforce(root, report, log=print):
    """Apply the report: restore approved bytes and withhold unreleased research posts. Returns the gate state.

    Changes nothing, and raises, when any released edition would fail: the previous site keeps serving."""
    failing = [row['subject'] for row in report['rows'] if row['verdict'] == 'would fail']
    if failing:
        raise GateError(f"released edition(s) cannot be verified: {', '.join(failing)}")
    # Every refusal the writes below can raise is checked here first, so a refusal changes no file.
    linked = scan_symlinks(root)
    if linked:
        raise GateError(f"symlinks under the gate's folders ({', '.join(GATE_FOLDERS)}): {', '.join(linked)}")
    if any(row['verdict'] == 'would withhold' for row in report['rows']):
        # withhold() removes derived files from the whole walked tree (audio/, feed/, signatures/, the root).
        linked = walked_symlinks(root)
        if linked:
            raise GateError(f"symlinks in the repository tree (all but {', '.join(sorted(WALK_SKIPPED))}); a "
                            f"withheld post's derived files are removed from part of it: {', '.join(linked)}")
    for row in report['rows']:
        if row['verdict'] == 'pass' and row['current']:
            check_figure_paths(root, row)
    tools = None
    editions, withheld = [], []
    for row in report['rows']:
        if row['verdict'] == 'pass':
            tools = tools or release_tools()
            main_ahead = restore(root, row, tools, log) if row['current'] else False
            editions.append({'study': row['study'], 'version': row['version'], 'current': row['current'],
                             'edition_digest': row['edition_digest'], 'result_sha256': row['result_sha256'],
                             'main_ahead': main_ahead})
        elif row['verdict'] == 'would withhold':
            withhold(root, row, log)
            withheld.append(row['slug'])
    state = {'schema_version': 1, 'mode': 'enforce', 'editions': editions, 'withheld': sorted(withheld)}
    write_appendix(root, report, state, log)
    return state


def appendix_problems(manifest):
    """Fields the appendix prints. A released edition missing one fails here, before Jekyll can render a blank."""
    release = manifest.get('release') or {}
    edition = manifest.get('edition') or {}
    needed = {
        'release.tag': release.get('tag'),
        'release.published_at': release.get('published_at'),
        'release.asset.sha256': (release.get('asset') or {}).get('sha256'),
        'release.machine_replay.run_id': (release.get('machine_replay') or {}).get('run_id'),
        'release.machine_replay.at': (release.get('machine_replay') or {}).get('at'),
        'release.methods_review.reviewer': (release.get('methods_review') or {}).get('reviewer'),
        'release.methods_review.decision': (release.get('methods_review') or {}).get('decision'),
        'release.methods_review.at': (release.get('methods_review') or {}).get('at'),
        'release.editorial_approval.approver': (release.get('editorial_approval') or {}).get('approver'),
        'release.editorial_approval.at': (release.get('editorial_approval') or {}).get('at'),
        'edition.article.sha256': (edition.get('article') or {}).get('sha256'),
        'edition.analysis.result.sha256': ((edition.get('analysis') or {}).get('result') or {}).get('sha256'),
        'edition.source.archive_commit': (edition.get('source') or {}).get('archive_commit'),
        'edition.source.package': (edition.get('source') or {}).get('package'),
        'edition.source.package_manifest_sha256': (edition.get('source') or {}).get('package_manifest_sha256'),
    }
    problems = [f'{name} is missing; the appendix would print it blank' for name, value in needed.items()
                if value in (None, '')]
    published = release.get('published_at')
    if published and not CLOCK.fullmatch(str(published)):
        problems.append(f'release.published_at {published} is not a UTC time like 2026-12-01T03:05:00Z')
    return problems


def article_date(path):
    """The date (YYYY-MM-DD) in a post's front matter, else in its file name."""
    text = Path(path).read_text(encoding='utf-8')
    if text.startswith('---'):
        for line in text.split('\n')[1:]:
            if line.strip() == '---':
                break
            match = re.match(r"date:\s*['\"]?(\d{4}-\d{2}-\d{2})", line)
            if match:
                return match.group(1)
    match = re.match(r'(\d{4}-\d{2}-\d{2})-', Path(path).name)
    return match.group(1) if match else None


def slip_problems(root, post, manifest):
    """A release published more than SLIP_DAYS after the article's date needs a new minor version."""
    import datetime
    dated = article_date(Path(root) / post)
    published = (manifest.get('release') or {}).get('published_at')
    if not dated or not published or not CLOCK.fullmatch(str(published)):
        return []
    days = (datetime.date.fromisoformat(published[:10]) - datetime.date.fromisoformat(dated)).days
    if days > SLIP_DAYS:
        return [f'released {published}, {days} days after the article date {dated}; more than {SLIP_DAYS} days '
                'needs a new minor version with the corrected date']
    return []


def appendix_entries(root, report, state):
    """What _includes/methodology-appendix.html prints for each post with a current released edition (B13).

    Built only from manifests the gate has just verified, so the page cannot show facts the chain did not check."""
    root = Path(root)
    passed = [row for row in report['rows'] if row['verdict'] == 'pass']
    ahead = {edition['study']: edition['main_ahead'] for edition in state['editions'] if edition['current']}
    entries = {}
    for study in sorted({row['study'] for row in passed}):
        rows = sorted((row for row in passed if row['study'] == study),
                      key=lambda row: tuple(int(part) for part in row['version'].split('.')))
        manifests_by_version = {row['version']: json.loads((root / row['manifest']).read_text(encoding='utf-8'))
                                for row in rows}
        current = next(row for row in rows if row['current'])
        manifest = manifests_by_version[current['version']]
        release, edition = manifest['release'], manifest['edition']
        approval_path = root / PurePosixPath(current['manifest']).parent / 'release' / 'approval.json'
        approval = json.loads(approval_path.read_text(encoding='utf-8')) if approval_path.is_file() else {}
        review = release['methods_review']
        replay = release['machine_replay']
        granted = release['editorial_approval']
        versions = []
        for position, row in enumerate(rows):
            versions.append({
                'version': row['version'], 'current': row['current'],
                'manifest_url': manifest_url(study, row['version']),
                'tag': manifests_by_version[row['version']]['release']['tag'],
                'supersedes': rows[position - 1]['version'] if position else None,
                'superseded_by': rows[position + 1]['version'] if position + 1 < len(rows) else None})
        entries[current['post'] and article_slug(current['post']) or study] = {
            'study': study, 'version': current['version'], 'edition_digest': manifest['edition_digest'],
            'tag': release['tag'], 'published_at': release['published_at'],
            'manifest_url': manifest_url(study, current['version']),
            'release_url': f'https://github.com/{REPOSITORY}/releases/tag/{release["tag"]}',
            'package_url': f'https://github.com/{REPOSITORY}/tree/{edition["source"]["archive_commit"]}/'
                           f'{edition["source"]["package"]}',
            'archive_commit': edition['source']['archive_commit'],
            'package': edition['source']['package'],
            'digests': {'article': edition['article']['sha256'],
                        'result': edition['analysis']['result']['sha256'],
                        'package_manifest': edition['source']['package_manifest_sha256'],
                        'release_asset': release['asset']['sha256'],
                        'edition': manifest['edition_digest']},
            'machine_replay': {'run_id': str(replay['run_id']), 'matched': bool(replay.get('matched')),
                               'at': replay['at'],
                               'run_url': f'https://github.com/{REPOSITORY}/actions/runs/{replay["run_id"]}'},
            # The reviewer is named only with their consent (#125 plan, K4c and G8).
            'methods_review': {'reviewer': review['reviewer'] if review.get('consent_to_credit') else None,
                               'decision': review['decision'], 'at': review['at'],
                               'limits': review.get('limits') or [],
                               'disclosure': None if review.get('independent', True) else review.get('disclosure')},
            'editorial_approval': {'approver': granted['approver'], 'at': granted['at'],
                                   'disclosure': None if granted.get('independent', True) else granted.get('disclosure'),
                                   'run_url': f'https://github.com/{REPOSITORY}/actions/runs/{approval["run_id"]}'
                                   if approval.get('run_id') else None},
            'main_ahead': bool(ahead.get(study)),
            'versions': versions}
    return entries


def manifest_url(study, version):
    return f'/methodology/editions/{study}/v{version}/edition.json'


def write_appendix(root, report, state, log=print):
    """Write APPENDIX_DATA for Jekyll, or remove a stale copy when no edition is current."""
    path = Path(root) / APPENDIX_DATA
    refuse_symlinks(root, APPENDIX_DATA)
    entries = appendix_entries(root, report, state)
    if entries:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(pretty(entries), encoding="utf-8")
        log(f'[edition-gate] appendix data for {len(entries)} edition(s) in {APPENDIX_DATA}')
    elif path.exists():
        path.unlink()
    return entries


def read_state(path):
    state = json.loads(Path(path).read_text(encoding='utf-8'))
    if state.get('schema_version') != 1 or state.get('mode') != 'enforce':
        raise GateError(f'{path} is not an enforced gate state')
    return state


SLUG_BOUNDARY = r'(?<![a-z0-9-]){}(?![a-z0-9-])'


def assert_site(site, state):
    """The artifact assertions of `verify` (B11): withheld slugs are absent, approved editions are present."""
    site = Path(site)
    problems = []
    files = site_files(site)
    withheld = state['withheld']
    for slug in withheld:
        name = re.compile(SLUG_BOUNDARY.format(re.escape(slug)))
        reference = re.compile(r'feed/' + re.escape(slug) + r'(?![a-z0-9-])')
        for path in files:
            if not path.startswith(('methodology/', 'timestamps/')) and name.search(path):
                problems.append(f'withheld {slug}: {path} is in the artifact')
            if path.endswith(('.html', '.xml', '.json')) and reference.search(
                    (site / path).read_text(encoding='utf-8', errors='replace')):
                problems.append(f'withheld {slug}: {path} refers to feed/{slug}')
    listed = set()
    if 'research-editions.json' in files:
        document = json.loads((site / 'research-editions.json').read_text(encoding='utf-8'))
        listed = {(entry.get('study'), entry.get('edition_digest')) for entry in document.get('editions', [])}
    for edition in state['editions']:
        if not edition['current']:
            continue
        study = edition['study']
        if not ({f'feed/{study}.html', f'feed/{study}/index.html'} & set(files)):
            problems.append(f'{study}: the edition page feed/{study}.html is missing')
        result = files.get(f'methodology/{study}/result.json')
        if result != edition['result_sha256']:
            problems.append(f'{study}: methodology/{study}/result.json does not hash to analysis.result.sha256')
        if (study, edition['edition_digest']) not in listed:
            problems.append(f'{study}: research-editions.json does not list edition {edition["edition_digest"]}')
    if problems:
        raise GateError('the site does not match the gate:\n  ' + '\n  '.join(problems[:40]))
    return len(withheld), len(state['editions'])


FIXTURE = re.compile(r'[a-z0-9-]+')


def check_dispatch(fixture, publish, root='.', rollback_run_id=''):
    """deploy.yml dispatch inputs: a fixture build never publishes, and names only a folder of fixtures.

    A rollback (B14) names one earlier run by its numeric ID and cannot be combined with a fixture."""
    publish = str(publish).strip().lower() not in ('false', '0', 'no')
    if rollback_run_id:
        if fixture:
            raise GateError('a rollback cannot use a fixture')
        if not RUN_ID.fullmatch(str(rollback_run_id)):
            raise GateError(f'rollback_run_id {rollback_run_id!r} must be a run ID (digits only)')
    if not fixture:
        return None
    if publish:
        raise GateError('a fixture build must run with publish: false; it is never deployed')
    if not FIXTURE.fullmatch(fixture):
        raise GateError(f'fixture {fixture!r} must match ^[a-z0-9-]+$')
    apply = Path(root) / 'tests/_research_editions' / fixture / 'apply.py'
    if not apply.is_file():
        raise GateError(f'tests/_research_editions/{fixture}/apply.py does not exist')
    return apply


# B14: exact-artifact rollback. `verify` keeps the reviewed Pages tarball of every deploy that changes the edition
# set as `reviewed-site-<site_commit>` for 90 days; a dispatch with `rollback_run_id` re-checks one and publishes it.
RUN_ID = re.compile(r'[1-9][0-9]{0,19}')
REVIEWED_SITE = re.compile(r'reviewed-site-([0-9a-f]{40})')
DEPLOY_WORKFLOW = '.github/workflows/deploy.yml'


def edition_key(document):
    return sorted((e.get('study'), e.get('version'), e.get('edition_digest')) for e in document.get('editions') or [])


def edition_list_changed(site, url, get=None):
    """True when the site's edition list differs from the served one, or the served one cannot be read."""
    get = get or fetch
    built = json.loads((Path(site) / 'research-editions.json').read_text(encoding='utf-8'))
    try:
        served = json.loads(get(url.rstrip('/') + '/research-editions.json?keep=' + str(built.get('site_commit'))))
    except Exception:  # noqa: BLE001 - an unreadable served list keeps the artifact, which is the safe side
        return True
    return edition_key(built) != edition_key(served)


def rollback_source(source, run_id):
    """Check that RUN_ID is a deploy.yml run on main in this repository and name its reviewed-site artifact."""
    if not RUN_ID.fullmatch(str(run_id)):
        raise GateError(f'rollback_run_id {run_id!r} must be a run ID (digits only)')
    repository = source.repository
    run = source._api(f'repos/{repository}/actions/runs/{run_id}')
    problems = []
    if run.get('path', '').split('@')[0] != DEPLOY_WORKFLOW:
        problems.append(f'run {run_id} is not a run of {DEPLOY_WORKFLOW}')
    if run.get('head_branch') != 'main' or run.get('event') in ('pull_request', 'pull_request_target'):
        problems.append(f'run {run_id} did not run on main')
    for key in ('repository', 'head_repository'):
        if (run.get(key) or {}).get('full_name') != repository:
            problems.append(f'run {run_id} {key} is not {repository}')
    if problems:
        raise GateError('; '.join(problems))
    listing = source._api(f'repos/{repository}/actions/runs/{run_id}/artifacts?per_page=100')
    reviewed = [a for a in listing.get('artifacts') or [] if REVIEWED_SITE.fullmatch(a.get('name', ''))]
    if not reviewed:
        raise GateError(f'run {run_id} kept no reviewed-site artifact; only deploys that changed the edition set '
                        'keep one')
    if len(reviewed) != 1:
        raise GateError(f'run {run_id} has {len(reviewed)} reviewed-site artifacts; expected one')
    if reviewed[0].get('expired'):
        raise GateError(f'{reviewed[0]["name"]} from run {run_id} has expired')
    return reviewed[0]['name']


def superseding_version(value):
    if isinstance(value, dict):
        value = value.get('version')
    return str(value).lstrip('v') if value else None


def rollback_problems(site, root):
    """Editions the artifact shows that main no longer releases, has withdrawn, or replaced with a withdrawal."""
    site, root = Path(site), Path(root)
    document = json.loads((site / 'research-editions.json').read_text(encoding='utf-8'))
    problems = []
    for edition in document.get('editions') or []:
        study, version, digest = edition.get('study'), edition.get('version'), edition.get('edition_digest')
        label = f'{study} v{version}'
        path = root / f'methodology/editions/{study}/v{version}/edition.json'
        if not path.is_file():
            problems.append(f'{label}: main has no manifest {path.relative_to(root)}')
            continue
        manifest = json.loads(path.read_text(encoding='utf-8'))
        release = manifest.get('release') or {}
        if manifest.get('edition_digest') != digest:
            problems.append(f'{label}: main\'s manifest has another edition_digest')
        if not released(manifest):
            problems.append(f'{label}: no longer released on main')
        if release.get('withdrawn'):
            problems.append(f'{label}: withdrawn on main')
        seen = {version}
        later = superseding_version(release.get('superseded_by'))
        while later and later not in seen:
            seen.add(later)
            successor = root / f'methodology/editions/{study}/v{later}/edition.json'
            if not successor.is_file():
                problems.append(f'{label}: superseded by v{later}, which main does not have')
                break
            following = json.loads(successor.read_text(encoding='utf-8')).get('release') or {}
            if following.get('withdrawn'):
                problems.append(f'{label}: superseded by v{later}, which is a withdrawal')
                break
            later = superseding_version(following.get('superseded_by'))
    return problems


def release_guard(root, base, head, build_type):
    """Refuse a pull request that adds a filled release section while Pages is not published by deploy.yml."""
    changed = subprocess.run(['git', 'diff', '--name-only', f'{base}...{head}', '--', 'methodology/editions'],
                             cwd=root, capture_output=True, text=True, check=True).stdout.split()
    added = []
    for relative in changed:
        if not MANIFEST_PATH.fullmatch(relative):
            continue
        def section(ref):
            shown = subprocess.run(['git', 'show', f'{ref}:{relative}'], cwd=root, capture_output=True, text=True)
            return json.loads(shown.stdout).get('release') if not shown.returncode else None
        if section(head) is not None and section(base) is None:
            added.append(relative)
    if added and build_type != 'workflow':
        raise GateError(f"{', '.join(added)} add a release section while the Pages build_type is "
                        f"{build_type!r}; an administrator must first set the Pages source to GitHub Actions")
    return added


def run_gate(arguments, get=fetch):
    """Report mode never fails the deploy: an error in the gate itself is printed as a warning.

    Enforce mode fails closed: an unverifiable released edition, a symlink under the gate's folders, a symlink
    anywhere in the walked tree when a post is withheld, or a malformed figure path exits 1 before any file
    changes. Any other error in the gate exits 1, possibly after some approved bytes were restored. Either way the
    deploy stops and the previous deployment keeps serving."""
    if arguments.mode == 'enforce':
        return run_enforce(arguments, get)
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

def run_enforce(arguments, get=fetch):
    try:
        source = GitHubSource(arguments.repository, arguments.root) if arguments.source == 'github' \
            else LocalSource(arguments.source)
        url = arguments.served_url
        if url == 'auto':
            try:
                url = source._api(f'repos/{arguments.repository}/pages').get('html_url') \
                    if isinstance(source, GitHubSource) else None
            except (GateError, ValueError):
                url = None
        served = served_digests(None if url in (None, 'none') else url, get)
        report = gate(arguments.root, source, served, arguments.allow_mutable)
        text = report_markdown(report, 'enforce')
        print(text, end='')
        if arguments.summary:
            with open(arguments.summary, 'a', encoding='utf-8') as summary:
                summary.write(text)
        state = enforce(arguments.root, report)
    except Exception as error:  # noqa: BLE001 - every failure stops the deploy before Jekyll runs
        print(f'::error title=Edition gate::{type(error).__name__}: {error}')
        return 1
    if arguments.state:
        Path(arguments.state).parent.mkdir(parents=True, exist_ok=True)
        Path(arguments.state).write_text(pretty(state), encoding='utf-8')
    print(f"[edition-gate] enforced: {len(state['editions'])} editions, {len(state['withheld'])} withheld")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    editions = commands.add_parser('editions')
    editions.add_argument('--commit', required=True)
    editions.add_argument('--clock', required=True)
    editions.add_argument('--data', default='_data/research_editions.json')
    editions.add_argument('--state', help='the enforced gate state; overrides --data')
    editions.add_argument('--out', required=True)
    record = commands.add_parser('build-record')
    record.add_argument('--site', required=True)
    record.add_argument('--commit', required=True)
    record.add_argument('--attempt', required=True)
    record.add_argument('--clock', required=True)
    record.add_argument('--data', default='_data')
    record.add_argument('--gate-state', help='copy the enforced gate state into the record')
    record.add_argument('--out', required=True)
    unpacking = commands.add_parser('unpack')
    unpacking.add_argument('--tar', required=True)
    unpacking.add_argument('--out', required=True)
    commands.add_parser('hidden-files').add_argument('--site', required=True)
    digest = commands.add_parser('site-digest')
    digest.add_argument('--site', required=True)
    digest.add_argument('--record')
    post = commands.add_parser('postverify')
    post.add_argument('--url', required=True)
    post.add_argument('--sha256', required=True)
    post.add_argument('--timeout', type=float, default=300)
    post.add_argument('--interval', type=float, default=15)
    post_files = commands.add_parser('postverify-files')
    post_files.add_argument('--url', required=True, help='the served site root')
    post_files.add_argument('--record', required=True, help='the deploy record folder of the published site')
    post_files.add_argument('--path', action='append', dest='patterns',
                            help='a recorded path or pattern to check (repeatable); default: SERVED_FILES and the '
                                 'article page of each recorded embargo slug')
    post_files.add_argument('--timeout', type=float, default=300)
    post_files.add_argument('--interval', type=float, default=15)
    checking = commands.add_parser('gate')
    checking.add_argument('--mode', choices=['report', 'enforce'], required=True)
    checking.add_argument('--state', help='enforce: write the gate state (editions, withheld slugs) here')
    checking.add_argument('--root', default='.')
    checking.add_argument('--source', default='github', help='github, or a LocalSource directory')
    checking.add_argument('--repository', default=os.environ.get('GITHUB_REPOSITORY', ''))
    checking.add_argument('--served-url', default='auto', help='site URL, auto (from the Pages API) or none')
    checking.add_argument('--allow-mutable', action='store_true')
    checking.add_argument('--summary', help='append the Markdown report here (e.g. $GITHUB_STEP_SUMMARY)')
    asserting = commands.add_parser('assert-site')
    asserting.add_argument('--site', required=True)
    asserting.add_argument('--state', required=True)
    dispatch = commands.add_parser('check-dispatch')
    dispatch.add_argument('--fixture', default='')
    dispatch.add_argument('--publish', default='true')
    dispatch.add_argument('--rollback-run-id', default='')
    change = commands.add_parser('edition-change')
    change.add_argument('--site', required=True)
    change.add_argument('--url', required=True)
    rsource = commands.add_parser('rollback-source')
    rsource.add_argument('--run-id', required=True)
    rsource.add_argument('--repository', default=os.environ.get('GITHUB_REPOSITORY', ''))
    rcheck = commands.add_parser('rollback-check')
    rcheck.add_argument('--site', required=True)
    rcheck.add_argument('--root', default='.')
    guard = commands.add_parser('release-guard')
    guard.add_argument('--base', required=True)
    guard.add_argument('--head', required=True)
    guard.add_argument('--build-type', required=True)
    guard.add_argument('--root', default='.')
    arguments = parser.parse_args(argv)
    if arguments.command == 'gate':
        return run_gate(arguments)
    try:
        if arguments.command == 'editions':
            print(write_editions(arguments.commit, arguments.clock, arguments.data, arguments.out, arguments.state))
        elif arguments.command == 'build-record':
            outcome = build_record(arguments.site, arguments.commit, arguments.attempt, arguments.clock,
                                   arguments.data, arguments.out, arguments.gate_state)
            print(f"[deploy-record] {outcome['file_count']} files, list digest {outcome['files_sha256']}")
        elif arguments.command == 'assert-site':
            withheld, editions = assert_site(arguments.site, read_state(arguments.state))
            print(f'[assert-site] {editions} editions present, {withheld} withheld slugs absent')
        elif arguments.command == 'check-dispatch':
            apply = check_dispatch(arguments.fixture, arguments.publish, rollback_run_id=arguments.rollback_run_id)
            print(f'[check-dispatch] fixture {apply}' if apply else
                  f'[check-dispatch] rollback to run {arguments.rollback_run_id}' if arguments.rollback_run_id else
                  '[check-dispatch] ordinary build')
        elif arguments.command == 'edition-change':
            changed = edition_list_changed(arguments.site, arguments.url)
            print(f'changed={"true" if changed else "false"}')
        elif arguments.command == 'rollback-source':
            print(f'artifact={rollback_source(GitHubSource(arguments.repository), arguments.run_id)}')
        elif arguments.command == 'rollback-check':
            problems = rollback_problems(arguments.site, arguments.root)
            if problems:
                raise GateError('refusing the rollback:\n  ' + '\n  '.join(problems))
            print('[rollback-check] every edition the artifact shows is still released on main')
        elif arguments.command == 'release-guard':
            added = release_guard(arguments.root, arguments.base, arguments.head, arguments.build_type)
            print(f'[release-guard] {len(added)} release section(s) added; Pages build_type '
                  f'{arguments.build_type}')
        elif arguments.command == 'unpack':
            print(f'[unpack] {unpack(arguments.tar, arguments.out)} files')
        elif arguments.command == 'hidden-files':
            print(f'[hidden-files] {len(check_hidden_files(arguments.site))} allowed hidden paths, no others')
        elif arguments.command == 'site-digest':
            if arguments.record:
                outcome = verify_site(arguments.site, arguments.record)
                print(f"[site-digest] artifact matches the build record: {outcome['file_count']} files, "
                      f"list digest {outcome['files_sha256']}, commit {outcome['site_commit']}")
            else:
                print(sha256(file_list(site_files(arguments.site)).encode()))
        elif arguments.command == 'postverify-files':
            selected = served_selection(arguments.record, arguments.patterns)
            rounds = postverify_files(arguments.url, selected, arguments.timeout, arguments.interval)
            print(f'[postverify-files] {len(selected)} served files match the deploy record ({rounds} rounds)')
        else:
            attempts = postverify(arguments.url, arguments.sha256, arguments.timeout, arguments.interval)
            print(f'[postverify] served research-editions.json matches the artifact ({attempts} attempts)')
    except GateError as error:
        print(f'::error::{error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
