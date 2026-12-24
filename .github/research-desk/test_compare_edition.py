"""Offline checks for compare_edition.py. Uses synthetic records only."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_edition as tool  # noqa: E402


class Comparison(unittest.TestCase):
    def setUp(self):
        self.pinned = dict(path='/methodology/editions/demo/v1.0/edition.json',
                           status='rehearsal', release_tag=None, published_at=None,
                           package='/methodology/evidence/' + 'a' * 40,
                           edition_digest='b' * 64, result_sha256='c' * 64)
        self.editions = {'demo': dict(self.pinned, version='1.0', versions={'1.0': self.pinned})}
        self.current = dict(package='/methodology/evidence/' + 'd' * 40,
                            result_sha256='c' * 64, run_id='123', source_commit='d' * 40)
        self.evidence = {'demo': self.current}

    def compare(self):
        return tool.compare('demo', '1.0', self.editions, self.evidence)

    def test_same_result_different_packages(self):
        report = self.compare()
        self.assertFalse(report['same_package'])
        self.assertTrue(report['same_result_digest'])
        self.assertEqual(report['edition']['indexed_status'], 'rehearsal')
        self.assertEqual(report['edition']['source_commit'], 'a' * 40)
        self.assertEqual(report['current_evidence']['run_id'], '123')

    def test_historical_version_and_changed_result(self):
        self.editions['demo'].update(version='2.0', status='released')
        self.current['result_sha256'] = 'e' * 64
        report = self.compare()
        self.assertEqual(report['edition']['indexed_status'], 'rehearsal')
        self.assertFalse(report['same_result_digest'])

    def test_same_package_requires_same_result(self):
        self.current.update(package=self.pinned['package'], source_commit='a' * 40)
        self.assertTrue(self.compare()['same_package'])
        self.current['result_sha256'] = 'f' * 64
        with self.assertRaises(ValueError):
            self.compare()

    def test_release_metadata(self):
        self.pinned.update(release_tag='edition/demo/v1.0', published_at='2026-01-01T00:00:00Z')
        with self.assertRaises(ValueError):
            self.compare()
        for status in ('released', 'superseded', 'withdrawn'):
            self.pinned['status'] = self.editions['demo']['status'] = status
            self.assertEqual(self.compare()['edition']['indexed_status'], status)
        self.pinned['release_tag'] = 'edition-12'
        with self.assertRaises(ValueError):
            self.compare()

    def test_bad_inputs(self):
        for changes in ({'run_id': ''}, {'package': '../../private'}, {'source_commit': 'e' * 40},
                        {'result_sha256': 'x' * 64}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                tool.compare('demo', '1.0', self.editions, {'demo': dict(self.current, **changes)})
        for slug, version in (('../demo', '1.0'), ('demo', '../1.0'), ('demo', '2.0')):
            with self.assertRaises((KeyError, ValueError)):
                tool.compare(slug, version, self.editions, self.evidence)
        self.editions['demo']['status'] = 'released'
        with self.assertRaises(ValueError):
            self.compare()

    def test_cli_replay_and_missing_or_ambiguous_inputs(self):
        def run():
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = tool.main(['demo', '1.0'], root)
            return code, out.getvalue()

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / '_data'
            data.mkdir()
            (data / 'research_editions.json').write_text(json.dumps(self.editions))
            path = data / 'experiment_evidence.json'
            self.assertEqual(run()[0], 1)
            path.write_text(json.dumps(self.evidence))
            before = {p.name: p.read_bytes() for p in data.iterdir()}
            first = run()
            self.assertEqual(first[0], 0)
            self.assertEqual(first, run())
            self.assertEqual(before, {p.name: p.read_bytes() for p in data.iterdir()})
            bad = copy.deepcopy(self.evidence)
            del bad['demo']['run_id']
            for raw in ('{', '[]', '{"demo": {}, "demo": {}}', json.dumps(bad)):
                path.write_text(raw)
                code, result = run()
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(result)['status'], 'NO_DECISION')


if __name__ == '__main__':
    unittest.main()
