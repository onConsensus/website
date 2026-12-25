#!/usr/bin/env python3
"""Compare two index entries from one checkout. Never infer review or release."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = r'/methodology/evidence/([0-9a-f]{40})'
DIGEST = r'[0-9a-f]{64}'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def load_index(path):
    # Only the two fixed filenames are opened. Never follow paths from JSON.
    require(not path.is_symlink() and not path.parent.is_symlink(), 'linked index')
    with path.open(encoding='utf-8') as stream:
        return json.load(stream, object_pairs_hook=unique_keys)


def compare(study, version, editions, evidence):
    require(re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', study), 'invalid study')
    require(re.fullmatch(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', version), 'invalid version')
    entry = editions[study]
    pinned = entry['versions'][version]
    current = evidence[study]
    require(pinned['path'] == f'/methodology/editions/{study}/v{version}/edition.json',
            'edition path mismatch')
    if entry['version'] == version:
        for key in ('edition_digest', 'status', 'package'):
            require(entry[key] == pinned[key], 'inconsistent selected edition')
    source = re.fullmatch(PACKAGE, pinned['package'])
    require(source and re.fullmatch(PACKAGE, current['package']), 'invalid package path')
    require(current['package'] == '/methodology/evidence/' + current['source_commit'],
            'current source mismatch')
    require(re.fullmatch(r'[1-9][0-9]*', current['run_id']), 'invalid run ID')
    for digest in (pinned['edition_digest'], pinned['result_sha256'], current['result_sha256']):
        require(re.fullmatch(DIGEST, digest), 'invalid digest')
    status = pinned['status']
    if status in ('candidate', 'rehearsal'):
        require(pinned['release_tag'] is None and pinned['published_at'] is None,
                'unexpected release metadata')
    else:
        require(status in ('released', 'superseded', 'withdrawn'), 'unknown status')
        require(pinned['release_tag'] == f'edition/{study}/v{version}', 'unexpected release tag')
        require(datetime.fromisoformat(pinned['published_at']).tzinfo is not None,
                'invalid release time')
    same_package = pinned['package'] == current['package']
    same_result = pinned['result_sha256'] == current['result_sha256']
    require(not same_package or same_result, 'conflicting results for one package')
    return {
        'scope': 'index_comparison_only', 'study': study, 'version': version,
        'edition': {'source_commit': source[1], 'indexed_status': status,
                    'edition_digest': pinned['edition_digest'], 'package': pinned['package'],
                    'result_sha256': pinned['result_sha256']},
        'current_evidence': {key: current[key] for key in
                             ('source_commit', 'package', 'run_id', 'result_sha256')},
        'same_package': same_package, 'same_result_digest': same_result,
    }


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('study')
    parser.add_argument('version')
    args = parser.parse_args(argv)
    try:
        report = compare(args.study, args.version,
                         load_index(root / '_data/research_editions.json'),
                         load_index(root / '_data/experiment_evidence.json'))
    except (KeyError, TypeError, ValueError, OSError, RecursionError) as error:
        # Avoid echoing untrusted data or absolute paths into review logs.
        print(json.dumps({'status': 'NO_DECISION', 'reason': type(error).__name__}))
        return 1
    print(json.dumps(report, sort_keys=True, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
