"""Replay the permanent input snapshot in a clean, disposable Git checkout."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile


def verify_package(package):
    if any(path.is_symlink() for path in package.rglob('*')):
        raise ValueError('permanent evidence must not contain symlinks')
    manifest = json.loads((package / 'manifest.json').read_text())
    for name, expected in manifest['files'].items():
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or '\\' in name:
            raise ValueError(f'unsafe package path: {name}')
        target = package / name
        if target.is_symlink() or not target.is_file():
            raise ValueError(f'not a regular evidence file: {name}')
        raw = target.read_bytes()
        if len(raw) != expected['bytes'] or hashlib.sha256(raw).hexdigest() != expected['sha256']:
            raise ValueError(f'permanent evidence digest mismatch: {name}')
    actual = {p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file()} - {'manifest.json'}
    if actual != set(manifest['files']):
        raise ValueError('package inventory differs from its manifest')
    receipt = json.loads((package / 'receipt.json').read_text())
    if receipt['source_commit'] != manifest['source_commit']:
        raise ValueError('receipt source revision differs from manifest')
    return receipt


def replay(package, study=None):
    receipt = verify_package(package)
    results = receipt['results']
    if study:
        results = [r for r in results if r['study'] == study]
        if not results:
            raise ValueError(f'{study}: study is absent from this reviewed package')
    with tempfile.TemporaryDirectory(prefix='onconsensus-evidence-replay-') as temporary:
        checkout = Path(temporary) / 'checkout'
        shutil.copytree(package / 'inputs', checkout)
        subprocess.run(['git', 'init', '-q'], cwd=checkout, check=True)
        subprocess.run(['git', 'add', '.'], cwd=checkout, check=True)
        subprocess.run(['git', '-c', 'commit.gpgsign=false', '-c', 'user.name=Evidence replay', '-c', 'user.email=replay@example.invalid',
                        'commit', '-qm', 'Reconstruct archived inputs'], cwd=checkout, check=True)
        output = Path(temporary) / 'results'
        for result in results:
            subprocess.run([sys.executable, '-I', 'scripts/run_experiments.py', '--study', result['study'],
                            '--output-dir', str(output)], cwd=checkout, check=True)
            raw = (output / (result['study'] + '.json')).read_bytes()
            if hashlib.sha256(raw).hexdigest() != result['result_sha256'] or json.loads(raw)['checks'] != result['controls']:
                raise ValueError(f'{result["study"]}: replay differs from the reviewed digest or verdicts')
        if (package / 'pilot/summary.json').exists() and not study:
            archived = json.loads((package / 'pilot/summary.json').read_text())
            cases = {case['maintenance_member'] for case in archived['cases']}
            case = 'all' if len(cases) == 5 else next(iter(cases))
            subprocess.run([sys.executable, 'scripts/run_council_pilot.py', '--case', case,
                            '--profile', archived['profile'], '--seed-start', str(archived['seed_start']),
                            '--seeds', str(archived['seeds']), '--ticks', str(archived['logical_tick_limit']),
                            '--output-dir', str(output / 'pilot')], cwd=checkout, check=True)
            if json.loads((output / 'pilot/summary.json').read_text()) != archived:
                raise ValueError('pilot replay differs from archived trace digests and semantic outcomes')
    print(f'Replayed {len(results)} reviewed result digests from permanent inputs at source {receipt["source_commit"]}; temporary Actions artifacts were not used')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package', type=Path)
    parser.add_argument('--study')
    args = parser.parse_args()
    try:
        replay(args.package.resolve(), args.study)
    except (ValueError, KeyError) as error:
        parser.error(str(error))

if __name__ == '__main__':
    main()
