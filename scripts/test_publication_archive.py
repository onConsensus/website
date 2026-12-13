"""Tests for opt-in archive dedupe, the index's checked-value count and the archive ledger (B16)."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from archive_experiment_evidence import archive
import check_archive_ledger as ledger
from replay_experiment_evidence import verify_package

ROOT = Path(__file__).resolve().parents[1]
STUDY = 'experiment-fixture'
STUDIES_SOURCE = f'STUDIES = ({STUDY!r},)\n'


class Fixture:
    """A throwaway repository with one study, the real manifest rules and a run directory."""

    def __init__(self, directory):
        self.root = Path(directory) / 'repo'
        self.runs = Path(directory) / 'runs'
        (self.root / 'scripts').mkdir(parents=True)
        for name in ('experiment_evidence.py', 'experiment_ci.py'):
            shutil.copy(ROOT / 'scripts' / name, self.root / 'scripts' / name)
        (self.root / 'scripts/run_experiments.py').write_text(STUDIES_SOURCE)
        self.write(f'methodology/{STUDY}/experiment.py', 'print("fixture")\n')
        self.write('_data/.keep', '')
        self.git('init', '-q')
        self.commit('fixture study')
        import experiment_evidence
        self.evidence = experiment_evidence

    def git(self, *args):
        return subprocess.check_output(['git', *args], cwd=self.root, text=True).strip()

    def write(self, path, text):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text)

    def commit(self, message):
        self.git('add', '-A')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', '-c', 'commit.gpgsign=false',
                 'commit', '-qm', message)
        return self.git('rev-parse', 'HEAD')

    def run(self, result=b'{"checks":{"control":true}}\n', bindings=2, pilot=None, claim_status=None):
        """Write a run directory for HEAD as the reproduce job would."""
        commit = self.git('rev-parse', 'HEAD')
        run = self.runs / f'{commit}-{len(list(self.runs.glob("*"))) if self.runs.exists() else 0}'
        run.mkdir(parents=True)
        (run / f'{STUDY}.json').write_bytes(result)
        values = [{'article': '_drafts/fixture.md', 'region': 'body', 'expected': str(n)} for n in range(bindings)]
        receipt = {'schema_version': 2, 'source_commit': commit, 'source_modified': False, 'run_id': '1',
                   'inputs': self.evidence.input_files(self.root, (STUDY,)),
                   'results': [{'study': STUDY, 'result_sha256': hashlib.sha256(result).hexdigest(),
                                'controls': json.loads(result)['checks'], 'verified_article_values': values}]}
        if claim_status is not None:
            receipt['results'][0]['claim_status'] = claim_status
        if pilot is not None:
            summary = json.dumps({'checks': {'pilot': True}, 'cases': [], 'negative_controls': [], 'note': pilot}).encode()
            (run / 'pilot').mkdir()
            (run / 'pilot/summary.json').write_bytes(summary)
            (run / 'pilot/receipt.json').write_text(json.dumps(
                {'source_commit': commit, 'summary_sha256': hashlib.sha256(summary).hexdigest(), 'inputs': {}}))
        (run / 'receipt.json').write_text(json.dumps(receipt))
        return commit, run

    def packages(self):
        folder = self.root / 'methodology/evidence'
        return sorted(p.name for p in folder.iterdir()) if folder.exists() else []

    def index(self):
        return json.loads((self.root / '_data/experiment_evidence.json').read_text())

    def archive_and_commit(self, run, **options):
        result = archive(run, self.root, **options)
        self.commit('research: archive verified experiment evidence')
        return result


class DedupeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = Fixture(temporary.name)
        self.first, run = self.fixture.run()
        self.fixture.archive_and_commit(run)

    def unrelated_merge(self, name='notes'):
        self.fixture.write(f'_data/{name}.yml', 'a: 1\n')
        return self.fixture.commit(f'unrelated {name}')

    def test_identical_science_writes_nothing_with_the_flag(self):
        self.unrelated_merge()
        _, run = self.fixture.run()
        before = self.fixture.index()
        returned = archive(run, self.fixture.root, skip_identical=True)
        self.assertEqual([self.first], self.fixture.packages())
        self.assertEqual(self.fixture.root / 'methodology/evidence' / self.first, returned)
        self.assertEqual(before, self.fixture.index())
        self.assertEqual(self.first, self.fixture.index()[STUDY]['source_commit'])

    def test_command_line_offers_the_flag(self):
        output = subprocess.run(['python3', str(ROOT / 'scripts/archive_experiment_evidence.py'), '--help'],
                                capture_output=True, text=True, check=True).stdout
        self.assertIn('--skip-identical', output)

    def test_without_the_flag_behaviour_is_unchanged(self):
        second = self.unrelated_merge()
        _, run = self.fixture.run()
        package = archive(run, self.fixture.root)
        self.assertEqual(sorted([self.first, second]), self.fixture.packages())
        # The reproduce job's self-test: archive, then verify the HEAD package.
        self.assertEqual(second, verify_package(package)['source_commit'])
        self.assertEqual(second, self.fixture.index()[STUDY]['source_commit'])

    def test_changed_input_still_writes_a_package_with_the_flag(self):
        self.fixture.write(f'methodology/{STUDY}/experiment.py', 'print("changed method")\n')
        second = self.fixture.commit('change method')
        _, run = self.fixture.run()
        archive(run, self.fixture.root, skip_identical=True)
        self.assertIn(second, self.fixture.packages())
        self.assertEqual(second, self.fixture.index()[STUDY]['source_commit'])

    def test_changed_result_digest_never_deduplicates(self):
        second = self.unrelated_merge()
        _, run = self.fixture.run(result=b'{"checks":{"control":true},"extra":1}\n')
        archive(run, self.fixture.root, skip_identical=True)
        self.assertIn(second, self.fixture.packages())

    def test_changed_checked_values_never_deduplicate(self):
        second = self.unrelated_merge()
        _, run = self.fixture.run(bindings=3)
        archive(run, self.fixture.root, skip_identical=True)
        self.assertIn(second, self.fixture.packages())
        self.assertEqual(3, self.fixture.index()[STUDY]['bindings'])

    def test_new_pilot_evidence_is_not_dropped(self):
        second = self.unrelated_merge()
        _, run = self.fixture.run(pilot='first pilot')
        archive(run, self.fixture.root, skip_identical=True)
        self.assertIn(second, self.fixture.packages())

    def test_index_counts_checked_article_values(self):
        self.assertEqual(2, self.fixture.index()[STUDY]['bindings'])
        self.assertEqual(1, self.fixture.index()[STUDY]['controls'])
        self.assertNotIn('claim_status', self.fixture.index()[STUDY])

    def test_index_carries_the_receipts_claim_status(self):
        second = self.unrelated_merge()
        _, run = self.fixture.run(claim_status='supported')
        archive(run, self.fixture.root)
        self.assertIn(second, self.fixture.packages())
        self.assertEqual('supported', self.fixture.index()[STUDY]['claim_status'])

    def test_corrupted_indexed_package_is_not_trusted(self):
        self.unrelated_merge()
        (self.fixture.root / 'methodology/evidence' / self.first / 'results' / f'{STUDY}.json').write_text('{}')
        _, run = self.fixture.run()
        with self.assertRaisesRegex(ValueError, 'digest mismatch'):
            archive(run, self.fixture.root, skip_identical=True)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.fixture = Fixture(temporary.name)
        self.base = self.fixture.git('rev-parse', 'HEAD')

    def statuses(self, ref='HEAD'):
        return {row['commit']: row['status'] for row in ledger.ledger(self.fixture.root, self.base, ref)}

    def change_method(self, text):
        self.fixture.write(f'methodology/{STUDY}/experiment.py', text)
        return self.fixture.commit('change method')

    def test_archived_identical_unrelated_superseded_and_missing(self):
        f = self.fixture
        science = self.change_method('print("one")\n')
        _, run = f.run()
        archive_commit = f.archive_and_commit(run) and f.git('rev-parse', 'HEAD')
        f.write('README.md', 'not science\n')
        unrelated = f.commit('readme')
        f.write('_drafts/essay.md', '---\ntitle: essay\n---\n')
        draft = f.commit('draft essay')
        stale = self.change_method('print("two")\n')

        rows = self.statuses()
        self.assertEqual('archived', rows[science])
        self.assertEqual(f'identical to {science}', rows[archive_commit])
        self.assertNotIn(unrelated, rows)
        self.assertEqual(f'identical to {science}', rows[draft])
        self.assertEqual('missing', rows[stale])

        newest = self.change_method('print("three")\n')
        _, run = f.run()
        f.archive_and_commit(run)
        rows = self.statuses()
        self.assertEqual(f'superseded by {newest}', rows[stale])
        self.assertEqual('archived', rows[newest])

    def test_identical_package_is_reported_alongside_archived(self):
        f = self.fixture
        science = self.change_method('print("one")\n')
        _, run = f.run()
        f.archive_and_commit(run)
        f.write('_data/glossary.yml', 'a: 1\n')
        repeat = f.commit('glossary')
        _, run = f.run()
        f.archive_and_commit(run)  # without the flag: a second package with the same science
        self.assertEqual(f'archived, identical to {science}', self.statuses()[repeat])

    def test_a_declared_figure_asset_is_materialised_and_an_svg_only_change_is_science(self):
        f = self.fixture
        f.write(f'methodology/{STUDY}/claims.json', json.dumps(
            {'article_slug': None, 'figures': {'chart': {'data_table': 't', 'asset': 'images/experiments/chart.svg'}}}))
        f.write('images/experiments/chart.svg', '<svg/>\n')
        pinned = f.commit('pin a figure')
        _, run = f.run()
        f.archive_and_commit(run)
        self.assertEqual('archived', self.statuses()[pinned])  # the ledger tree has the asset; no crash
        f.write('images/experiments/chart.svg', '<svg><title>new</title></svg>\n')
        redrawn = f.commit('redraw the figure')
        self.assertEqual('missing', self.statuses()[redrawn])

    def test_a_move_out_of_a_science_tree_is_a_ledger_row(self):
        f = self.fixture
        f.write('methodology/notes/plan.txt', 'notes on the study\n' * 20)
        self.base = f.commit('notes')
        (f.root / 'docs').mkdir()
        f.git('mv', 'methodology/notes/plan.txt', 'docs/plan.txt')
        moved = f.commit('move the notes out of methodology')
        # Rename detection lists only docs/plan.txt, and the commit was skipped as unrelated.
        self.assertEqual(['docs/plan.txt', 'methodology/notes/plan.txt'], sorted(ledger.changed_paths(f.root, moved)))
        self.assertIn(moved, self.statuses())

    def test_a_non_ascii_science_path_is_a_ledger_row(self):
        f = self.fixture
        f.write('methodology/café.txt', 'x\n')
        added = f.commit('a name git would quote')
        self.assertEqual(['methodology/café.txt'], ledger.changed_paths(f.root, added))
        self.assertIn(added, self.statuses())
        f.write('docs/café.txt', 'x\n')
        self.assertNotIn(f.commit('the same name outside the science trees'), self.statuses())

    def test_command_exits_non_zero_when_a_commit_is_missing(self):
        self.change_method('print("unarchived")\n')
        result = subprocess.run(['python3', str(ROOT / 'scripts/check_archive_ledger.py'), self.base,
                                 '--root', str(self.fixture.root)], capture_output=True, text=True)
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('missing', result.stdout)


if __name__ == '__main__':
    unittest.main()
