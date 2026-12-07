"""Archive a verified run without executing anything from the downloaded artifact."""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def safe_relative(name):
    path = PurePosixPath(name)
    if path.is_absolute() or '..' in path.parts or not path.parts or '\\' in name:
        raise ValueError(f'unsafe evidence path: {name}')
    return path


def identical_package(receipt, files, root, index):
    """Return the source commit of the indexed package with the same science, if any.

    Same science means the same input digests, the same result entries and,
    when the candidate carries a pilot, the same pilot summary. Every study in
    the candidate must already point at that one package.
    """
    sources = {index.get(result['study'], {}).get('source_commit') for result in receipt['results']}
    if len(sources) != 1 or None in sources:
        return None
    source = sources.pop()
    if not re.fullmatch('[0-9a-f]{40}', source) or source == receipt['source_commit']:
        return None
    package = root / 'methodology/evidence' / source
    if not (package / 'manifest.json').is_file():
        return None
    from replay_experiment_evidence import verify_package
    previous = verify_package(package)
    if previous.get('inputs') != receipt['inputs'] or previous.get('results') != receipt['results']:
        return None
    if 'pilot/summary.json' in files:
        summary = package / 'pilot/summary.json'
        if not summary.is_file() or summary.read_bytes() != files['pilot/summary.json']:
            return None
    return source


def archive(source, root=ROOT, skip_identical=False):
    receipt = json.loads((source / 'receipt.json').read_text())
    revision = receipt['source_commit']
    if not re.fullmatch('[0-9a-f]{40}', revision) or receipt['source_modified']:
        raise ValueError('archive requires a clean checked-out source commit')
    if receipt.get('schema_version') != 2 or not receipt.get('inputs') or not receipt.get('results'):
        raise ValueError('incomplete evidence receipt')
    files = {'receipt.json': (source / 'receipt.json').read_bytes()}
    for path, expected in receipt['inputs'].items():
        safe_relative(path)
        raw = subprocess.check_output(['git', 'show', f'{revision}:{path}'], cwd=root)
        if sha(raw) != expected:
            raise ValueError(f'input digest differs from cited commit: {path}')
        files['inputs/' + path] = raw
    for result in receipt['results']:
        study = result['study']
        if not re.fullmatch('experiment-[a-z0-9-]+', study):
            raise ValueError('unsafe study name')
        controls = result['controls']
        if not controls or any(verdict is not True for verdict in controls.values()):
            raise ValueError(f'{study}: nonpassing control verdicts')
        raw = (source / (study + '.json')).read_bytes()
        if sha(raw) != result['result_sha256'] or json.loads(raw)['checks'] != controls:
            raise ValueError(f'{study}: result digest or controls differ from receipt')
        files['results/' + study + '.json'] = raw
    # A pilot artifact is optional, but if present each trace is checked against
    # the independently gated summary before being made permanent.
    pilot = source / 'pilot/summary.json'
    if pilot.exists():
        summary = json.loads(pilot.read_text())
        if not summary['checks'] or not all(v is True for v in summary['checks'].values()):
            raise ValueError('pilot semantic controls did not pass')
        files['pilot/summary.json'] = pilot.read_bytes()
        pilot_receipt = source / 'pilot/receipt.json'
        if not pilot_receipt.exists():
            raise ValueError('pilot trace has no actual-runtime receipt')
        observed = json.loads(pilot_receipt.read_text())
        if observed['source_commit'] != revision or observed['summary_sha256'] != sha(pilot.read_bytes()):
            raise ValueError('pilot receipt is bound to a different source or summary')
        for name, expected in observed['inputs'].items():
            safe_relative(name)
            if receipt['inputs'].get(name) != expected:
                raise ValueError(f'pilot input differs from the reproduced source manifest: {name}')
        files['pilot/receipt.json'] = pilot_receipt.read_bytes()
        for case in summary['cases'] + summary['negative_controls']:
            name = case['trace']
            safe_relative(name)
            if len(PurePosixPath(name).parts) != 1:
                raise ValueError('pilot trace must be a plain filename')
            raw = (source / 'pilot' / name).read_bytes()
            if sha(raw) != case['trace_sha256']:
                raise ValueError(f'pilot trace digest differs: {name}')
            files['pilot/' + name] = raw
    destination = root / 'methodology/evidence' / revision
    index_path = root / '_data/experiment_evidence.json'
    index = json.loads(index_path.read_text()) if index_path.exists() else {}
    # Opt-in: a merge that changes no study input or result adds no package.
    # The index keeps naming the first commit that carried this science.
    if skip_identical and not destination.exists():
        same = identical_package(receipt, files, root, index)
        if same:
            print(f'science identical to {same}; no package written for {revision}')
            return root / 'methodology/evidence' / same
    manifest = {'schema_version': 1, 'source_commit': revision,
                'files': {name: {'sha256': sha(raw), 'bytes': len(raw)} for name, raw in sorted(files.items())}}
    files['manifest.json'] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
    # Each source revision has one immutable reviewed package. A retry never
    # silently replaces its receipt with a different run or attempt.
    if destination.exists():
        existing = {p.relative_to(destination).as_posix(): p.read_bytes() for p in destination.rglob('*') if p.is_file()}
        if files != existing:
            from replay_experiment_evidence import verify_package
            previous = verify_package(destination)
            scientific_files = {name: raw for name, raw in files.items() if name not in ('receipt.json', 'pilot/receipt.json', 'manifest.json')}
            previous_scientific_files = {name: raw for name, raw in existing.items() if name not in ('receipt.json', 'pilot/receipt.json', 'manifest.json')}
            if previous['inputs'] != receipt['inputs'] or previous['results'] != receipt['results'] or scientific_files != previous_scientific_files:
                raise ValueError(f'evidence for {revision} is already archived with different scientific content')
            # Keep the first reviewed run's variable receipt metadata intact.
            receipt = previous
            print(f'Kept existing immutable receipt for {revision}')
    else:
        for name, raw in files.items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(raw)
    # Content identity, rather than commit ancestry, also handles squash
    # merges. A late run may be preserved, but cannot relink a different
    # current method/article tree to old scientific evidence.
    current_inputs_match = all((root / name).is_file() and not (root / name).is_symlink()
                               and sha((root / name).read_bytes()) == expected
                               for name, expected in receipt['inputs'].items())
    for result in receipt['results']:
        if not current_inputs_match:
            continue
        index[result['study']] = {'source_commit': revision, 'result_sha256': result['result_sha256'],
                                  'package': f'/methodology/evidence/{revision}',
                                  'run_id': receipt.get('run_id'), 'controls': len(result['controls']),
                                  'bindings': len(result.get('verified_article_values') or [])}
        # K4c (#125 plan): the claim status reaches the rolling index once the receipt carries it (A2).
        if result.get('claim_status') is not None:
            index[result['study']]['claim_status'] = result['claim_status']
    index_path.write_text(json.dumps(index, indent=2, sort_keys=True) + '\n')
    print(f'Archived {len(receipt["results"])} studies and {len(files)} evidence files at {destination}')
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('results', type=Path)
    parser.add_argument('--skip-identical', action='store_true',
                        help='write no package when the indexed package has the same inputs and results')
    args = parser.parse_args()
    try:
        archive(args.results.resolve(), skip_identical=args.skip_identical)
    except (ValueError, KeyError) as error:
        parser.error(str(error))

if __name__ == '__main__':
    main()
