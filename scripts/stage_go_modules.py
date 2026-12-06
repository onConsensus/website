"""Stage the Go module bytes the studies build with, and verify them without Go.

  stage   (networked machine, Go installed) Start from an empty module cache,
          run the commands the suite runs in every Go module outside
          methodology/evidence/, then copy the downloaded .zip, .mod and .info
          files into _third_party/go-modules/ (a GOPROXY=file:// layout) and
          write _third_party/licenses.json.

  verify  (no Go, no network) Recompute every staged zip's and go.mod's h1:
          hash in Python, compare it with every go.sum line in the repository
          and with the licence table, and fail if a module a go.mod requires
          is absent or a staged file is unlisted.

Replay offline with
  GOPROXY=file://$PWD/_third_party/go-modules GOSUMDB=off GOTOOLCHAIN=local GOFLAGS=-mod=readonly
"""
import argparse
import base64
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
STAGED = Path('_third_party/go-modules')
TABLE = Path('_third_party/licenses.json')
SUFFIXES = ('.zip', '.mod', '.info')
# Commands the suite runs: go list in the receipt, go run in the studies,
# go build in the pilot and go test in the developer example.
COMMANDS = (['go', 'list', '-mod=readonly', '-deps', '.'], ['go', 'build', '-mod=readonly', '-o', os.devnull, '.'])
TEST_DIRECTORIES = ('scripts/experiment-tools/go-example',)
LICENCE_NAMES = re.compile(r'^(LICEN[CS]E|COPYING)(\.(md|txt))?$', re.IGNORECASE)
NOTICE_NAMES = re.compile(r'^(NOTICE|PATENTS)(\.(md|txt))?$', re.IGNORECASE)


class StagingError(Exception):
    pass


def h1(named_contents):
    """golang.org/x/mod/sumdb/dirhash.Hash1 over (name, bytes) pairs."""
    summary = hashlib.sha256()
    for name, raw in sorted(named_contents):
        if '\n' in name:
            raise StagingError(f'file name contains a newline: {name!r}')
        summary.update(f'{hashlib.sha256(raw).hexdigest()}  {name}\n'.encode())
    return 'h1:' + base64.b64encode(summary.digest()).decode()


def zip_hash(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        return h1((info.filename, archive.read(info)) for info in archive.infolist() if not info.is_dir())


def mod_hash(raw):
    return h1([('go.mod', raw)])


def escape(path):
    """Module path to its case-encoded cache path ('A' becomes '!a')."""
    return re.sub('[A-Z]', lambda m: '!' + m.group(0).lower(), path)


def module_directories(root):
    found = []
    for mod in sorted(root.rglob('go.mod')):
        relative = mod.parent.relative_to(root).as_posix()
        if relative.startswith(('methodology/evidence', '_third_party', '.git', '_site', 'node_modules', 'vendor')):
            continue
        found.append(relative)
    return found


def requirements(go_mod):
    """Module path -> version for every require directive in a go.mod."""
    text = re.sub(r'//[^\n]*', '', go_mod.read_text())
    required = {}
    for block in re.findall(r'^require\s*\((.*?)^\)', text, re.MULTILINE | re.DOTALL):
        for line in block.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                required[parts[0]] = parts[1]
    for path, version in re.findall(r'^require\s+(\S+)\s+(\S+)', text, re.MULTILINE):
        if path != '(':
            required[path] = version
    return required


def sums(root):
    """(module, version, kind) -> {hash: [go.sum files]} for every go.sum outside the evidence."""
    table = {}
    for directory in module_directories(root):
        go_sum = root / directory / 'go.sum'
        if not go_sum.exists():
            continue
        for line in go_sum.read_text().splitlines():
            if not line.strip():
                continue
            path, version, digest = line.split()
            kind = 'mod' if version.endswith('/go.mod') else 'zip'
            version = version.removesuffix('/go.mod')
            table.setdefault((path, version, kind), {}).setdefault(digest, []).append(f'{directory}/go.sum')
    return table


def classify_licence(text):
    if 'Apache License' in text and 'Version 2.0' in text:
        return 'Apache-2.0'
    if 'Permission is hereby granted, free of charge' in text:
        return 'MIT'
    if 'Redistribution and use in source and binary forms' in text:
        if 'Neither the name' in text or 'names of its contributors' in text or 'name of the copyright holder' in text:
            return 'BSD-3-Clause'
        return 'BSD-2-Clause'
    if 'Permission to use, copy, modify, and/or distribute' in text:
        return 'ISC'
    return 'UNKNOWN'


def licence_of(raw, prefix):
    """(licence file, SPDX guess, its SHA-256, other notice files) at the module root."""
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        top = sorted(name[len(prefix):] for name in archive.namelist()
                     if name.startswith(prefix) and '/' not in name[len(prefix):])
        notices = [name for name in top if NOTICE_NAMES.match(name)]
        candidates = [name for name in top if LICENCE_NAMES.match(name)]
        if not candidates:
            return None, 'UNKNOWN', None, notices
        text = archive.read(prefix + candidates[0])
        return candidates[0], classify_licence(text.decode('utf-8', 'replace')), hashlib.sha256(text).hexdigest(), notices


def stage(root, go='go'):
    if shutil.which(go) is None:
        raise StagingError('stage needs the go command on PATH')
    with tempfile.TemporaryDirectory(prefix='stage-go-modules-') as temporary:
        cache = Path(temporary) / 'modcache'
        environment = {**os.environ, 'GOMODCACHE': str(cache), 'GOCACHE': str(Path(temporary) / 'build'),
                       'GOFLAGS': '-mod=readonly', 'GOTOOLCHAIN': 'local', 'GOWORK': 'off'}
        for directory in module_directories(root):
            # A test-only module has no package to build; the suite runs its tests.
            commands = [['go', 'test', '-mod=readonly', '-count=1', './...']] if directory in TEST_DIRECTORIES else COMMANDS
            for command in commands:
                completed = subprocess.run([go if c == 'go' else c for c in command], cwd=root / directory,
                                           env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
                if completed.returncode:
                    raise StagingError(f'{" ".join(command)} failed in {directory}:\n{completed.stderr.strip()}')
        download = cache / 'cache/download'
        target = root / STAGED
        if target.exists():
            shutil.rmtree(target)
        copied = []
        for file in sorted(download.rglob('*')):
            relative = file.relative_to(download).as_posix()
            if file.is_file() and file.suffix in SUFFIXES and '/@v/' in relative and not relative.startswith('sumdb/'):
                destination = target / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(file, destination)
                copied.append(relative)
    write_table(root, copied)
    print(f'Staged {len(copied)} files under {STAGED}')


def parse_staged(relative):
    module, _, name = relative.partition('/@v/')
    version, suffix = os.path.splitext(name)
    return module, version, suffix[1:]


def unescape(path):
    return re.sub('!([a-z])', lambda m: m.group(1).upper(), path)


def write_table(root, copied):
    modules = {}
    for relative in copied:
        escaped, version, kind = parse_staged(relative)
        module = unescape(escaped)
        entry = modules.setdefault((module, version), {'module': module, 'version': version})
        raw = (root / STAGED / relative).read_bytes()
        entry.setdefault('files', {})[kind] = {'path': relative, 'sha256': hashlib.sha256(raw).hexdigest(), 'bytes': len(raw)}
        if kind == 'zip':
            name, spdx, digest, notices = licence_of(raw, f'{module}@{version}/')
            entry.update({'h1': zip_hash(raw), 'licence_file': name, 'licence_sha256': digest, 'spdx': spdx,
                          'notice_files': notices,
                          'upstream': f'https://pkg.go.dev/{module}@{version}'})
        elif kind == 'mod':
            entry['go_mod_h1'] = mod_hash(raw)
    table = {'schema_version': 1, 'retrieved': date.today().isoformat(),
             'note': 'Unmodified module files from the Go module proxy. spdx is a text match; confirmed_by records '
                     'the person who read each licence file.',
             'modules': [modules[key] for key in sorted(modules)]}
    previous = json.loads((root / TABLE).read_text()) if (root / TABLE).exists() else {}
    confirmed = {(m['module'], m['version']): m.get('confirmed_by') for m in previous.get('modules', [])}
    for entry in table['modules']:
        if 'h1' in entry:
            entry['confirmed_by'] = confirmed.get((entry['module'], entry['version']))
    (root / TABLE).write_text(json.dumps(table, indent=2, sort_keys=True) + '\n')


def verify(root):
    problems = []
    table_path = root / TABLE
    if not table_path.exists():
        raise StagingError(f'{TABLE} is missing; run stage')
    table = json.loads(table_path.read_text())
    staged_dir = root / STAGED
    listed = {}
    for entry in table['modules']:
        for kind, record in entry['files'].items():
            relative = record['path']
            path = PurePosixPath(relative)
            if path.is_absolute() or '..' in path.parts:
                problems.append(f'unsafe staged path {relative}')
                continue
            listed[relative] = (entry, kind, record)
    present = {p.relative_to(staged_dir).as_posix() for p in staged_dir.rglob('*') if p.is_file()} if staged_dir.exists() else set()
    for extra in sorted(present - set(listed)):
        problems.append(f'{extra}: staged file is not in {TABLE}')
    checked = {}
    for relative, (entry, kind, record) in sorted(listed.items()):
        label = f"{entry['module']}@{entry['version']}"
        file = staged_dir / relative
        if relative not in present or file.is_symlink():
            problems.append(f'{label}: staged {kind} file is missing ({relative})')
            continue
        raw = file.read_bytes()
        if hashlib.sha256(raw).hexdigest() != record['sha256'] or len(raw) != record['bytes']:
            problems.append(f'{label}: {kind} bytes differ from {TABLE}')
            continue
        if kind == 'zip':
            try:
                digest = zip_hash(raw)
            except (zipfile.BadZipFile, StagingError) as error:
                problems.append(f'{label}: zip cannot be read ({error})')
                continue
            if digest != entry.get('h1'):
                problems.append(f'{label}: zip hash {digest} differs from {TABLE}')
            checked[(entry['module'], entry['version'], 'zip')] = digest
        elif kind == 'mod':
            checked[(entry['module'], entry['version'], 'mod')] = mod_hash(raw)
    for (module, version, kind), digests in sorted(sums(root).items()):
        actual = checked.get((module, version, kind))
        for digest, files in digests.items():
            if actual is not None and actual != digest:
                problems.append(f'{module}@{version}: staged {kind} hash {actual} differs from {", ".join(files)} ({digest})')
    for directory in module_directories(root):
        for module, version in sorted(requirements(root / directory / 'go.mod').items()):
            for kind in ('zip', 'mod'):
                if (module, version, kind) not in checked:
                    problems.append(f'{module}@{version}: required by {directory}/go.mod but its {kind} is not staged; '
                                    f'run python3 scripts/stage_go_modules.py stage')
    for entry in table['modules']:
        if 'h1' in entry and entry.get('spdx') in (None, 'UNKNOWN'):
            problems.append(f"{entry['module']}@{entry['version']}: no recognised licence file")
    if problems:
        raise StagingError('\n'.join(problems))
    zips = sum(1 for key in checked if key[2] == 'zip')
    print(f'Verified {zips} module zips and {len(checked) - zips} go.mod files against every go.sum; '
          f'{sum(r["bytes"] for _, _, r in listed.values())} bytes staged')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=('stage', 'verify'))
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    try:
        (stage if args.mode == 'stage' else verify)(args.root)
    except StagingError as error:
        print(f'stage_go_modules {args.mode}: {error}', file=sys.stderr)
        sys.exit(2)


if __name__ == '__main__':
    main()
