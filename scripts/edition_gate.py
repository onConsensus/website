#!/usr/bin/env python3
"""Deploy-time checks for the published site (B5, #125). Standard library only.

    edition_gate.py editions --commit SHA --clock TIME [--data FILE] --out SITE/research-editions.json
    edition_gate.py build-record --site SITE --commit SHA --attempt N --clock TIME [--data DIR] --out DIR
    edition_gate.py unpack --tar ARTIFACT.tar --out DIR
    edition_gate.py site-digest --site SITE [--record DIR]
    edition_gate.py postverify --url URL --sha256 HEX [--timeout SECONDS] [--interval SECONDS]

`build` in .github/workflows/deploy.yml writes research-editions.json into the site and a deploy record
beside it: the run's single clock, the commit it built, the run attempt, the embargo and Bitcoin data the
build used, and a sorted SHA-256 list of every file in the site. `verify` unpacks the Pages artifact with
`unpack`, checks it against that list with `site-digest --record`, and runs scripts/assert_embargo.rb on
those bytes with the recorded clock and data. `postverify` fetches the served research-editions.json and
compares it with the bytes the build wrote.

The file list follows actions/upload-pages-artifact v3: files only, symbolic links followed, and any path
with a `.git` or `.github` component left out, because its tar step excludes those names.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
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
    arguments = parser.parse_args(argv)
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
