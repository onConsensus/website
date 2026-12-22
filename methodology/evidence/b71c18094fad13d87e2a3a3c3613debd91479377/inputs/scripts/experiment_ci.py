"""Relevance and final-status decisions for the always-present scientific check."""
import argparse
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import zipfile

PREFIXES = ('_drafts/', '_posts/', 'methodology/', 'scripts/experiment-tools/', '_includes/', '_layouts/', '_data/', 'assets/', 'js/',
            '_third_party/', '_authors/', '_series/',
            # Study figures drawn from a result; scripts/experiment-tools tests check them (developer_scenarios).
            'images/experiments/')
FILES = {'.github/workflows/experiments.yml', 'scripts/run_experiments.py', 'scripts/run_council_pilot.py',
         'scripts/experiment_evidence.py', 'scripts/experiment_ci.py', 'scripts/archive_experiment_evidence.py',
         'scripts/replay_experiment_evidence.py', 'scripts/test_experiment_evidence.py',
         '_config.yml', 'Gemfile', 'Gemfile.lock', 'scripts/build_methodology.rb',
         # Bounded dispatch and run intake (#129): their tests run in reproduce.
         'scripts/case_ledger.py', 'scripts/test_case_ledger.py', 'scripts/intake_run_artifact.py',
         'scripts/test_intake_run_artifact.py', '.github/workflows/bounded-dispatch.yml',
         # The archive ledger and the archive tests: reproduce runs them, and archive needs reproduce.
         'scripts/check_archive_ledger.py', 'scripts/test_publication_archive.py',
         'scripts/archive_evidence_with_retry.sh',
         # Read by the staged rendered_claims build and its checks, or route pull requests (scripts/ci_lanes.py).
         'feed.xml', 'atom.xml', 'feed.json', 'search.json', 'podcast.xml', 'scripts/validate_frontmatter.rb',
         'scripts/stage_go_modules.py', 'scripts/ci_lanes.py', 'scripts/test_ci_lanes.py'}


# What the archive job itself writes. A push of only these paths must not
# start another archive job (cycle guard).
ARCHIVE_WRITES = ('methodology/evidence/',)
ARCHIVE_INDEX = '_data/experiment_evidence.json'


# Every experiment script is an evidence input (the input_files glob), so any edit to one is relevant.
EXPERIMENT_SCRIPT = re.compile(r'scripts/[^/]*experiment[^/]*\.py')
# Nested _posts/ and _drafts/ folders Jekyll reads (no folder above starts with _, # or ~); same as ci_lanes.NESTED.
NESTED_ARTICLE = re.compile(r'(?:[^/_#~][^/]*/)+_(?:posts|drafts)/.+')


def relevant(paths):
    return any(p.startswith(PREFIXES) or p in FILES or EXPERIMENT_SCRIPT.fullmatch(p) or NESTED_ARTICLE.fullmatch(p)
               for p in paths)


def changed_paths(base, head, no_renames=True):
    """Every path that differs between two commits: the same list for a push and a pull request.

    --no-renames lists both sides of a move, so a file moved out of a science tree still counts. -z stops
    git quoting a name with a non-ASCII or control character, which would then match no prefix. Bytes that
    are not UTF-8 are kept as a backslash escape, so every name can be printed. `no_renames` is accepted
    for older callers and no longer changes the listing."""
    command = ['git', 'diff', '--name-only', '--no-renames', '-z', base, head, '--']
    return [name.decode('utf-8', 'backslashreplace') for name in subprocess.check_output(command).split(b'\0') if name]


def pr_relevant(paths, base, root='.'):
    """Pull requests only: the content-aware lane router decides; any failure runs science."""
    try:  # lazy and by path: check_archive_ledger.py and test_publication_archive.py load this file alone
        spec = importlib.util.spec_from_file_location('ci_lanes', Path(__file__).with_name('ci_lanes.py'))
        lanes = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(lanes)
        run, reasons = lanes.science_on_pr(paths, Path(root), base, relevant)
    except Exception as error:
        print(f'lane router unavailable ({error!r}); running every science job')
        return True
    print(json.dumps({'science_reasons': reasons}, indent=2))
    return run


def archive_output_only(paths):
    return bool(paths) and all(p.startswith(ARCHIVE_WRITES) or p == ARCHIVE_INDEX for p in paths)


def decide(event_name, paths, run, study=None):
    return {'run': str(run).lower(),
            'pilot': str(event_name == 'workflow_dispatch' and study == 'council-handover-pilot').lower(),
            'archive': str(event_name == 'push' and run and not archive_output_only(paths)).lower()}


def unpack(archive, digest, destination):
    """Unpack a producer's artifact ZIP only if its SHA-256 equals the producer's digest."""
    raw = Path(archive).read_bytes()
    expected = digest.strip().lower().removeprefix('sha256:')
    if not re.fullmatch('[0-9a-f]{64}', expected):
        raise ValueError(f'producer digest is not a SHA-256: {digest!r}')
    actual = hashlib.sha256(raw).hexdigest()
    if actual != expected:
        raise ValueError(f'artifact SHA-256 {actual} differs from the producer output {expected}; nothing unpacked')
    destination = Path(destination)
    with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
        members, seen = [], set()
        for info in bundle.infolist():
            name = info.filename
            path = PurePosixPath(name)
            if (not name or name.startswith('/') or '\\' in name or ':' in path.parts[0]
                    or '..' in path.parts or name in seen):
                raise ValueError(f'unsafe artifact member: {name!r}')
            if stat.S_ISLNK(info.external_attr >> 16):
                raise ValueError(f'artifact member is a symlink: {name!r}')
            seen.add(name)
            members.append(info)
        for info in members:
            target = destination / info.filename
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            if target.exists() or target.is_symlink():
                raise ValueError(f'artifact member would overwrite {target}')
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(bundle.read(info))
    return len(members)


def final_status(needs):
    classification = needs.get('relevance', {})
    if classification.get('result') != 'success' or classification.get('outputs', {}).get('run') not in ('true', 'false'):
        raise ValueError('relevance prerequisite failed or produced no valid decision')
    outputs = classification['outputs']
    run = outputs['run'] == 'true'
    required = {'reproduce': run, 'rendered_claims': run, 'developer_scenarios': run, 'pilot_regression': run,
                'broader_pilot': outputs.get('pilot') == 'true', 'archive': outputs.get('archive') == 'true'}
    for job, enabled in required.items():
        expected = 'success' if enabled else 'skipped'
        actual = needs.get(job, {}).get('result')
        if actual != expected:
            raise ValueError(f'{job}: expected {expected}, observed {actual}; prerequisite failure propagates')
    return 'Scientific evidence verified.' if run else 'Unrelated edit: scientific prerequisites explicitly skipped; completed successfully.'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('relevance', 'status', 'unpack'))
    parser.add_argument('archive', nargs='?', type=Path, help='unpack: the downloaded artifact ZIP')
    parser.add_argument('--digest', help='unpack: the producer job\'s artifact-digest output')
    parser.add_argument('--dest', type=Path, help='unpack: destination directory')
    args = parser.parse_args()
    if args.mode == 'unpack':
        if not (args.archive and args.digest and args.dest):
            parser.error('unpack needs ARCHIVE, --digest and --dest')
        try:
            count = unpack(args.archive, args.digest, args.dest)
        except (ValueError, zipfile.BadZipFile) as error:
            parser.error(str(error))
        print(f'Unpacked {count} members of {args.archive} into {args.dest} after checking its SHA-256')
        return
    if args.mode == 'status':
        print(final_status(json.loads(os.environ['NEEDS_JSON'])))
        return
    event_name = os.environ['GITHUB_EVENT_NAME']
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    if event_name == 'workflow_dispatch':
        paths, run = [], True
    else:
        base = event['pull_request']['base']['sha'] if event_name == 'pull_request' else event['before']
        head = event['pull_request']['head']['sha'] if event_name == 'pull_request' else event['after']
        if base == '0' * 40:
            paths, run = [], True
        else:
            pr = event_name == 'pull_request'
            paths = changed_paths(base, head)
            run = pr_relevant(paths, base) if pr else relevant(paths)
    outputs = decide(event_name, paths, run, os.environ.get('STUDY'))
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write(''.join(f'{key}={value}\n' for key, value in outputs.items()))
    print(json.dumps({'changed_files': paths, **outputs}, indent=2))

if __name__ == '__main__':
    main()
