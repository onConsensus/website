#!/usr/bin/env python3
"""Save the Actions API record of one workflow run as committed evidence (#127, B15 groundwork).

    collect_run_record.py RUN_ID --repository OWNER/REPO --out FOLDER

Run pages and their API responses expire with the retention period, so an
edition or a rehearsal record commits the responses it relies on instead of
only linking to them. This writes FOLDER/runs/<RUN_ID>.json:

    {"schema_version": 1, "repository": ..., "run_id": ..., "collected_at": ...,
     "run":       GET repos/{repo}/actions/runs/{id},
     "attempts":  {"<n>": GET .../runs/{id}/attempts/{n}}      for every attempt,
     "jobs":      {"<n>": [every job of .../attempts/{n}/jobs]},
     "artifacts": [every artifact of .../runs/{id}/artifacts],
     "approvals": GET .../runs/{id}/approvals}

`edition_release.py check-runs` reads the "run" and "attempts" keys of this
file once the live API no longer serves the run. Responses are stored as
GitHub returned them, with sorted keys. An existing record is never
overwritten. Every call is a GET.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys


class CollectionError(RuntimeError):
    """A request failed, the run does not exist, or the record already exists."""


def gh_get(path):
    result = subprocess.run(['gh', 'api', '-X', 'GET', '-H', 'X-GitHub-Api-Version: 2022-11-28', path],
                            capture_output=True, text=True)
    if result.returncode:
        raise CollectionError(f'GET {path} failed: {result.stderr.strip()}')
    return json.loads(result.stdout)


def paged(fetch, path, key):
    """Every item of a list endpoint that answers {"total_count": n, key: [...]}."""
    items, page = [], 1
    while True:
        response = fetch(f'{path}?per_page=100&page={page}')
        batch = response[key]
        items += batch
        if not batch or len(items) >= response['total_count']:
            return items
        page += 1


def collect(run_id, repository, fetch=gh_get, now=None):
    if not re.fullmatch(r'[0-9]+', str(run_id)):
        raise CollectionError(f'run id must be digits, got {run_id!r}')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise CollectionError(f'bad repository {repository!r}')
    base = f'repos/{repository}/actions/runs/{run_id}'
    run = fetch(base)
    if not run or str(run.get('id')) != str(run_id):
        raise CollectionError(f'run {run_id} was not returned by the API')
    count = run.get('run_attempt', 1)
    attempts = {str(n): fetch(f'{base}/attempts/{n}') for n in range(1, count + 1)}
    jobs = {str(n): paged(fetch, f'{base}/attempts/{n}/jobs', 'jobs') for n in range(1, count + 1)}
    return {'schema_version': 1, 'repository': repository, 'run_id': str(run_id),
            'collected_at': now or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'run': run, 'attempts': attempts, 'jobs': jobs,
            'artifacts': paged(fetch, f'{base}/artifacts', 'artifacts'),
            'approvals': fetch(f'{base}/approvals')}


def write(record, folder):
    target = Path(folder) / 'runs' / f'{record["run_id"]}.json'
    if target.exists():
        raise CollectionError(f'{target} exists; a committed record is never overwritten')
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(record, indent=2, sort_keys=True, ensure_ascii=False) + '\n')
    return target


def main(argv=None, fetch=gh_get):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('run_id')
    parser.add_argument('--repository', required=True)
    parser.add_argument('--out', type=Path, required=True, help='a provenance/ folder; the file goes in runs/')
    args = parser.parse_args(argv)
    try:
        record = collect(args.run_id, args.repository, fetch)
        target = write(record, args.out)
    except CollectionError as error:
        print(f'collect_run_record: {error}', file=sys.stderr)
        return 1
    run = record['run']
    print(f'{target}: run {args.run_id} ({run.get("name")}, {run.get("event")}, head {run.get("head_sha")}), '
          f'{len(record["attempts"])} attempt(s), {sum(len(j) for j in record["jobs"].values())} job(s), '
          f'{len(record["artifacts"])} artifact(s), conclusion {run.get("conclusion")}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
