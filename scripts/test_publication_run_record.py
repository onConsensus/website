"""Tests for the run-record collector (#127, B15 groundwork). A fake API; no network."""
import json
from pathlib import Path
import tempfile
import unittest

import collect_run_record as collector
import edition_release as release

REPO = 'o/r'
BASE = f'repos/{REPO}/actions/runs/20'
SOURCE = 'a' * 40


def attempt(number, **changes):
    record = {'id': 20, 'run_attempt': number, 'head_sha': SOURCE, 'event': 'push', 'conclusion': 'success',
              'actor': {'login': 'rehearsal-fixture'}, 'run_started_at': '2026-12-01T00:00:10Z'}
    record.update(changes)
    return record


class FakeApi:
    def __init__(self, attempts=1, jobs=3, artifacts=2):
        self.calls = []
        self.responses = {BASE: attempt(attempts), f'{BASE}/approvals': []}
        for n in range(1, attempts + 1):
            self.responses[f'{BASE}/attempts/{n}'] = attempt(n, conclusion='failure' if n < attempts else 'success')
        self.jobs = [{'id': i, 'name': f'job {i}'} for i in range(jobs)]
        self.artifacts = [{'id': i, 'name': f'artifact {i}'} for i in range(artifacts)]

    def __call__(self, path):
        self.calls.append(path)
        if '?' in path:
            endpoint, query = path.split('?')
            page = int(query.rsplit('=', 1)[1])
            key = 'jobs' if endpoint.endswith('/jobs') else 'artifacts'
            items = getattr(self, key)
            return {'total_count': len(items), key: items[(page - 1) * 100:page * 100]}
        if path not in self.responses:
            raise collector.CollectionError(f'GET {path} failed: HTTP 404')
        return self.responses[path]


class CollectTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / 'provenance'

    def test_every_attempt_job_and_artifact_is_kept(self):
        api = FakeApi(attempts=2, jobs=230, artifacts=3)
        record = collector.collect('20', REPO, api, now='2026-12-07T00:00:00Z')
        self.assertEqual(['1', '2'], sorted(record['attempts']))
        self.assertEqual('failure', record['attempts']['1']['conclusion'])
        self.assertEqual(230, len(record['jobs']['1']))
        self.assertEqual(3, len(record['artifacts']))
        self.assertEqual([], record['approvals'])
        self.assertIn(f'{BASE}/attempts/2/jobs?per_page=100&page=3', api.calls)

    def test_written_record_satisfies_check_runs_after_expiry(self):
        record = collector.collect('20', REPO, FakeApi(), now='2026-12-07T00:00:00Z')
        collector.write(record, self.folder)
        manifest = {'edition': {
            'protocol': {'registration': {'commit': SOURCE, 'run_id': '20'}},
            'runs': [{'run_id': '20', 'attempt': 1, 'source_commit': SOURCE, 'event': 'push',
                      'conclusion': 'success', 'actor': 'rehearsal-fixture', 'started_at': '2026-12-01T00:00:10Z'}]}}
        log = []
        release.check_runs(manifest, REPO, lambda path: None, self.folder, log=log.append)
        self.assertEqual(['run 20: committed record provenance/runs/20.json'], log)

    def test_an_existing_record_is_never_overwritten(self):
        record = collector.collect('20', REPO, FakeApi(), now='2026-12-07T00:00:00Z')
        collector.write(record, self.folder)
        with self.assertRaisesRegex(collector.CollectionError, 'never overwritten'):
            collector.write(record, self.folder)

    def test_output_is_stable(self):
        first = collector.collect('20', REPO, FakeApi(), now='2026-12-07T00:00:00Z')
        second = collector.collect('20', REPO, FakeApi(), now='2026-12-07T00:00:00Z')
        self.assertEqual(json.dumps(first, sort_keys=True), json.dumps(second, sort_keys=True))

    def test_bad_input_and_missing_run_are_refused(self):
        with self.assertRaises(collector.CollectionError):
            collector.collect('20; rm', REPO, FakeApi())
        with self.assertRaises(collector.CollectionError):
            collector.collect('20', 'not a repo', FakeApi())
        with self.assertRaisesRegex(collector.CollectionError, '404'):
            collector.collect('21', REPO, FakeApi())

    def test_command_reports_and_exits_non_zero_on_failure(self):
        self.assertEqual(0, collector.main(['20', '--repository', REPO, '--out', str(self.folder)], fetch=FakeApi()))
        self.assertTrue((self.folder / 'runs/20.json').is_file())
        self.assertEqual(1, collector.main(['20', '--repository', REPO, '--out', str(self.folder)], fetch=FakeApi()))


if __name__ == '__main__':
    unittest.main()
