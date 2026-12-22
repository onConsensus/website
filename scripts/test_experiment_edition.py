"""Tests for scripts/experiment_edition.py (A11b, #126).

Each test builds the toy rehearsal study of tests/_research_editions/release/ as a throwaway git repository
(Session 03's B8 fixture, not research), archives its evidence package with the real archiver, saves a
synthetic Actions record for its run, and builds the edition with `build`. Every rule of `verify` has a
failing case here.
"""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import experiment_edition as tool  # noqa: E402
import edition_gate  # noqa: E402

spec = importlib.util.spec_from_file_location('build_fixture', ROOT / 'tests/_research_editions/release/build_fixture.py')
fixture_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fixture_module)

STUDY, VERSION = fixture_module.STUDY, fixture_module.VERSION
FOLDER = fixture_module.FOLDER
MANIFEST = f'{FOLDER}/edition.json'
PROTOCOL = f'methodology/{STUDY}/protocol/v1.json'


def sha256(raw):
    return hashlib.sha256(raw if isinstance(raw, bytes) else raw.encode()).hexdigest()


class EditionFixture(fixture_module.FixtureRepository):
    """The B8 fixture with its result committed at registration and an optional protocol change."""

    def __init__(self, directory, protocol_changes=None):
        self.protocol_changes = protocol_changes or {}
        self.first = True
        super().__init__(directory)

    def commit(self, message):
        if self.first:
            self.first = False
            path = self.root / PROTOCOL
            protocol = json.loads(path.read_text())
            protocol.update(self.protocol_changes)
            path.write_text(json.dumps(protocol, indent=2) + '\n')
            output = subprocess.check_output([sys.executable, '-I', f'methodology/{STUDY}/experiment.py'], cwd=self.root)
            self.write(f'methodology/{STUDY}/result.json', output)
        return super().commit(message)

    def provenance(self, attempts=1):
        record = {'schema_version': 1, 'repository': 'fixture/repository', 'run_id': '1',
                  'collected_at': '2026-12-01T00:05:00Z',
                  'run': {'id': 1, 'run_attempt': attempts, 'head_sha': self.source, 'event': 'push',
                          'conclusion': 'success'},
                  'attempts': {str(n): {'id': 1, 'run_attempt': n, 'head_sha': self.source, 'event': 'push',
                                        'conclusion': 'success' if n == attempts else 'failure',
                                        'actor': {'login': 'rehearsal-fixture'},
                                        'run_started_at': f'2026-12-01T00:00:1{n}Z',
                                        'updated_at': f'2026-12-01T00:00:2{n}Z'} for n in range(1, attempts + 1)},
                  'jobs': {str(n): [{'name': 'reproduce', 'labels': ['ubuntu-24.04']}] for n in range(1, attempts + 1)},
                  'artifacts': [], 'approvals': []}
        self.write(f'{FOLDER}/provenance/runs/1.json', fixture_module.release.pretty(record))


class FigureFixture(EditionFixture):
    """The fixture with a bound table and a figure whose asset is a real images/experiments/ file."""
    ASSET = 'images/experiments/fixture-chart.svg'

    def commit(self, message):
        if self.first:
            claims = self.root / f'methodology/{STUDY}/claims.json'
            spec = json.loads(claims.read_text())
            spec['tables'] = {'t': {'header': ['Cases ready'], 'rows': [[{'claim': 'ready'}]]}}
            spec['figures'] = {'chart': {'data_table': 't', 'asset': self.ASSET}}
            claims.write_text(json.dumps(spec, indent=2) + '\n')
            article = self.root / '_drafts' / f'{STUDY}.md'
            article.write_text(article.read_text() + '\n| Cases ready |\n| --- |\n| 4 of 5 fixture cases |\n'
                               '{: data-result-table="fixture:t"}\n')
            self.write(self.ASSET, '<svg xmlns="http://www.w3.org/2000/svg"><title>chart</title></svg>\n')
        return super().commit(message)


class CountsFixture(EditionFixture):
    """The fixture whose result also reports per-cell trial counts: 5 planned cases, 1 of them censored."""

    def commit(self, message):
        if self.first:
            script = self.root / f'methodology/{STUDY}/experiment.py'
            script.write_text(script.read_text().replace(
                "'ready_cases': ready}",
                "'ready_cases': ready, 'cells': {'a': {'completed': 3, 'censored': 0, 'trials': 3}, "
                "'b': {'completed': 1, 'censored': 1, 'trials': 2}}}"))
        return super().commit(message)


class EditionTestCase(unittest.TestCase):
    PROTOCOL_CHANGES = None
    REHEARSAL = True
    FIXTURE = EditionFixture

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.fixture = self.FIXTURE(Path(self.temporary.name) / 'repo', self.PROTOCOL_CHANGES)
        self.root = self.fixture.root
        self.fixture.provenance()
        self.manifest = tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=self.REHEARSAL)
        self.save(self.manifest)
        self.fixture.commit('edition: built by experiment_edition.py')

    def save(self, manifest, digest=True):
        if digest:
            manifest['edition_digest'] = tool.edition_digest(manifest)
        (self.root / MANIFEST).write_bytes(tool.pretty(manifest))
        tool.write_index(self.root)

    def mutate(self, change, digest=True):
        manifest = copy.deepcopy(self.manifest)
        change(manifest)
        self.save(manifest, digest)
        return manifest

    def problems(self):
        return tool.verify(self.root, MANIFEST)

    def fails(self, pattern):
        problems, _ = self.problems()
        self.assertTrue(problems, f'expected a problem matching {pattern!r}')
        self.assertRegex('\n'.join(problems), pattern)

    def passes(self):
        problems, warnings = self.problems()
        self.assertEqual([], problems)
        return warnings

    def section(self, digest=None, **changes):
        digest = digest or self.manifest['edition_digest']
        section = {
            'tag': f'edition/{STUDY}/v{VERSION}',
            'asset': {'name': f'{STUDY}-v{VERSION}-edition.tar', 'sha256': 'a' * 64, 'bytes': 10},
            'machine_replay': {'run_id': '7', 'attempt': 1, 'matched': True, 'at': '2026-12-02T00:00:00Z'},
            'methods_review': {'reviewer': 'second-editor', 'decision': 'accept', 'edition_digest': digest,
                               'replay_evidence': 'replay-receipt.json', 'at': '2026-12-02T00:00:00Z',
                               'consent_to_credit': False},
            'editorial_approval': {'authors': ['rehearsal-fixture'], 'approver': 'editor', 'decision': 'approve',
                                   'edition_digest': digest, 'deployment_id': None, 'at': '2026-12-03T00:00:00Z'},
            'data_license': 'CC0-1.0', 'published_at': '2026-12-04T00:00:00Z', 'superseded_by': None}
        for key, value in changes.items():
            section[key] = value
        return section

    def record(self, section):
        folder = Path(self.temporary.name) / 'record'
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir()
        sums = f'{section["asset"]["sha256"]}  {section["asset"]["name"]}\n'
        (folder / 'SHA256SUMS').write_text(sums)
        (folder / 'approval.json').write_text(json.dumps(
            {'schema_version': 1, 'tag': section['tag'], 'edition_digest': section['editorial_approval']['edition_digest'],
             'sums_sha256': sha256(sums), 'approver': 'editor', 'authors': {'_drafts/x.md': 'rehearsal-fixture'}}))
        (folder / 'approval.sigstore.json').write_text('{"bundle": "fixture"}')
        (folder / 'release-section.json').write_text(json.dumps(section))
        return folder


class BuildAndDigestTests(EditionTestCase):
    def test_built_edition_verifies_and_is_derived(self):
        self.passes()
        edition = self.manifest['edition']
        self.assertEqual(self.fixture.source, edition['protocol']['registration']['commit'])
        self.assertEqual(self.fixture.archive, edition['source']['archive_commit'])
        self.assertEqual([('1', 1, 'primary', 'success', 'rehearsal-fixture')],
                         [(r['run_id'], r['attempt'], r['role'], r['conclusion'], r['actor']) for r in edition['runs']])
        self.assertEqual({'kind': 'github_hosted', 'runner': 'ubuntu-24.04'}, edition['runs'][0]['host'])
        self.assertEqual(('2026-12-01T00:00:11Z', '2026-12-01T00:00:21Z'),
                         (edition['dates']['run_started_at'], edition['dates']['run_completed_at']))
        self.assertEqual([{'claim': 'ready', 'field': 'reported.ready', 'expected': '4 of 5 fixture cases'}],
                         edition['article']['primary'])
        self.assertEqual((5, 5, 5), (edition['case_ledger']['planned'], edition['case_ledger']['completed'],
                                     edition['case_ledger']['result_denominator']))

    def test_build_is_byte_identical(self):
        again = tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True)
        self.assertEqual(tool.pretty(self.manifest), tool.pretty(again))

    def test_build_needs_the_committed_run_record(self):
        (self.root / FOLDER / 'provenance/runs/1.json').unlink()
        with self.assertRaisesRegex(tool.EditionError, 'collect_run_record.py 1'):
            tool.build(self.root, STUDY, VERSION, self.fixture.source)

    def test_earlier_attempts_are_listed(self):
        self.fixture.provenance(attempts=2)
        receipt_path = self.root / self.manifest['edition']['source']['package'] / 'receipt.json'
        receipt = json.loads(receipt_path.read_text())
        receipt['attempt'] = '2'
        with patch.object(tool, 'read_json', side_effect=lambda p: receipt if Path(p) == receipt_path
                          else json.loads(Path(p).read_text())):
            manifest = tool.build(self.root, STUDY, VERSION, self.fixture.source)
        self.assertEqual([(1, 'failed_attempt', 'failure'), (2, 'primary', 'success')],
                         [(r['attempt'], r['role'], r['conclusion']) for r in manifest['edition']['runs']])
        self.assertTrue(manifest['edition']['runs'][0]['note'])

    def test_release_section_leaves_the_digest_unchanged(self):
        released = {**self.manifest, 'release': self.section()}
        self.assertEqual(self.manifest['edition_digest'], tool.edition_digest(released))

    def test_canonical_vectors(self):
        # Hand-written RFC 8785 forms: sorted keys, no whitespace, UTF-8 kept, integers only.
        vectors = [
            ({'b': 2, 'a': [True, None, 'x']}, '{"a":[true,null,"x"],"b":2}'),
            ({'é': 'ö', 'z': {'y': -1, 'x': 0}}, '{"z":{"x":0,"y":-1},"é":"ö"}'),
            ({'s': 'line\nbreak "quoted" \\ tab\t', 'n': 1234567890}, '{"n":1234567890,"s":"line\\nbreak \\"quoted\\" \\\\ tab\\t"}'),
        ]
        for value, text in vectors:
            with self.subTest(text=text):
                self.assertEqual(text, fixture_module.release.canonical(value))
                self.assertEqual(sha256(text.encode('utf-8')), tool.edition_digest({'edition': value}))

    def test_digest_command(self):
        stored = self.manifest['edition_digest']
        self.assertEqual(0, tool.main(['--root', str(self.root), 'digest', MANIFEST, '--check']))
        self.mutate(lambda m: m.update(edition_digest='0' * 64), digest=False)
        self.assertEqual(1, tool.main(['--root', str(self.root), 'digest', MANIFEST, '--check']))
        self.assertNotEqual('0' * 64, stored)


class DispatchRunTests(EditionTestCase):
    """Registered dispatches (#130): grid and confirmation runs listed beside the primary run."""

    def dispatch_record(self, run_id, attempts=1):
        record = {'schema_version': 1, 'repository': 'fixture/repository', 'run_id': str(run_id),
                  'collected_at': '2026-12-01T01:05:00Z',
                  'run': {'id': run_id, 'run_attempt': attempts, 'head_sha': self.fixture.source,
                          'event': 'workflow_dispatch', 'conclusion': 'success'},
                  'attempts': {str(n): {'id': run_id, 'run_attempt': n, 'head_sha': self.fixture.source,
                                        'event': 'workflow_dispatch',
                                        'conclusion': 'success' if n == attempts else 'failure',
                                        'actor': {'login': 'rehearsal-fixture'},
                                        'run_started_at': f'2026-12-01T01:00:1{n}Z',
                                        'updated_at': f'2026-12-01T01:00:2{n}Z'} for n in range(1, attempts + 1)},
                  'jobs': {str(n): [{'name': 'plan', 'labels': ['ubuntu-24.04']}] for n in range(1, attempts + 1)},
                  'artifacts': [{'id': 90 + n, 'name': f'bounded-{run_id}-aggregate-{n}', 'size_in_bytes': 10 + n,
                                 'digest': f'sha256:{n:064x}', 'expires_at': '2026-12-15T00:00:00Z',
                                 'workflow_run': {'id': run_id}} for n in range(1, attempts + 1)],
                  'approvals': []}
        self.fixture.write(f'{FOLDER}/provenance/runs/{run_id}.json', fixture_module.release.pretty(record))

    def build_with(self, dispatches):
        return tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True, dispatches=dispatches)

    def test_grid_and_confirmation_runs_are_listed_and_verify(self):
        self.dispatch_record(11)
        self.dispatch_record(12, attempts=2)
        manifest = self.build_with([('grid', '11', 'grid rehearsal on the canonical block'),
                                    ('confirmation', '12', 'held-out confirmation')])
        runs = manifest['edition']['runs']
        self.assertEqual([('1', 1, 'primary'), ('11', 1, 'grid'), ('12', 1, 'confirmation'), ('12', 2, 'confirmation')],
                         [(r['run_id'], r['attempt'], r['role']) for r in runs])
        self.assertEqual(['bounded-12-aggregate-2'], [a['name'] for a in runs[3]['artifacts']])
        self.assertEqual(('failure', 'success'), (runs[2]['conclusion'], runs[3]['conclusion']))
        self.assertEqual('held-out confirmation', runs[2]['note'])
        # The primary run still dates the edition.
        self.assertEqual(manifest['edition']['dates']['run_started_at'], runs[0]['started_at'])
        self.manifest = manifest
        self.save(manifest)
        self.passes()

    def test_dispatch_needs_a_known_role_a_note_and_its_record(self):
        self.dispatch_record(11)
        with self.assertRaisesRegex(tool.EditionError, "dispatch role 'rehearsal' is not one of"):
            self.build_with([('rehearsal', '11', 'x')])
        with self.assertRaisesRegex(tool.EditionError, r'dispatch run 11 \(grid\) needs a note'):
            self.build_with([('grid', '11', '  ')])
        with self.assertRaisesRegex(tool.EditionError, 'collect_run_record.py 13'):
            self.build_with([('confirmation', '13', 'x')])
        with self.assertRaisesRegex(tool.EditionError, 'is not a GitHub Actions run id'):
            self.build_with([('grid', 'run-11', 'x')])

    def test_a_dispatch_run_without_a_note_fails_verify(self):
        self.dispatch_record(11)
        manifest = self.build_with([('grid', '11', 'grid rehearsal')])
        self.manifest = manifest
        self.mutate(lambda m: m['edition']['runs'][1].update(note=''))
        self.fails(r'rule 1: .*runs|rule 8: run 11 attempt 1 \(grid\) needs a note')

    def test_a_hand_edited_dispatch_entry_fails_verify(self):
        self.dispatch_record(11)
        self.manifest = self.build_with([('grid', '11', 'grid rehearsal')])
        self.save(self.manifest)
        self.passes()
        self.mutate(lambda m: m['edition']['runs'][1]['artifacts'][0].update(zip_sha256='f' * 64))
        self.fails(r'rule 8: the grid entries of run 11 differ from what its committed Actions record gives')
        self.mutate(lambda m: m['edition']['runs'][1].update(source_commit='0' * 40))
        self.fails(r'rule 8: the grid entries of run 11 differ')

    def test_a_dispatch_without_its_record_fails_verify(self):
        self.dispatch_record(11)
        self.manifest = self.build_with([('grid', '11', 'grid rehearsal')])
        self.save(self.manifest)
        (self.root / FOLDER / 'provenance/runs/11.json').unlink()
        self.fails(r'rule 8: grid run 11 has no committed Actions record')

    def test_a_malformed_attempt_key_is_a_rule_8_problem(self):
        self.dispatch_record(11)
        self.manifest = self.build_with([('grid', '11', 'grid rehearsal')])
        self.save(self.manifest)
        path = self.root / FOLDER / 'provenance/runs/11.json'
        record = json.loads(path.read_text())
        record['attempts']['one'] = record['attempts'].pop('1')
        path.write_text(json.dumps(record))
        self.fails(r"rule 8: grid run 11: .*attempt key\(s\) \['one'\] that are not attempt numbers")

    def test_the_same_attempt_cannot_be_listed_twice(self):
        primary = self.manifest['edition']['runs'][0]
        self.mutate(lambda m: m['edition']['runs'].append({**primary, 'role': 'grid', 'note': 'x'}))
        self.fails(r'rule 8: run 1 attempt 1 is listed more than once \(grid, primary\)')
        self.dispatch_record(12)
        manifest = self.build_with([('grid', '12', 'g'), ('confirmation', '12', 'c')])
        self.manifest = manifest
        self.save(manifest)
        self.fails(r'rule 8: run 12 attempt 1 is listed more than once \(confirmation, grid\)')

    def ledger(self, run_ids):
        path = 'methodology/fixture-ledger.jsonl'
        rows = [{'case_id': c, 'status': 'completed', 'run_id': r} for c, r in zip('ABCDE', run_ids)]
        self.fixture.write(path, ''.join(json.dumps(r) + '\n' for r in rows))
        return path

    def build_ledger(self, ledger, dispatches):
        manifest = tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True, case_ledger=ledger,
                              dispatches=dispatches)
        self.manifest = manifest
        self.save(manifest)
        return manifest

    def test_a_confirmation_run_must_be_the_pinned_ledgers_run(self):
        ledger = self.ledger(['12'] * 5)
        for run_id in ('12', '13', '77'):
            self.dispatch_record(run_id)
        self.build_ledger(ledger, [('confirmation', '12', 'held-out confirmation')])
        self.passes()
        self.build_ledger(ledger, [('confirmation', '13', 'held-out confirmation')])
        self.fails(r'rule 8: the confirmation runs \(13\) are not the runs of the pinned case ledger '
                   r'methodology/fixture-ledger.jsonl \(12\)')

    def test_the_ledger_run_cannot_hide_under_another_role(self):
        ledger = self.ledger(['12'] * 5)
        for run_id in ('12', '13'):
            self.dispatch_record(run_id)
        self.build_ledger(ledger, [('grid', '12', 'g')])
        self.fails(r'rule 8: run 12 of the pinned case ledger is listed as grid, not confirmation')
        self.build_ledger(ledger, [('grid', '13', 'g'), ('grid', '12', 'g')])
        self.fails(r'rule 8: run 12 of the pinned case ledger is listed as grid')

    def test_a_mixed_ledger_needs_every_run_as_a_confirmation(self):
        ledger = self.ledger(['12'] * 4 + ['77'])
        for run_id in ('12', '77'):
            self.dispatch_record(run_id)
        self.build_ledger(ledger, [('confirmation', '77', 'c')])
        self.fails(r'rule 8: the confirmation runs \(77\) are not the runs of the pinned case ledger .* \(12, 77\)')
        self.build_ledger(ledger, [('confirmation', '12', 'c'), ('confirmation', '77', 'c')])
        self.passes()

    def test_a_ledger_run_without_any_confirmation_entry_only_warns(self):
        ledger = self.ledger(['12'] * 5)
        self.build_ledger(ledger, [])
        warnings = self.passes()
        self.assertTrue(any('names run(s) 12, but runs[] has no confirmation entry' in w for w in warnings), warnings)

    def test_a_tampered_ledger_is_reported_not_raised(self):
        ledger = self.ledger(['12'] * 5)
        self.dispatch_record(12)
        self.build_ledger(ledger, [('confirmation', '12', 'c')])
        path = self.root / ledger
        clean = path.read_text()
        for tampered, pattern in (('garbage\n', 'rule 6: the case ledger file is absent or differs'),
                                  ('[1, 2]\n', 'rule 6: the case ledger file is absent or differs')):
            with self.subTest(tampered=tampered):
                path.write_text(clean + tampered)
                self.fails(pattern)
        # The same rows with the digest updated: still a clean report, never an exception.
        for tampered, pattern in (('garbage\n', r'rule 6: .*not JSON'),
                                  ('[1, 2]\n', r'rule (6|8): .*not JSON objects')):
            with self.subTest(tampered=tampered, digest='updated'):
                path.write_text(clean + tampered)
                self.mutate(lambda m: m['edition']['case_ledger'].update(sha256=sha256(path.read_text())))
                self.fails(pattern)

    def test_a_ledger_run_missing_from_confirmation_fails_once_any_dispatch_is_listed(self):
        ledger = self.ledger(['12'] * 5)
        for run_id in ('12', '13'):
            self.dispatch_record(run_id)
        self.build_ledger(ledger, [('grid', '13', 'g')])
        self.fails(r'rule 8: the pinned case ledger .* names run\(s\) 12, but runs\[\] has no confirmation entry')

    def test_ledger_run_ids_must_be_actions_run_ids(self):
        for value in ('012', ' 12', 12.0, [12], '+12', True):
            with self.subTest(value=value):
                path = 'methodology/fixture-ledger.jsonl'
                rows = [{'case_id': c, 'status': 'completed', 'run_id': value} for c in 'ABCDE']
                self.fixture.write(path, ''.join(json.dumps(r) + '\n' for r in rows))
                self.dispatch_record(12)
                self.build_ledger(path, [('grid', '12', 'g')])
                self.fails(r'rule 8: methodology/fixture-ledger.jsonl: row\(s\) \[1, 2, 3, 4, 5\] have a run_id that is '
                           r'not a GitHub Actions run id')
        ledger = self.ledger([12] * 5)  # an integer run id is accepted
        self.build_ledger(ledger, [('confirmation', '12', 'c')])
        self.passes()

    def test_a_record_must_be_the_record_of_its_run(self):
        self.dispatch_record(13)
        source = self.root / FOLDER / 'provenance/runs/13.json'
        (self.root / FOLDER / 'provenance/runs/12.json').write_text(source.read_text())
        with self.assertRaisesRegex(tool.EditionError, "is the record of run '13', not run 12"):
            self.build_with([('grid', '12', 'g')])
        record = json.loads(source.read_text())
        record['run_id'] = '12'
        (self.root / FOLDER / 'provenance/runs/12.json').write_text(json.dumps(record))
        with self.assertRaisesRegex(tool.EditionError, 'attempt 1 is of run 13, not run 12'):
            self.build_with([('grid', '12', 'g')])

    def test_artifacts_of_another_or_no_run_are_not_listed(self):
        self.dispatch_record(11)
        path = self.root / FOLDER / 'provenance/runs/11.json'
        record = json.loads(path.read_text())
        record['artifacts'] += [{**record['artifacts'][0], 'id': 70, 'workflow_run': None},
                                {**record['artifacts'][0], 'id': 71, 'workflow_run': {'id': 13}}]
        path.write_text(json.dumps(record))
        [entry] = self.build_with([('grid', '11', 'g')])['edition']['runs'][1:]
        self.assertEqual([91], [a['id'] for a in entry['artifacts']])

    def test_malformed_dispatch_records_are_rule_8_problems_not_tracebacks(self):
        self.dispatch_record(11)
        self.manifest = self.build_with([('grid', '11', 'grid rehearsal')])
        self.save(self.manifest)
        path = self.root / FOLDER / 'provenance/runs/11.json'
        good = json.loads(path.read_text())
        def attempts(value):
            return {**good, 'attempts': value}
        for label, text in (
                ('key 01', json.dumps(attempts({'01': good['attempts']['1']}))),
                ('key space', json.dumps(attempts({' 1': good['attempts']['1']}))),
                ('key plus', json.dumps(attempts({'+1': good['attempts']['1']}))),
                ('attempts list', json.dumps(attempts([good['attempts']['1']]))),
                ('attempt string', json.dumps(attempts({'1': 'x'}))),
                ('record list', json.dumps([good])),
                ('invalid json', '{not json'),
                ('artifact without name', json.dumps({**good, 'artifacts': [
                    {k: v for k, v in good['artifacts'][0].items() if k != 'name'}]}))):
            with self.subTest(label):
                path.write_text(text)
                self.fails(r'rule 8: grid run 11: ')

    def test_build_reads_dispatch_records_only_from_the_editions_own_folder(self):
        elsewhere = Path(self.temporary.name) / 'elsewhere'
        (elsewhere / 'runs').mkdir(parents=True)
        shutil.copy(self.root / FOLDER / 'provenance/runs/1.json', elsewhere / 'runs/1.json')
        with self.assertRaisesRegex(tool.EditionError, "--dispatch reads Actions records from the edition's own"):
            tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True, provenance=elsewhere,
                       dispatches=[('grid', '11', 'g')])

    def test_the_primary_record_must_be_the_record_of_its_run(self):
        path = self.root / FOLDER / 'provenance/runs/1.json'
        record = json.loads(path.read_text())
        record['run_id'] = '2'
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(tool.EditionError, "is the record of run '2', not run 1"):
            tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True)

    def test_run_id_zero_is_not_a_run_id(self):
        with self.assertRaisesRegex(tool.EditionError, "dispatch run id '0' is not a GitHub Actions run id"):
            self.build_with([('grid', '0', 'g')])
        self.mutate(lambda m: m['edition']['runs'][0].update(run_id='0'))
        self.fails(r'rule 1: ')

    def test_the_primary_record_is_checked_like_a_dispatch_record(self):
        path = self.root / FOLDER / 'provenance/runs/1.json'
        good = json.loads(path.read_text())
        def build():
            return tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True)
        record = copy.deepcopy(good)
        record['attempts']['1']['id'] = 999
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(tool.EditionError, 'attempt 1 is of run 999, not run 1'):
            build()
        record = copy.deepcopy(good)
        record['artifacts'] = [{'id': 5, 'name': 'orphan-1', 'size_in_bytes': 1, 'digest': 'sha256:' + 'a' * 64,
                                'expires_at': '2026-12-15T00:00:00Z', 'workflow_run': None},
                               {'id': 6, 'name': 'foreign-1', 'size_in_bytes': 1, 'digest': 'sha256:' + 'b' * 64,
                                'expires_at': '2026-12-15T00:00:00Z', 'workflow_run': {'id': 2}},
                               {'id': 7, 'name': 'own-1', 'size_in_bytes': 1, 'digest': 'sha256:' + 'c' * 64,
                                'expires_at': '2026-12-15T00:00:00Z', 'workflow_run': {'id': 1}}]
        path.write_text(json.dumps(record))
        self.assertEqual([7], [a['id'] for a in build()['edition']['runs'][0]['artifacts']])
        for label, text in (('record list', json.dumps([good])),
                            ('attempt string', json.dumps({**good, 'attempts': {'1': 'x'}})),
                            ('attempts list', json.dumps({**good, 'attempts': [good['attempts']['1']]})),
                            ('invalid json', '{not json')):
            with self.subTest(label):
                path.write_text(text)
                with self.assertRaises(tool.EditionError):
                    build()

    def test_earlier_primary_attempts_must_be_of_the_same_run(self):
        self.fixture.provenance(attempts=2)
        path = self.root / FOLDER / 'provenance/runs/1.json'
        record = json.loads(path.read_text())
        record['attempts']['1']['id'] = 999
        path.write_text(json.dumps(record))
        receipt_path = self.root / self.manifest['edition']['source']['package'] / 'receipt.json'
        receipt = json.loads(receipt_path.read_text())
        receipt['attempt'] = '2'
        with patch.object(tool, 'read_json', side_effect=lambda p: receipt if Path(p) == receipt_path
                          else json.loads(Path(p).read_text())):
            with self.assertRaisesRegex(tool.EditionError, 'attempt 1 is of run 999, not run 1'):
                tool.build(self.root, STUDY, VERSION, self.fixture.source)

    def test_the_release_gate_refuses_a_ledger_run_with_no_confirmation_entry(self):
        ledger = self.ledger(['12'] * 5)
        self.build_ledger(ledger, [])
        warnings = self.passes()  # a candidate: only a warning
        self.assertTrue(any('has no confirmation entry' in w for w in warnings), warnings)
        problems, _ = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertTrue(any('has no confirmation entry' in p for p in problems), problems)
        cli = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts/experiment_edition.py'), '--root', str(self.root),
                              'verify', MANIFEST, '--for-release'], capture_output=True, text=True)
        self.assertEqual(1, cli.returncode, cli.stdout + cli.stderr)
        self.assertIn('has no confirmation entry', cli.stdout + cli.stderr)

    def test_a_primary_attempt_without_an_id_is_refused(self):
        path = self.root / FOLDER / 'provenance/runs/1.json'
        record = json.loads(path.read_text())
        del record['attempts']['1']['id']
        path.write_text(json.dumps(record))
        with self.assertRaisesRegex(tool.EditionError, 'attempt 1 is of run None, not run 1'):
            tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True)

    def test_every_primary_attempt_key_and_id_is_checked(self):
        path = self.root / FOLDER / 'provenance/runs/1.json'
        good = json.loads(path.read_text())
        for label, attempts, pattern in (
                ('later foreign attempt', {**good['attempts'], '2': {**good['attempts']['1'], 'id': 999}},
                 'attempt 2 is of run 999, not run 1'),
                ('junk key', {**good['attempts'], 'junk': good['attempts']['1']},
                 r"attempt key\(s\) \['junk'\] that are not attempt numbers")):
            with self.subTest(label):
                path.write_text(json.dumps({**good, 'attempts': attempts}))
                with self.assertRaisesRegex(tool.EditionError, pattern):
                    tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True)

    def test_a_malformed_receipt_run_id_or_attempt_blames_the_receipt(self):
        receipt_path = self.root / self.manifest['edition']['source']['package'] / 'receipt.json'
        receipt = json.loads(receipt_path.read_text())
        for key, value in [('attempt', v) for v in ('x', None, 0, -1, '01')] + \
                          [('run_id', v) for v in ('x', None, 0, '01', -5, '1.0')]:
            with self.subTest(key=key, value=value):
                changed = {**receipt, key: value}
                with patch.object(tool, 'read_json', side_effect=lambda p: changed if Path(p) == receipt_path
                                  else json.loads(Path(p).read_text())):
                    with self.assertRaisesRegex(tool.EditionError, 'the package receipt names run .* which is not a '
                                                                   'run id and attempt number'):
                        tool.build(self.root, STUDY, VERSION, self.fixture.source)

    def test_the_committed_editions_still_verify(self):
        for manifest in sorted(ROOT.glob('methodology/editions/*/v*/edition.json')):
            with self.subTest(manifest.relative_to(ROOT).as_posix()):
                problems, _ = tool.verify(ROOT, manifest.relative_to(ROOT).as_posix())
                self.assertEqual([], problems)


class IndexTests(EditionTestCase):
    def test_index_is_derived_and_checked(self):
        index = json.loads((self.root / tool.INDEX).read_text())
        entry = index[STUDY]
        self.assertEqual(('1.0', '1.0', 'rehearsal', self.manifest['edition_digest']),
                         (entry['version'], entry['latest'], entry['status'], entry['edition_digest']))
        self.assertEqual(f'/{MANIFEST}', entry['versions']['1.0']['path'])
        self.assertEqual(0, tool.main(['--root', str(self.root), 'index', '--check']))
        (self.root / tool.INDEX).write_text('{}\n')
        self.assertEqual(1, tool.main(['--root', str(self.root), 'index', '--check']))

    def test_the_gate_lists_no_rehearsal(self):
        self.assertEqual([], edition_gate.released_editions(self.root / tool.INDEX))

    def test_repository_index_matches_the_manifests(self):
        self.assertEqual(tool.pretty(tool.build_index(ROOT)), (ROOT / tool.INDEX).read_bytes())


class VerifyRuleTests(EditionTestCase):
    def test_rule_1_digest_and_identity(self):
        self.mutate(lambda m: m.update(edition_digest='0' * 64), digest=False)
        self.fails('rule 1: edition_digest')
        self.mutate(lambda m: m['edition'].update(version='2.0'))
        self.fails('rule 1: names')

    def test_rule_1_schema(self):
        self.mutate(lambda m: m['edition'].update(runs=[{**m['edition']['runs'][0], 'attempt': 1.5}]))
        self.fails('rule 1: .*attempt')

    def test_rule_2_changed_or_deleted_protocol(self):
        path = self.root / PROTOCOL
        raw = path.read_bytes()
        path.write_bytes(raw.replace(b'"version": 1', b'"version": 1 '))
        self.fails('rule 2: protocol .* differs from protocol.sha256')
        path.unlink()
        self.fails('rule 2: protocol .* is absent')

    def test_rule_2_registration(self):
        self.mutate(lambda m: m['edition']['protocol']['registration'].update(committed_at='2026-11-30T00:00:00Z'))
        self.fails('rule 2: registration.committed_at')
        self.mutate(lambda m: m['edition']['protocol']['registration'].update(run_id='99'))
        self.fails('rule 2: the registration package was archived by run 1')
        self.mutate(lambda m: m['edition']['protocol']['registration'].update(commit=self.fixture.archive,
                                                                              package=f'methodology/evidence/{self.fixture.archive}'))
        self.fails('rule 2: no registration package')

    def test_rule_3_class_must_match(self):
        self.mutate(lambda m: m['edition'].update({'class': 'confirmatory'}))
        self.fails('rule 3: edition class confirmatory differs')

    def test_rule_4_package(self):
        self.mutate(lambda m: m['edition']['source'].update(package_manifest_sha256='0' * 64))
        self.fails('rule 4: .*package_manifest_sha256')
        self.mutate(lambda m: m['edition']['analysis'].update(controls_passed=0))
        self.fails('rule 4: analysis records')
        self.mutate(lambda m: m['edition']['runs'][0].update(attempt=2, note='x'))
        self.fails('rule 4: the package was archived by run 1 attempt 1')

    def test_rule_4_red_control(self):
        package = self.root / self.manifest['edition']['source']['package']
        receipt = json.loads((package / 'receipt.json').read_text())
        receipt['results'][0]['controls'][next(iter(receipt['results'][0]['controls']))] = False
        (package / 'receipt.json').write_text(json.dumps(receipt))
        self.fails('rule 4: ')

    def test_rule_5_stale_candidate_article_is_a_warning_until_release(self):
        article = self.root / '_drafts' / f'{STUDY}.md'
        article.write_bytes(article.read_bytes() + b'\n')
        warnings = self.passes()
        self.assertTrue(any(w.startswith('rule 5: stale: the current article') and 'rebuild the candidate' in w
                            for w in warnings), warnings)
        problems, _ = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertRegex('\n'.join(problems), 'rule 5: stale: the current article .*before release')
        checked = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts/experiment_edition.py'), '--root',
                                  str(self.root), 'verify', MANIFEST, '--for-release'], capture_output=True, text=True)
        self.assertEqual(1, checked.returncode, checked.stdout + checked.stderr)
        self.assertIn('rule 5: stale', checked.stdout + checked.stderr)

    def test_rule_5_stale_candidate_claims_is_a_warning_until_release(self):
        claims = self.root / 'methodology' / STUDY / 'claims.json'
        claims.write_bytes(claims.read_bytes() + b'\n')
        warnings = self.passes()
        self.assertTrue(any(f'methodology/{STUDY}/claims.json' in w and 'stale' in w for w in warnings), warnings)
        problems, _ = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertRegex('\n'.join(problems), f'rule 5: stale: methodology/{STUDY}/claims.json')

    def test_rule_5_primary_claim_must_match_the_package_receipt(self):
        self.mutate(lambda m: m['edition']['article']['primary'][0].update(expected='5 of 5 fixture cases'))
        self.fails('rule 5: primary claim ready')

    def test_rule_6_cases_and_denominator(self):
        self.mutate(lambda m: m['edition']['case_ledger'].update(completed=4, missing=1))
        self.fails('rule 6: 1 planned case')
        self.mutate(lambda m: m['edition']['case_ledger'].update(planned=6, completed=6))
        self.fails('rule 6: planned 6 differs from the protocol')
        self.mutate(lambda m: m['edition']['case_ledger'].update(result_denominator=4))
        self.fails('rule 6: the result denominator is 5')

    def test_rule_6_and_7_ledger_file(self):
        rows = [{'case_id': c, 'status': 'completed', 'exclusion': None} for c in 'ABCDD']
        (self.root / 'ledger.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        ledger = {'kind': 'file', 'path': 'ledger.jsonl', 'sha256': sha256((self.root / 'ledger.jsonl').read_bytes())}
        self.mutate(lambda m: m['edition']['case_ledger'].update(ledger))
        self.fails("rule 6: duplicate case_id \\['D'\\]")
        self.mutate(lambda m: m['edition']['case_ledger'].update(
            excluded=[{'case_id': 'E', 'protocol_exclusion': 'unlisted'}]))
        self.fails("rule 7: case E is excluded under 'unlisted'")

    def test_rule_8_runs(self):
        run = self.manifest['edition']['runs'][0]
        self.mutate(lambda m: m['edition'].update(runs=[run, {**run, 'attempt': 3, 'role': 'replication', 'note': 'x'}]))
        self.fails(r'rule 8: run 1 lists attempt\(s\) \[1, 3\]')
        self.mutate(lambda m: m['edition'].update(runs=[run, {**run, 'run_id': '2'}]))
        self.fails('rule 8: 2 primary runs')
        self.mutate(lambda m: m['edition'].update(runs=[run, {**run, 'run_id': '2', 'role': 'replication', 'note': ' '}]))
        self.fails('rule 8: run 2 attempt 1 .replication. needs a note')

    def test_a_hand_edit_of_any_derived_field_fails_with_a_recomputed_digest(self):
        def edit(path, value):
            def change(manifest):
                node = manifest['edition']
                for key in path[:-1]:
                    node = node[key]
                node[path[-1]] = value
            return change

        run = 'rule 8: the primary run entry .1. differs'
        for path, value, pattern in (
                (('article', 'primary'), [], 'rule 5: article.primary differs'),
                (('article', 'slug'), 'another-study', 'rule 5: article.slug differs'),
                (('article', 'bindings'), 99, 'rule 5: article.bindings differs'),
                (('analysis', 'scripts'), self.manifest['edition']['analysis']['scripts'] * 2,
                 'rule 4: analysis.scripts differs'),
                (('analysis', 'command'), 'python3 other.py', 'rule 4: analysis.command differs'),
                (('replay',), 'python3 other.py', 'rule 4: replay differs'),
                (('figures',), [{'name': 'f', 'path': None, 'sha256': None, 'data_table': 't'}], 'rule 5: figures differs'),
                (('dates', 'subject'), 'the year 2018', 'rule 2: dates.subject differs'),
                (('dates', 'run_started_at'), '2026-11-30T00:00:00Z', 'rule 8: dates.run_started_at'),
                (('dates', 'run_completed_at'), '2026-12-09T00:00:00Z', 'rule 8: dates.run_started_at or run_completed_at'),
                (('source', 'archive_commit'), 'f' * 40, 'rule 4: the package reached main at'),
                (('runs', 0, 'actor'), 'someone-else', run),
                (('runs', 0, 'conclusion'), 'failure', run),
                (('runs', 0, 'started_at'), '2026-11-30T00:00:00Z', run),
                (('runs', 0, 'workflow_sha'), 'f' * 40, run),
                (('runs', 0, 'artifacts'), [{'name': 'x', 'id': 5, 'zip_sha256': 'a' * 64, 'bytes': 1,
                                             'expires_at': '2026-12-15T00:00:00Z'}], run)):
            with self.subTest('.'.join(map(str, path))):
                self.mutate(edit(path, value))
                self.fails(pattern)
        self.save(self.manifest)
        self.passes()

    def test_the_signed_prose_count_comes_from_the_package_receipt(self):
        receipt = tool.read_json(self.root / self.manifest['edition']['source']['package'] / 'receipt.json')
        edition = copy.deepcopy(self.manifest['edition'])
        arguments = (self.root, edition, None, receipt, Path(MANIFEST).parent / 'provenance', False)
        self.assertEqual(([], []), tool.derived_rules(*arguments))  # an older receipt holds no count
        receipt['results'][0]['claims'] = {'unmarked_body_numerals': edition['article']['unmarked_body_numerals'] + 1}
        self.assertEqual(['rule 5: article.unmarked_body_numerals differs from what the package receipt gives'],
                         tool.derived_rules(*arguments)[0])

    def test_a_missing_primary_record_warns_and_refuses_a_release(self):
        (self.root / FOLDER / 'provenance/runs/1.json').unlink()
        self.assertTrue(any('the primary run has no committed Actions record' in w for w in self.passes()))
        problems, _ = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertTrue(any('the primary run has no committed Actions record' in p for p in problems), problems)

    def test_rule_9_minor_version_needs_supersedes(self):
        target = self.root / f'methodology/editions/{STUDY}/v1.1/edition.json'
        target.parent.mkdir(parents=True)
        manifest = copy.deepcopy(self.manifest)
        manifest['edition']['version'] = '1.1'
        manifest['edition_digest'] = tool.edition_digest(manifest)
        target.write_bytes(tool.pretty(manifest))
        problems, _ = tool.verify(self.root, target.relative_to(self.root).as_posix())
        self.assertIn('rule 9: minor version 1.1 needs supersedes', problems)
        manifest['edition']['supersedes'] = {'version': '1.0', 'edition_digest': '0' * 64, 'kind': 'correction',
                                             'notice': 'n'}
        manifest['edition_digest'] = tool.edition_digest(manifest)
        target.write_bytes(tool.pretty(manifest))
        problems, _ = tool.verify(self.root, target.relative_to(self.root).as_posix())
        self.assertTrue(any('supersedes names v1.0' in p for p in problems), problems)

    def test_rule_9_k9_rehearsal_never_has_a_release(self):
        self.mutate(lambda m: m.update(release=self.section()))
        self.fails(r'rule 9 \(K9\): a rehearsal edition')

    def test_a_release_section_must_record_the_cc0_data_licence(self):
        # Owner decision 12 (#123): edition.schema.json requires release.data_license, and only "CC0-1.0".
        section = self.section()
        del section['data_license']
        self.mutate(lambda m: m.update(release=section))
        self.fails(r"\$\.release: missing required key 'data_license'")
        self.mutate(lambda m: m.update(release=self.section(data_license='CC-BY-4.0')))
        self.fails(r'rule 1: .*\$\.release')  # the oneOf reports no matching branch


class MarkerFixture(EditionFixture):
    """The fixture whose pinned article still has a note in a comment and one in its prose."""

    def commit(self, message):
        if self.first:
            article = self.root / '_drafts' / f'{STUDY}.md'
            article.write_text(article.read_text() + '\n<!-- TO CHECK: the bound -->\n\nTO WRITE by the author.\n')
        return super().commit(message)


class DraftMarkerTests(EditionTestCase):
    FIXTURE = MarkerFixture

    def test_leftover_markers_warn_and_refuse_a_release(self):
        warnings = self.passes()
        self.assertRegex('\n'.join(warnings), r'rule 5: the pinned article still has draft markers \(line \d+: TO CHECK; '
                                              r'line \d+: TO WRITE\)')
        problems, warnings = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertRegex('\n'.join(problems), 'rule 5: the pinned article still has draft markers')
        self.assertNotIn('draft markers', '\n'.join(warnings))

    def test_only_capitalised_markers_count(self):
        self.assertEqual(['line 1: TO WRITE', 'line 2: TO RECORD', 'line 2: TO DRAW'],
                         tool.draft_markers('TO WRITE: x\n(TO RECORD) then TO DRAW'))
        self.assertEqual([], tool.draft_markers('to write a block, To check it, INTO WRITES, TO CHECKED'))


class ChangedPathTests(unittest.TestCase):
    def test_a_commit_lists_both_sides_of_a_move_and_plain_names(self):
        # Rule 3 compares these with the study folder; git's defaults hide a file moved out of it, or quote its name.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)

            def commit(message):
                for command in (['add', '-A'], ['commit', '--quiet', '-m', message]):
                    subprocess.run(['git', '-c', 'user.name=T', '-c', 'user.email=t@example.invalid', *command],
                                   cwd=root, check=True, capture_output=True)
                return tool.git(root, 'rev-parse', 'HEAD')

            subprocess.run(['git', 'init', '--quiet', str(root)], check=True)
            (root / 'methodology').mkdir()
            (root / 'methodology/notes.txt').write_text('the same text\n' * 20)
            (root / 'methodology/café.txt').write_text('1\n')
            self.assertEqual(['methodology/café.txt', 'methodology/notes.txt'], sorted(tool.changed_by(root, commit('a'))))
            (root / 'methodology/notes.txt').rename(root / 'notes.txt')
            (root / 'methodology/café.txt').write_text('2\n')
            self.assertEqual(['methodology/café.txt', 'methodology/notes.txt', 'notes.txt'],
                             sorted(tool.changed_by(root, commit('b'))))


class ConfirmatoryTests(EditionTestCase):
    PROTOCOL_CHANGES = {'class': 'confirmatory'}

    def setUp(self):
        oracle = json.loads((ROOT / 'tests/_research_editions/release/fixture' / PROTOCOL).read_text())['oracle']
        self.PROTOCOL_CHANGES = {**self.PROTOCOL_CHANGES,
                                 'oracle': {**oracle, 'independent_because': 'a fixture; not research'}}
        super().setUp()

    def test_confirmatory_protocol_committed_with_its_result_fails(self):
        problems, _ = self.problems()
        self.assertEqual([], [p for p in problems if not p.startswith('rule 3')], problems)
        joined = '\n'.join(problems)
        self.assertIn('the confirmatory registering commit also changes', joined)
        self.assertIn('confirmatory outputs already existed at registration', joined)
        self.assertIn('the registering commit must be an earlier ancestor of source.commit', joined)

    def test_confirmatory_run_before_registration_fails(self):
        self.mutate(lambda m: m['edition']['runs'][0].update(started_at='2026-11-30T00:00:00Z'))
        self.fails('rule 3: a run started before the confirmatory protocol was registered')


class SampledTests(EditionTestCase):
    PROTOCOL_CHANGES = {'seed_derivation': {'rule': 'seed = registration commit', 'depends_on': ['registration'],
                                            'shared_within_pair': True}}

    def setUp(self):
        inclusion = json.loads((ROOT / 'tests/_research_editions/release/fixture' / PROTOCOL).read_text())['inclusion']
        self.PROTOCOL_CHANGES = {**self.PROTOCOL_CHANGES, 'inclusion': {**inclusion, 'kind': 'sample'}}
        super().setUp()

    def test_k4_seed_commit_must_be_the_registration_commit(self):
        self.fails(r'rule 3 \(K4\): result.seed_commit None is not the registration commit')


class CaseCountsTests(EditionTestCase):
    """Opt-in enumerated-ledger counts (build --case-counts): recorded from the result, re-derived by rule 6."""
    FIXTURE = CountsFixture

    def counted(self, field='reported.cells'):
        manifest = tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True, case_counts_field=field)
        self.save(manifest)
        return manifest

    def test_without_the_option_the_ledger_is_unchanged(self):
        ledger = self.manifest['edition']['case_ledger']
        self.assertNotIn('counts_field', ledger)
        self.assertEqual((5, 0), (ledger['completed'], ledger['censored']))
        self.passes()

    def test_the_counts_come_from_the_result_and_verify(self):
        ledger = self.counted()['edition']['case_ledger']
        self.assertEqual(('enumerated', 5, 4, 1, 'reported.cells'),
                         (ledger['kind'], ledger['planned'], ledger['completed'], ledger['censored'],
                          ledger['counts_field']))
        self.passes()

    def test_a_ledger_that_misstates_the_censored_count_is_refused(self):
        manifest = self.counted()
        self.manifest = manifest
        self.mutate(lambda m: m['edition']['case_ledger'].update(completed=5, censored=0))
        self.fails(r'rule 6: case_ledger records completed 5 and censored 0; reported\.cells in the result gives 4 '
                   r'and 1')

    def test_a_censored_case_recorded_as_failed_is_refused(self):
        self.manifest = self.counted()
        self.mutate(lambda m: m['edition']['case_ledger'].update(completed=4, censored=0, failed=1))
        self.fails(r'rule 6: case_ledger records completed 4 and censored 0; reported\.cells in the result gives 4 '
                   r'and 1')

    def test_a_misstated_completed_count_is_refused(self):
        self.manifest = self.counted()
        self.mutate(lambda m: m['edition']['case_ledger'].update(completed=3, censored=1, failed=1))
        self.fails(r'rule 6: case_ledger records completed 3 and censored 1; reported\.cells in the result gives 4 '
                   r'and 1')

    def test_every_lookup_error_is_an_edition_error(self):
        result = {'cases': [{'completed': 1}], 'flag': True}
        for field, kind in (('cases.99', 'IndexError'), ('cases.x', 'ValueError'), ('nope', 'KeyError'),
                            ('flag.x', 'TypeError')):
            with self.subTest(field=field), self.assertRaisesRegex(
                    tool.EditionError, f'case counts field {field} is not in the result \\({kind}'):
                tool.case_counts(result, field, 1)

    def test_a_field_missing_from_the_result_is_an_edition_error(self):
        for field in ('reported.nope', 'reported.ready.0', 'checks.five_cases.x'):
            with self.subTest(field=field), self.assertRaisesRegex(tool.EditionError, f'case counts field {field} '
                                                                   'is not in the result'):
                self.counted(field)
        command = ['--root', str(self.root), 'build', '--study', STUDY, '--version', VERSION, '--source',
                   self.fixture.source, '--rehearsal', '--case-counts', 'reported.ready.0']
        with patch('sys.stderr'):
            self.assertEqual(1, tool.main(command))

    def test_counts_field_on_a_file_ledger_is_named_as_such(self):
        self.manifest = self.counted()
        self.mutate(lambda m: m['edition']['case_ledger'].update(kind='file', path='x.jsonl', sha256='0' * 64))
        self.fails(r'rule 6: case_ledger.counts_field is for an enumerated ledger; this one is file')

    def test_counts_from_another_population_are_refused_at_build(self):
        with self.assertRaisesRegex(tool.EditionError, r'reported\.cells sums to 5 trials'):
            tool.case_counts({'reported': {'cells': {'a': {'completed': 5, 'censored': 0, 'trials': 5}}}},
                             'reported.cells', 6)
        with self.assertRaisesRegex(tool.EditionError, r'completed 2 \+ censored 0 is not trials 3'):
            tool.case_counts({'reported': {'cells': {'a': {'completed': 2, 'censored': 0, 'trials': 3}}}},
                             'reported.cells', 3)
        with self.assertRaisesRegex(tool.EditionError, 'needs non-negative integer'):
            tool.case_counts({'reported': {'cells': {'a': {'completed': 4, 'censored': -1, 'trials': 3}}}},
                             'reported.cells', 3)
        with self.assertRaisesRegex(tool.EditionError, 'is not a non-empty mapping'):
            self.counted('reported.ready')

    def test_the_option_cannot_be_combined_with_a_ledger_file(self):
        with self.assertRaisesRegex(tool.EditionError, 'cannot be combined with --case-ledger'):
            tool.build(self.root, STUDY, VERSION, self.fixture.source, rehearsal=True, case_ledger='x.jsonl',
                       case_counts_field='reported.cells')

    def test_the_command_line_builds_and_verifies(self):
        command = ['--root', str(self.root)]
        self.assertEqual(0, tool.main([*command, 'build', '--study', STUDY, '--version', VERSION, '--source',
                                       self.fixture.source, '--rehearsal', '--case-counts', 'reported.cells']))
        self.assertEqual(1, tool.read_json(self.root / MANIFEST)['edition']['case_ledger']['censored'])
        self.assertEqual(0, tool.main([*command, 'verify', MANIFEST, '--for-release']))
        manifest = tool.read_json(self.root / MANIFEST)
        manifest['edition']['case_ledger']['censored'] = 0
        manifest['edition']['case_ledger']['completed'] = 5
        self.save(manifest)
        self.assertEqual(1, tool.main([*command, 'verify', MANIFEST, '--for-release']))


class ReleasedTests(EditionTestCase):
    REHEARSAL = False

    def test_a_released_edition_is_not_checked_for_draft_markers(self):
        self.release_with()
        with patch.object(tool, 'draft_markers', return_value=['line 1: TO WRITE']):
            for strict in (False, True):
                problems, warnings = tool.verify(self.root, MANIFEST, for_release=strict)
                self.assertNotIn('draft markers', '\n'.join(problems + warnings))

    def test_release_command_writes_the_section_and_copies_the_record(self):
        record = self.record(self.section())
        self.assertEqual(0, tool.main(['--root', str(self.root), 'release', MANIFEST, '--record', str(record)]))
        manifest = json.loads((self.root / MANIFEST).read_text())
        self.assertEqual(self.manifest['edition'], manifest['edition'])
        self.assertEqual(self.manifest['edition_digest'], manifest['edition_digest'])
        for name in tool.RECORD_FILES:
            self.assertEqual((record / name).read_bytes(), (self.root / FOLDER / 'release' / name).read_bytes())
        index = json.loads((self.root / tool.INDEX).read_text())
        self.assertEqual('released', index[STUDY]['status'])
        self.assertEqual([STUDY], [e['study'] for e in edition_gate.released_editions(self.root / tool.INDEX)])
        self.manifest = manifest
        self.passes()
        other = self.section(published_at='2026-12-05T00:00:00Z')
        code = tool.main(['--root', str(self.root), 'release', MANIFEST, '--record', str(self.record(other))])
        self.assertEqual(1, code)

    def test_release_refuses_another_digest_and_unpublished(self):
        for section, pattern in ((self.section(digest='0' * 64), 'cites another edition_digest'),
                                 (self.section(published_at=None), 'published_at is null')):
            with self.subTest(pattern=pattern):
                with self.assertRaisesRegex(tool.EditionError, pattern):
                    tool.release(self.root, MANIFEST, self.record(section))
        self.assertIsNone(json.loads((self.root / MANIFEST).read_text())['release'])

    def test_release_refuses_a_rehearsal(self):
        self.mutate(lambda m: m['edition'].update(rehearsal=True))
        with self.assertRaisesRegex(tool.EditionError, 'rehearsal edition'):
            tool.release(self.root, MANIFEST, self.record(self.section(digest=tool.edition_digest(
                json.loads((self.root / MANIFEST).read_text())))))

    def release_with(self, **changes):
        self.mutate(lambda m: m.update(release=self.section(**changes)))

    def test_rule_9_release_section(self):
        approval = self.section()['editorial_approval']
        review = self.section()['methods_review']
        for changes, pattern in (
                ({'editorial_approval': {**approval, 'approver': 'rehearsal-fixture'}}, 'approver rehearsal-fixture is an author'),
                ({'methods_review': {**review, 'reviewer': 'rehearsal-fixture'}}, 'reviewer rehearsal-fixture is an author'),
                ({'methods_review': {**review, 'edition_digest': '0' * 64}}, 'release.methods_review cites'),
                ({'methods_review': {**review, 'decision': 'accept_with_limits'}}, 'accepts with limits but states none'),
                ({'methods_review': {**review, 'decision': 'reject'}}, 'records no acceptance and approval'),
                ({'published_at': '2026-12-02T00:00:00Z'}, 'published_at precedes the editorial approval'),
                ({'published_at': '2026-12-09T00:00:01Z'}, r'rule 9 \(slip\): .* more than 7 days')):
            with self.subTest(pattern=pattern):
                self.release_with(**changes)
                self.fails(pattern)
        self.release_with(published_at='2026-12-08T00:00:00Z')
        self.passes()
        self.release_with(methods_review={**review, 'decision': 'accept_with_limits', 'limits': ['tested sizes only']})
        self.passes()

    def people(self, owner='rehearsal-fixture', second_editors=()):
        self.fixture.write(tool.PEOPLE, json.dumps({'schema_version': 1, 'owner': owner,
                                                    'second_editors': list(second_editors),
                                                    'authors': {'rehearsal-fixture': 'rehearsal-fixture'}}))

    def own(self):
        """The owner (the fixture's author) approving and reviewing their own article, recorded plainly."""
        section = self.section()
        return ({**section['editorial_approval'], 'approver': 'rehearsal-fixture', 'independent': False,
                 'disclosure': tool.APPROVAL_DISCLOSURE},
                {**section['methods_review'], 'reviewer': 'rehearsal-fixture', 'independent': False,
                 'disclosure': tool.REVIEW_DISCLOSURE})

    def test_owner_may_approve_and_review_their_own_article_while_no_second_editor_exists(self):
        approval, review = self.own()
        for people in (True, False):  # with people.json, and with the record alone
            with self.subTest(people_json=people):
                if people:
                    self.people()
                else:
                    (self.root / tool.PEOPLE).unlink(missing_ok=True)
                self.release_with(editorial_approval=approval, methods_review=review)
                self.passes()
                self.release_with(editorial_approval=approval)
                self.passes()
                self.release_with(methods_review=review)
                self.passes()

    def test_an_author_decision_is_refused_in_every_other_case(self):
        approval, review = self.own()
        plain = self.section()
        bare_approval = {key: value for key, value in approval.items() if key not in ('independent', 'disclosure')}
        bare_review = {key: value for key, value in review.items() if key not in ('independent', 'disclosure')}
        cases = (
            ('approver not recorded plainly', {}, {'editorial_approval': bare_approval},
             'approver rehearsal-fixture is an author; only the owner'),
            ('reviewer not recorded plainly', {}, {'methods_review': bare_review},
             'reviewer rehearsal-fixture is an author; only the owner'),
            ('approval disclosure on the review', {},
             {'methods_review': {**review, 'disclosure': tool.APPROVAL_DISCLOSURE}},
             r'\$\.release\.methods_review\.disclosure: expected'),
            ('independent false without disclosure', {},
             {'editorial_approval': {**bare_approval, 'independent': False}}, 'only the owner'),
            ('author who is not the owner', {'owner': 'someone-else'}, {'editorial_approval': approval},
             'is an author and not the owner'),
            ('a second editor exists', {'second_editors': ['second-editor']}, {'methods_review': review},
             'names second editor'),
            ('disclosure without an author approver', {},
             {'editorial_approval': {**plain['editorial_approval'], 'independent': False,
                                     'disclosure': tool.APPROVAL_DISCLOSURE}},
             'approver editor is not an author'),
            ('independent false for an outside reviewer', {},
             {'methods_review': {**plain['methods_review'], 'independent': False}},
             'reviewer second-editor is not an author'))
        for name, people, changes, pattern in cases:
            with self.subTest(name):
                self.people(**people)
                self.release_with(**changes)
                self.fails(pattern)

    def test_a_past_owner_decision_survives_naming_a_second_editor(self):
        # verify reads people.json as it stood when release was first set on main.
        approval, review = self.own()
        self.people()
        self.release_with(editorial_approval=approval, methods_review=review)
        self.fixture.commit('release approved and reviewed by the owner')
        self.people(second_editors=['second-editor'])
        self.fixture.commit('a second editor is named')
        self.passes()

    def test_release_copies_the_owner_fields_and_refuses_a_mismatch(self):
        self.people()
        approval, review = self.own()
        section = self.section(editorial_approval=approval, methods_review=review)
        record = self.record(section)
        written = json.loads((record / 'approval.json').read_text())
        (record / 'approval.json').write_text(json.dumps({**written, 'approver': 'rehearsal-fixture'}))
        with self.assertRaisesRegex(tool.EditionError, 'different independent values'):
            tool.release(self.root, MANIFEST, record)
        (record / 'approval.json').write_text(json.dumps({**written, 'approver': 'rehearsal-fixture',
                                                          'independent': False,
                                                          'disclosure': tool.APPROVAL_DISCLOSURE}))
        tool.release(self.root, MANIFEST, record)
        released = json.loads((self.root / MANIFEST).read_text())['release']
        self.assertEqual((False, tool.APPROVAL_DISCLOSURE), (released['editorial_approval']['independent'],
                                                              released['editorial_approval']['disclosure']))
        self.assertEqual(tool.REVIEW_DISCLOSURE, released['methods_review']['disclosure'])

    def test_rule_1_edition_frozen_once_released(self):
        self.release_with()
        self.fixture.commit('release recorded')
        self.manifest = json.loads((self.root / MANIFEST).read_text())
        self.passes()
        self.mutate(lambda m: m['edition'].update(deviations=[{'from_protocol': 'x', 'reason': 'late edit'}]))
        self.fails('rule 1: edition or edition_digest changed after release')

    def test_released_edition_is_held_to_its_package(self):
        self.release_with()
        self.manifest = json.loads((self.root / MANIFEST).read_text())
        article = self.root / '_drafts' / f'{STUDY}.md'
        article.write_bytes(article.read_bytes() + b'\nMain moved on.\n')
        with patch.object(tool.evidence, 'verify_article', side_effect=ValueError('checker changed')):
            warnings = self.passes()
        self.assertTrue(any('stale' in w for w in warnings), warnings)

    def test_candidate_reports_a_checker_change_as_a_warning(self):
        with patch.object(tool.evidence, 'verify_article', side_effect=ValueError('checker changed')):
            warnings = self.passes()
        self.assertTrue(any('current checker rejects' in w for w in warnings), warnings)

    def test_released_edition_stays_a_stale_warning_under_for_release(self):
        self.release_with()
        self.manifest = json.loads((self.root / MANIFEST).read_text())
        article = self.root / '_drafts' / f'{STUDY}.md'
        article.write_bytes(article.read_bytes() + b'\nMain moved on.\n')
        problems, warnings = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertEqual([], problems)
        self.assertTrue(any(w.startswith('rule 5: stale') for w in warnings), warnings)

    def test_checker_drift_and_rejection_stay_warnings_under_for_release(self):
        with patch.object(tool.evidence, 'verify_article', side_effect=ValueError('checker changed')):
            problems, warnings = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertEqual([], problems)
        self.assertTrue(any('current checker rejects' in w for w in warnings), warnings)
        drifted = {'records': [{'claim': 'other', 'region': 'body', 'expected': 'x'}]}
        with patch.object(tool.evidence, 'verify_article', return_value=drifted):
            problems, warnings = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertEqual([], problems)
        self.assertTrue(any('renders the article differently' in w for w in warnings), warnings)

    def test_figure_records_pin_declared_assets(self):
        claims = {'figures': {'b': {'data_table': 't'}, 'a': {'data_table': 't', 'asset': 'images/experiments/a.svg'}}}
        self.assertEqual([{'name': 'a', 'path': 'images/experiments/a.svg', 'sha256': 'f' * 64, 'data_table': 't'},
                          {'name': 'b', 'path': None, 'sha256': None, 'data_table': 't'}],
                         tool.figure_records(claims, {'images/experiments/a.svg': 'f' * 64}))
        with self.assertRaisesRegex(tool.EditionError, 'package inputs do not hold'):
            tool.figure_records(claims, {})

    def test_exploratory_edition_is_never_released(self):
        self.mutate(lambda m: m['edition'].update({'class': 'exploratory'}))
        with self.assertRaisesRegex(tool.EditionError, 'exploratory'):
            tool.release(self.root, MANIFEST, self.record(self.section()))


class ReplayCheckoutTests(EditionTestCase):
    def test_one_commit_checkout_verifies(self):
        copy_root = Path(self.temporary.name) / 'replay'
        archive = subprocess.check_output(['git', 'archive', '--format=tar', 'HEAD'], cwd=self.root)
        copy_root.mkdir()
        subprocess.run(['tar', '-x', '-C', str(copy_root)], input=archive, check=True)
        environment = fixture_module.ENVIRONMENT
        for args in (['init', '-q', '-b', 'main'], ['add', '-A'], ['commit', '-qm', 'replay']):
            subprocess.run(['git', '-c', 'commit.gpgsign=false', *args], cwd=copy_root, check=True,
                           env={**__import__('os').environ, **environment})
        problems, _ = tool.verify(copy_root, MANIFEST)
        self.assertEqual([], problems)



class FigureAssetTests(ReleasedTests):
    """A pinned figure whose asset is a real images/experiments/ file, as on the site."""
    FIXTURE = FigureFixture

    def asset(self):
        return self.root / FigureFixture.ASSET

    def test_build_records_the_figure_path_and_digest(self):
        self.assertEqual([{'name': 'chart', 'path': FigureFixture.ASSET, 'sha256': sha256(self.asset().read_bytes()),
                           'data_table': 't'}], self.manifest['edition']['figures'])
        self.passes()

    def test_a_figure_pin_that_differs_from_the_package_fails_rule_4(self):
        good = copy.deepcopy(self.manifest['edition']['figures'][0])
        for change in ({'sha256': '0' * 64}, {'path': 'images/experiments/nowhere.svg'}):
            with self.subTest(change=change):
                self.mutate(lambda m: m['edition'].update(figures=[{**good, **change}]))
                self.fails("rule 4: figure 'chart' asset .* differs from the package inputs")
        for path in (f'methodology/{STUDY}/experiment.py', 'images//experiments/fixture-chart.svg'):
            with self.subTest(path=path):
                self.mutate(lambda m: m['edition'].update(figures=[{**good, 'path': path}]))
                self.fails("rule 4: figure 'chart' asset .* is not a normalised path under images/experiments/")
        self.mutate(lambda m: m['edition'].update(figures=[{**good, 'path': None}]))
        self.fails("rule 4: figure 'chart' records a path or a sha256 without the other")

    def test_a_tampered_package_copy_fails_rule_4(self):
        copy_in_package = self.root / self.manifest['edition']['source']['package'] / 'inputs' / FigureFixture.ASSET
        copy_in_package.write_text('<svg/>\n')
        self.fails('rule 4: ')

    def test_check_package_refuses_non_normalised_figure_paths_under_the_prefix(self):
        # The schema already refuses '..' segments, so call check_package directly to reach its own guard.
        good = self.manifest['edition']['figures'][0]
        for path in ('images/experiments//fixture-chart.svg', 'images/experiments/./fixture-chart.svg',
                     'images/experiments/sub/../fixture-chart.svg'):
            with self.subTest(path=path):
                edition = copy.deepcopy(self.manifest['edition'])
                edition['figures'] = [{**good, 'path': path}]
                with self.assertRaisesRegex(tool.release_tools.PackageError, 'not a normalised path under'):
                    tool.release_tools.check_package(SimpleNamespace(path=self.root), edition)

    def test_a_tampered_package_copy_fails_the_figure_copy_check_itself(self):
        # verify_package would catch a tampered copy first; stub it to reach the figure loop of check_package.
        package = self.root / self.manifest['edition']['source']['package']
        receipt = json.loads((package / 'receipt.json').read_text())
        (package / 'inputs' / FigureFixture.ASSET).write_text('<svg/>\n')
        with patch.object(tool.release_tools, 'verify_package', return_value=receipt):
            self.fails(f"rule 4: figure 'chart' asset {FigureFixture.ASSET} differs from the package inputs")

    def test_a_deleted_figure_asset_is_stale_on_a_candidate(self):
        self.asset().unlink()
        warnings = self.passes()
        self.assertTrue(any(f'the figure asset {FigureFixture.ASSET}' in w for w in warnings), warnings)

    def test_a_changed_figure_is_stale_on_a_candidate(self):
        self.asset().write_text('<svg><title>redrawn</title></svg>\n')
        warnings = self.passes()
        self.assertTrue(any(f'the figure asset {FigureFixture.ASSET}' in w for w in warnings), warnings)
        problems, _ = tool.verify(self.root, MANIFEST, for_release=True)
        self.assertRegex('\n'.join(problems), 'rule 5: stale: the figure asset .*before release')

    def test_a_released_editions_changed_figure_stays_a_warning(self):
        self.release_with()
        self.manifest = json.loads((self.root / MANIFEST).read_text())
        self.asset().write_text('<svg><title>redrawn</title></svg>\n')
        for for_release in (False, True):
            problems, warnings = tool.verify(self.root, MANIFEST, for_release=for_release)
            self.assertEqual([], problems, for_release)
            self.assertTrue(any('the figure asset' in w for w in warnings), warnings)

    def test_a_no_article_edition_may_not_record_figures(self):
        self.mutate(lambda m: m['edition']['article'].update(status='no_article'))
        self.fails('rule 5: a no_article edition records figures')


if __name__ == '__main__':
    unittest.main()
