"""Replay a permanent evidence package from a cold machine with nothing fetched (B2, #128).

    python3 scripts/cold_replay.py methodology/evidence/<sha> --offline --netns auto --receipt-out replay.json

Preflight runs first and stops with one actionable line (exit 2) when a tool
is missing or a staged Go module is absent or differs from the receipt's
go.sum hash. --offline points Go at the staged module tree with fresh empty
caches. --netns auto re-runs the command in a network namespace with no
interface; --require-netns refuses to run without one. The replay itself is
scripts/replay_experiment_evidence.py, unchanged. Exit 1 means the replay
ran and differed from the archived digests.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import replay_experiment_evidence as replayer  # noqa: E402
import stage_go_modules as staging  # noqa: E402

INSIDE = 'COLD_REPLAY_IN_NETNS'
# Set only by the must_fail job to simulate a host where no namespace can be made.
SIMULATE_NO_NETNS = 'COLD_REPLAY_SIMULATE_NO_NETNS'


class Refusal(Exception):
    """A preflight or isolation failure: one actionable line, exit 2."""


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def needed_tools(receipt, study):
    """Tools the selected studies (and the pilot) need, from the archived inputs."""
    studies = [study] if study else [r['study'] for r in receipt['results']]
    tools = {'git'}
    for name in receipt['inputs']:
        parts = name.split('/')
        if len(parts) > 2 and parts[0] == 'methodology' and parts[1] in studies:
            if parts[-1] == 'go.mod':
                tools.add('go')
            if name.endswith('.mjs'):
                tools.add('node')
    if not study and receipt.get('go_dependencies'):
        tools.add('go')  # the pilot builds with Go
    return sorted(tools)


def needed_modules(receipt, study):
    """(module, version, h1) the selected Go directories resolved when the package was made."""
    wanted = set()
    for directory, record in (receipt.get('go_dependencies') or {}).items():
        parts = directory.split('/')
        if study and not (len(parts) > 1 and parts[1] == study):
            continue
        for module in record['modules']:
            if module.get('version') and module.get('sum'):
                wanted.add((module['path'], module['version'], module['sum']))
    return sorted(wanted)


def preflight(receipt, study, staged, offline):
    for tool in needed_tools(receipt, study):
        if shutil.which(tool) is None:
            raise Refusal(f'missing tool {tool}: install it or put it on PATH before replaying')
    if not offline:
        return
    for module, version, checksum in needed_modules(receipt, study):
        base = staged / staging.escape(module) / '@v' / version
        zipped, mod = base.with_name(version + '.zip'), base.with_name(version + '.mod')
        if not zipped.is_file() or not mod.is_file():
            raise Refusal(f'missing staged module {module}@{version} under {display(staged)}; run '
                          f'scripts/stage_go_modules.py stage on a networked machine, or replay without --offline')
        try:
            actual = staging.zip_hash(zipped.read_bytes())
        except Exception:
            actual = None
        if actual != checksum:
            raise Refusal(f'staged module {module}@{version} does not match go.sum ({checksum}); restage it')


def display(path):
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def observed_runtimes(tools):
    runtimes = {'python': platform.python_version()}
    for name, command in (('go', ['go', 'version']), ('node', ['node', '--version'])):
        if name in tools and shutil.which(name):
            runtimes[name] = subprocess.check_output(command, text=True).strip()
    return runtimes


def interfaces():
    with open('/proc/self/net/dev') as table:
        return sorted(line.split(':', 1)[0].strip() for line in table.readlines()[2:])


def isolation():
    # Any namespace whose only interface is loopback has no network, whether
    # this tool made it or a container runtime did (docker --network none).
    if interfaces() == ['lo']:
        return 'netns'
    return 'env' if os.environ.get('GOPROXY', '').startswith('file://') else 'none'


def reexecute_in_netns(argv):
    """Run this command again inside a new network namespace; return its exit code, or None."""
    if os.environ.get(SIMULATE_NO_NETNS) == '1':
        return None
    environment = {**os.environ, INSIDE: '1'}
    command = [sys.executable, str(Path(__file__).resolve()), *argv]
    if shutil.which('unshare') and subprocess.run(['unshare', '-rn', 'true'], capture_output=True).returncode == 0:
        return subprocess.run(['unshare', '-rn', *command], env=environment).returncode
    # Hosted runners restrict unprivileged namespaces; sudo makes the
    # namespace and setpriv drops straight back to the calling user.
    if shutil.which('sudo') and shutil.which('setpriv') and shutil.which('unshare'):
        if subprocess.run(['sudo', '-n', 'unshare', '-n', 'true'], capture_output=True).returncode == 0:
            pairs = [f'{key}={value}' for key, value in environment.items()]
            return subprocess.run(['sudo', '-n', 'unshare', '-n', 'setpriv', f'--reuid={os.getuid()}',
                                   f'--regid={os.getgid()}', '--init-groups', 'env', '-i', *pairs, *command]).returncode
    return None


def pinned_image(reference):
    """The reference if it names the research image by digest, else None (a tag can move)."""
    import re
    if re.fullmatch(r'ghcr\.io/onconsensus/website-research@sha256:[0-9a-f]{64}', reference or ''):
        return reference
    return None


def directory_bytes(path):
    return sum(p.stat().st_size for p in Path(path).rglob('*') if p.is_file() and not p.is_symlink()) if Path(path).exists() else 0


class PeakUse:
    """Largest size of a directory while the block runs, sampled every `interval` seconds and once at the end."""

    def __init__(self, path, interval=0.25):
        self.path, self.interval, self.peak, self.done = path, interval, 0, threading.Event()
        self.thread = threading.Thread(target=self.watch, daemon=True)

    def sample(self):
        try:
            self.peak = max(self.peak, directory_bytes(self.path))
        except OSError:
            pass  # the replay deletes files while they are being measured

    def watch(self):
        while not self.done.wait(self.interval):
            self.sample()

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.done.set()
        self.thread.join()
        self.sample()


def host():
    if os.environ.get('GITHUB_RUN_ID'):
        return {'kind': 'actions', 'run_id': os.environ['GITHUB_RUN_ID'], 'attempt': os.environ.get('GITHUB_RUN_ATTEMPT'),
                'runner_image': os.environ.get('ImageVersion')}
    if os.environ.get('CODESPACE_NAME'):
        return {'kind': 'codespace', 'name': os.environ['CODESPACE_NAME']}
    return {'kind': 'local'}


def tool_commit():
    try:
        return subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def indexed_package():
    """The one package _data/experiment_evidence.json names for every study."""
    index = json.loads((ROOT / '_data/experiment_evidence.json').read_text())
    packages = sorted({entry['package'] for entry in index.values()})
    if len(packages) != 1:
        raise Refusal(f'the index names {len(packages)} packages; pass one explicitly: {", ".join(packages)}')
    return ROOT / packages[0].lstrip('/')


def run(args):
    package = (indexed_package() if str(args.package) == 'indexed' else args.package).resolve()
    receipt = replayer.verify_package(package)
    if args.study and args.study not in {r['study'] for r in receipt['results']}:
        raise Refusal(f'{args.study}: study is absent from package {receipt["source_commit"]}')
    staged = args.staged.resolve()
    preflight(receipt, args.study, staged, args.offline)
    tools = needed_tools(receipt, args.study)
    runtimes = observed_runtimes(tools)
    differences = {name: {'receipt': receipt.get('runtimes', {}).get(name), 'observed': value}
                   for name, value in runtimes.items() if receipt.get('runtimes', {}).get(name) not in (None, value)}
    for name, difference in differences.items():
        print(f'runtime differs from the receipt: {name} {difference["observed"]} (archived {difference["receipt"]})', file=sys.stderr)
    if differences and args.strict_runtimes:
        raise Refusal('runtime versions differ from the receipt and --strict-runtimes was given')

    with tempfile.TemporaryDirectory(prefix='cold-replay-') as scratch:
        if args.offline:
            os.environ.update({'GOPROXY': staged.as_uri(), 'GOSUMDB': 'off', 'GOTOOLCHAIN': 'local',
                               'GOFLAGS': '-mod=readonly', 'GOWORK': 'off'})
            for name in ('GOMODCACHE', 'GOCACHE'):
                if not os.environ.get(name):
                    os.environ[name] = str(Path(scratch) / name.lower())
                Path(os.environ[name]).mkdir(parents=True, exist_ok=True)
                if any(Path(os.environ[name]).iterdir()):
                    raise Refusal(f'{name} {os.environ[name]} is not empty; a cold replay starts from an empty cache')
        level = isolation()
        # The replay's checkout, results and build files go to the default temporary folder: keep them measurable.
        work = Path(scratch) / 'work'
        work.mkdir()
        previous = os.environ.get('TMPDIR'), tempfile.tempdir
        os.environ['TMPDIR'], tempfile.tempdir = str(work), str(work)
        started = time.monotonic()
        outcome, error = 'match', None
        try:
            with PeakUse(work) as use:
                try:
                    replayer.replay(package, args.study)
                except (ValueError, subprocess.CalledProcessError) as failure:
                    outcome, error = 'differs', str(failure)
        finally:
            tempfile.tempdir = previous[1]
            if previous[0] is None:
                del os.environ['TMPDIR']
            else:
                os.environ['TMPDIR'] = previous[0]
        elapsed = round(time.monotonic() - started, 1)
        left = sorted(path.name for path in work.iterdir())
        caches = {name.lower(): directory_bytes(os.environ[name]) for name in ('GOMODCACHE', 'GOCACHE') if os.environ.get(name)}
        if args.offline:
            for name in ('GOMODCACHE', 'GOCACHE'):  # module caches are read-only on disk
                subprocess.run(['chmod', '-R', 'u+w', os.environ[name]], check=False)

    disk = {'work_peak_bytes': use.peak, 'caches_bytes': sum(caches.values()), 'left_in_work': left,
            'scratch_removed': not Path(scratch).exists()}
    selected = [r for r in receipt['results'] if not args.study or r['study'] == args.study]
    record = {
        'schema_version': 1, 'tool': 'scripts/cold_replay.py', 'tool_commit': tool_commit(),
        'replayed_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'package': {'source_commit': receipt['source_commit'], 'manifest_sha256': sha256(package / 'manifest.json')},
        'scope': args.study or 'all',
        'outcome': outcome, 'error': error,
        'studies': [{'study': r['study'], 'result_sha256': r['result_sha256'], 'controls': len(r['controls']),
                     'verdict': outcome} for r in selected],
        'controls': sum(len(r['controls']) for r in selected),
        'pilot': ('not run' if args.study else outcome) if (package / 'pilot/summary.json').exists() else 'absent',
        'runtimes': {'observed': runtimes, 'receipt': receipt.get('runtimes', {}), 'differences': differences},
        'image_digest': os.environ.get('COLD_REPLAY_IMAGE_DIGEST'),
        'isolation': level, 'offline': args.offline, 'host': host(),
        'wall_seconds': elapsed, 'cache_bytes': caches, 'disk': disk,
    }
    if args.receipt_out:
        args.receipt_out.write_text(json.dumps(record, indent=2, sort_keys=True) + '\n')
    print(f'Cold replay {outcome}: {len(selected)} studies, {record["controls"]} controls, pilot {record["pilot"]}, '
          f'isolation {level}, {elapsed} s, disk {(use.peak + disk["caches_bytes"]) / 1e6:.1f} MB '
          f'(scratch {"removed" if disk["scratch_removed"] else "NOT removed"}), package {receipt["source_commit"]}')
    if outcome != 'match':
        print(error, file=sys.stderr)
        return 1
    return 0


def parse(argv):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('package', type=Path, help="methodology/evidence/<source commit>, or 'indexed' for the package the index names")
    parser.add_argument('--study', help='replay one study only')
    parser.add_argument('--offline', action='store_true', help='use the staged Go modules and empty caches')
    parser.add_argument('--staged', type=Path, default=ROOT / staging.STAGED, help='staged module tree')
    parser.add_argument('--netns', choices=('auto', 'off'), default='off', help='run inside a network namespace')
    parser.add_argument('--require-netns', action='store_true', help='refuse to run without a network namespace')
    parser.add_argument('--strict-runtimes', action='store_true', help='fail when runtimes differ from the receipt')
    parser.add_argument('--receipt-out', type=Path, help='write the replay receipt here')
    return parser.parse_args(argv)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    args = parse(argv)
    try:
        if args.receipt_out:
            args.receipt_out = args.receipt_out.resolve()
        already_isolated = os.environ.get(INSIDE) == '1' or interfaces() == ['lo']
        if not already_isolated and (args.netns == 'auto' or args.require_netns):
            code = reexecute_in_netns(argv)
            if code is not None:
                return code
            if args.require_netns:
                raise Refusal('refusing to replay: --require-netns was given but no network namespace could be made '
                              '(needs unprivileged user namespaces, or passwordless sudo with unshare and setpriv)')
            print('no network namespace available; continuing with isolation env', file=sys.stderr)
        if args.require_netns and isolation() != 'netns':
            raise Refusal('refusing to replay: the namespace still has a network interface other than lo')
        return run(args)
    except Refusal as refusal:
        print(f'cold_replay: {refusal}', file=sys.stderr)
        return 2
    except (ValueError, KeyError, OSError) as error:
        print(f'cold_replay: cannot read package {args.package}: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
