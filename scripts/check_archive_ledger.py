"""Account for every science-relevant merge on main since a given commit (read-only).

For each first-parent commit after SINCE whose diff is relevant to the
scientific check, recompute the study input digests at that commit with that
commit's own manifest rules, and compare them with the permanent packages in
REF. Each commit is reported as one of:

  archived                        a package exists for this commit
  identical to <source>           an earlier package has the same input digests
  superseded by <source>          a later commit on the list was archived
  missing                         none of the above: re-run its archive job

No stored ledger is needed and nothing is written. Exit status 1 means at
least one commit is missing.
"""
import argparse
import ast
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = 'methodology/evidence/'
# Every path the input manifest or the relevance rule can read, including the
# figure assets a study's claims.json declares (images/experiments/). Permanent
# evidence is excluded: it is never a study input.
MATERIALISE = ('methodology/', '_drafts/', '_posts/', 'scripts/', '.github/workflows/', '_includes/', '_layouts/',
               'images/experiments/')
ROOT_FILES = ('_config.yml', 'Gemfile', 'Gemfile.lock')


def git(root, *args, text=True):
    return subprocess.check_output(['git', *args], cwd=root, text=text)


def first_parent_commits(root, since, ref):
    return git(root, 'rev-list', '--first-parent', '--reverse', f'{since}..{ref}').split()


def changed_paths(root, commit):
    parents = git(root, 'rev-list', '--parents', '-n', '1', commit).split()[1:]
    if not parents:
        return None
    # Both sides of a move and no quoted names, as in experiment_ci.changed_paths. The listing is today's
    # code; only the relevance rule comes from the commit itself (relevant_at).
    listing = git(root, 'diff', '--name-only', '--no-renames', '-z', parents[0], commit, '--', text=False)
    return [name.decode('utf-8', 'backslashreplace') for name in listing.split(b'\0') if name]


def materialise(root, commit, destination):
    """Write the files the manifest rules can read at COMMIT into DESTINATION."""
    listing = git(root, 'ls-tree', '-r', '-z', commit, text=False).split(b'\0')
    wanted = []
    for entry in listing:
        if not entry:
            continue
        meta, name = entry.split(b'\t', 1)
        mode, kind, blob = meta.decode().split()
        path = os.fsdecode(name)  # the name as the file system spells it, UTF-8 or not
        if kind != 'blob' or path.startswith(EVIDENCE):
            continue
        if path.startswith(MATERIALISE) or path in ROOT_FILES:
            wanted.append((path, blob, mode))
    batch = subprocess.run(['git', 'cat-file', '--batch'], cwd=root, check=True, capture_output=True,
                           input=''.join(blob + '\n' for _, blob, _ in wanted).encode()).stdout
    offset = 0
    for path, blob, mode in wanted:
        header_end = batch.index(b'\n', offset)
        size = int(batch[offset:header_end].split()[2])
        raw = batch[header_end + 1:header_end + 1 + size]
        offset = header_end + 1 + size + 1
        relative = PurePosixPath(path)
        if relative.is_absolute() or '..' in relative.parts:
            raise ValueError(f'unsafe path in history: {path}')
        target = destination / path
        target.parent.mkdir(parents=True, exist_ok=True)
        if mode == '120000':
            target.symlink_to(raw.decode())
        else:
            target.write_bytes(raw)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def studies_at(tree):
    module = ast.parse((tree / 'scripts/run_experiments.py').read_text())
    for node in module.body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'STUDIES' for t in node.targets):
            return tuple(ast.literal_eval(node.value))
    raise ValueError('scripts/run_experiments.py defines no STUDIES')


def inputs_at(root, commit):
    with tempfile.TemporaryDirectory(prefix='archive-ledger-') as temporary:
        tree = Path(temporary)
        materialise(root, commit, tree)
        # The commit's own manifest rules, not today's, decide its inputs.
        evidence = load(tree / 'scripts/experiment_evidence.py', f'evidence_{commit}')
        return evidence.input_files(tree, studies_at(tree))


def relevant_at(root, commit, paths):
    try:
        source = subprocess.run(['git', 'show', f'{commit}:scripts/experiment_ci.py'], cwd=root, check=True,
                                capture_output=True, text=True).stdout
    except subprocess.CalledProcessError:
        return True  # before the relevance rule existed, every commit counts
    with tempfile.TemporaryDirectory(prefix='archive-ledger-ci-') as temporary:
        path = Path(temporary) / 'experiment_ci.py'
        path.write_text(source)
        return load(path, f'ci_{commit}').relevant(paths)


def packages_at(root, ref):
    """Source commit -> receipt inputs for every permanent package in REF."""
    packages = {}
    listing = subprocess.run(['git', 'ls-tree', '--name-only', ref, '--', EVIDENCE], cwd=root,
                             check=True, capture_output=True, text=True).stdout
    for line in (PurePosixPath(path).name for path in listing.splitlines()):
        try:
            receipt = json.loads(git(root, 'show', f'{ref}:{EVIDENCE}{line}/receipt.json'))
        except subprocess.CalledProcessError:
            continue
        packages[receipt['source_commit']] = receipt['inputs']
    return packages


def ledger(root, since, ref='HEAD'):
    packages = packages_at(root, ref)
    commits = first_parent_commits(root, since, ref)
    order = {commit: position for position, commit in enumerate(first_parent_commits(root, git(root, 'rev-list', '--max-parents=0', ref).split()[-1], ref))}
    # Packages in history order, so "identical to" names the first carrier.
    known = sorted(packages, key=lambda source: order.get(source, -1))
    rows = []
    for position, commit in enumerate(commits):
        paths = changed_paths(root, commit)
        if paths is not None and not relevant_at(root, commit, paths):
            continue
        inputs = inputs_at(root, commit)
        same = next((source for source in known if source != commit and packages[source] == inputs
                     and order.get(source, -1) <= order.get(commit, -1)), None)
        if commit in packages:
            status = 'archived' + (f', identical to {same}' if same else '')
        elif same:
            status = f'identical to {same}'
        else:
            later = next((c for c in commits[position + 1:] if c in packages), None)
            status = f'superseded by {later}' if later else 'missing'
        rows.append({'commit': commit, 'status': status})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('since', help='report first-parent commits after this one')
    parser.add_argument('--ref', default='HEAD', help='branch tip whose packages count (default HEAD)')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    rows = ledger(args.root, args.since, args.ref)
    if args.json:
        print(json.dumps(rows, indent=2))
    else:
        for row in rows:
            print(f"{row['commit'][:7]}  {row['status']}")
        print(f'{len(rows)} science-relevant commits; {sum(r["status"] == "missing" for r in rows)} missing')
    sys.exit(1 if any(row['status'] == 'missing' for row in rows) else 0)


if __name__ == '__main__':
    main()
