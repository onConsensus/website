"""Tests for opt-in archive dedupe, the index's checked-value count, the archive ledger (B16) and the push retry."""
import hashlib
import json
import os
from pathlib import Path
import shlex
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

    def test_a_science_path_that_is_not_utf8_is_a_ledger_row(self):
        f = self.fixture
        (f.root / 'methodology' / os.fsdecode(b'caf\xe9.txt')).write_text('x\n')
        added = f.commit('a name that is not UTF-8')
        # A strict decode would stop the ledger; the byte is kept as a backslash escape, with no surrogate.
        self.assertEqual(['methodology/caf\\xe9.txt'], ledger.changed_paths(f.root, added))
        self.assertIn(added, self.statuses())

    def test_command_exits_non_zero_when_a_commit_is_missing(self):
        self.change_method('print("unarchived")\n')
        result = subprocess.run(['python3', str(ROOT / 'scripts/check_archive_ledger.py'), self.base,
                                 '--root', str(self.fixture.root)], capture_output=True, text=True)
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('missing', result.stdout)


class RetryTests(unittest.TestCase):
    """scripts/archive_evidence_with_retry.sh against a bare origin.

    A pre-push hook in the writing clone lands a competing commit on origin before the first push is
    sent, so that push is always rejected and the second attempt always sees the new tip."""

    command = ['bash', 'scripts/archive_evidence_with_retry.sh']
    method = f'methodology/{STUDY}/experiment.py'

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        f = self.fixture = Fixture(temporary.name)
        for name in ('archive_experiment_evidence.py', 'replay_experiment_evidence.py',
                     'archive_evidence_with_retry.sh'):
            shutil.copy(ROOT / 'scripts' / name, f.root / 'scripts' / name)
        f.write('README.md', 'fixture\n')
        f.write('.gitignore', '__pycache__/\n')
        self.first = f.commit('tools')
        _, run = f.run()
        f.archive_and_commit(run)  # the index links the study to the first commit
        f.write(self.method, 'print("second method")\n')
        self.source = f.commit('change the method')
        self.origin = self.directory / 'origin.git'
        subprocess.run(['git', 'init', '-q', '--bare', str(self.origin)], check=True)
        f.git('remote', 'add', 'origin', str(self.origin))
        self.push()
        _, self.results = f.run()  # the verified run of self.source that the archive job receives

    def push(self):
        subprocess.run(['git', 'push', '-q', 'origin', 'HEAD:refs/heads/main'], cwd=self.fixture.root, check=True,
                       capture_output=True)
        return self.tip()

    def remote(self, *args):
        return subprocess.check_output(['git', '-C', str(self.origin), *args], text=True).strip()

    def tip(self):
        return self.remote('rev-parse', 'refs/heads/main')

    def remote_index(self):
        return json.loads(self.remote('show', 'main:_data/experiment_evidence.json'))

    def packages(self):
        listing = self.remote('ls-tree', '--name-only', 'main', 'methodology/evidence/').split()
        return [Path(path).name for path in listing]

    def written(self):
        """The paths the newest commit on origin changed."""
        return self.remote('diff', '--name-only', '--no-renames', 'main~1', 'main').splitlines()

    def competitor(self, path, text):
        """A second clone holding one commit that changes PATH and is not pushed yet."""
        other = self.directory / 'other'
        identity = ['-c', 'user.name=Other', '-c', 'user.email=other@example.invalid', '-c', 'commit.gpgsign=false']
        subprocess.run(['git', 'clone', '-q', '--branch', 'main', str(self.origin), str(other)], check=True,
                       capture_output=True)
        (other / path).write_text(text)
        subprocess.run(['git', '-C', str(other), *identity, 'commit', '-qam', f'competing edit of {path}'], check=True)
        return subprocess.check_output(['git', '-C', str(other), 'rev-parse', 'HEAD'], text=True).strip()

    def race(self, path, text):
        """Make the first push lose: the competing commit reaches origin while that push is being sent."""
        commit = self.competitor(path, text)
        marker, other = self.directory / 'raced', self.directory / 'other'
        hook = self.fixture.root / '.git/hooks/pre-push'
        hook.parent.mkdir(exist_ok=True)
        hook.write_text('#!/bin/sh\n'
                        f'[ -e {shlex.quote(str(marker))} ] && exit 0\n'
                        f': > {shlex.quote(str(marker))}\n'
                        'unset $(git rev-parse --local-env-vars)\n'
                        f'git -C {shlex.quote(str(other))} push -q origin HEAD:refs/heads/main\n')
        hook.chmod(0o755)
        return commit

    def archive(self, results=None, **variables):
        env = {**os.environ, 'GIT_AUTHOR_NAME': 'Bot', 'GIT_AUTHOR_EMAIL': 'bot@example.invalid',
               'GIT_COMMITTER_NAME': 'Bot', 'GIT_COMMITTER_EMAIL': 'bot@example.invalid', 'GIT_CONFIG_COUNT': '1',
               'GIT_CONFIG_KEY_0': 'commit.gpgsign', 'GIT_CONFIG_VALUE_0': 'false', 'PUSH_BACKOFF': '0', **variables}
        return subprocess.run([*self.command, str(results or self.results), 'main'], cwd=self.fixture.root, env=env,
                              capture_output=True, text=True)

    def test_without_a_race_one_commit_is_pushed_and_a_second_run_adds_nothing(self):
        result = self.archive()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(self.source, self.remote('rev-parse', 'main~1'))
        self.assertEqual(self.source, self.remote_index()[STUDY]['source_commit'])
        self.assertEqual(sorted([self.first, self.source]), sorted(self.packages()))
        tip = self.tip()
        result = self.archive()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('nothing to archive on main', result.stdout)
        self.assertEqual(tip, self.tip())

    def test_a_competing_study_change_keeps_the_package_and_leaves_the_link(self):
        competing = self.race(self.method, 'print("third method")\n')
        result = self.archive()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('push to main rejected (attempt 1/4)', result.stdout)
        self.assertEqual(competing, self.remote('rev-parse', 'main~1'))
        # The run is preserved, but the tip's study file is no longer the one the run used, so the index
        # keeps its earlier link. A rebase of the first attempt's commit would have linked self.source here.
        self.assertIn(self.source, self.packages())
        self.assertEqual('print("third method")', self.remote('show', f'main:{self.method}'))
        self.assertEqual(self.first, self.remote_index()[STUDY]['source_commit'])
        written = self.written()
        self.assertTrue(written)
        self.assertEqual([], [path for path in written
                              if not path.startswith(f'methodology/evidence/{self.source}/')])

    def test_a_competing_unrelated_change_still_links_the_run(self):
        competing = self.race('README.md', 'changed by someone else\n')
        result = self.archive()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('push to main rejected (attempt 1/4)', result.stdout)
        self.assertEqual(competing, self.remote('rev-parse', 'main~1'))
        self.assertEqual('changed by someone else', self.remote('show', 'main:README.md'))
        self.assertEqual(self.source, self.remote_index()[STUDY]['source_commit'])
        self.assertIn('_data/experiment_evidence.json', self.written())
        self.assertEqual([], [path for path in self.written() if path != '_data/experiment_evidence.json'
                              and not path.startswith(f'methodology/evidence/{self.source}/')])

    def test_a_competing_edit_of_the_script_does_not_stop_the_run(self):
        # The checkout of the new tip puts a new file in the script's place. Bash keeps reading the one it
        # opened, so this shows only that the second attempt goes ahead; the next test covers a rewrite.
        competing = self.race('scripts/archive_evidence_with_retry.sh', '#!/bin/sh\nexit 99\n')
        result = self.archive()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual(competing, self.remote('rev-parse', 'main~1'))
        self.assertEqual(self.source, self.remote_index()[STUDY]['source_commit'])

    def test_a_rewrite_of_the_running_script_in_place_is_not_executed(self):
        competing = self.race('README.md', 'changed by someone else\n')
        # While the push is being sent, the file bash is running is overwritten where it lies, with lines
        # that do nothing. Bash reads a script as it goes: without the `main` wrapper it would carry on in
        # the new text after the loop, skip the error below and exit 0 for a push that never landed.
        script = self.fixture.root / 'scripts/archive_evidence_with_retry.sh'
        hook = self.fixture.root / '.git/hooks/pre-push'
        hook.write_text(hook.read_text() + f'yes : | head -n 20000 > {shlex.quote(str(script))}\n')
        result = self.archive(PUSH_ATTEMPTS='1')
        self.assertEqual(':\n' * 20000, script.read_text())
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('could not push to main after 1 attempts', result.stderr)
        self.assertEqual(competing, self.tip())

    def test_a_package_with_different_science_stops_without_a_retry(self):
        _, other = self.fixture.run(result=b'{"checks":{"control":true},"extra":1}\n')
        self.fixture.archive_and_commit(self.results)
        tip = self.push()
        result = self.archive(other)
        self.assertNotEqual(0, result.returncode)
        self.assertIn(f'evidence for {self.source} is already archived with different scientific content',
                      result.stderr)
        self.assertNotIn('rejected', result.stdout)
        self.assertEqual(tip, self.tip())

    def test_a_stray_file_in_the_working_tree_stops_before_anything_is_archived(self):
        tip = self.tip()
        for path, text in (('README.md', 'edited locally\n'), ('notes.txt', 'untracked\n')):
            with self.subTest(path=path):
                self.fixture.write(path, text)
                result = self.archive()
                self.assertEqual(1, result.returncode, result.stderr)
                self.assertIn('the working tree differs from origin/main before archiving', result.stderr)
                self.assertEqual(tip, self.tip())
                self.assertEqual([self.first], self.packages())
                self.fixture.git('reset', '-q', '--hard')
                self.fixture.git('clean', '-fdq')

    def refused(self, stubs):
        """Each stub stands in for the archiver; the run must fail with the stub's message and push nothing."""
        for message, body in stubs.items():
            with self.subTest(message=message):
                self.fixture.git('reset', '-q', '--hard')
                self.fixture.git('clean', '-fdq')
                self.fixture.write('scripts/archive_experiment_evidence.py',
                                   'from pathlib import Path\nroot = Path(__file__).resolve().parents[1]\n'
                                   "package = next((root / 'methodology/evidence').glob('*/receipt.json')).parent\n"
                                   "index = root / '_data/experiment_evidence.json'\n" + body)
                self.fixture.commit('a faulty archiver')
                tip = self.push()
                result = self.archive()
                self.assertEqual(1, result.returncode, result.stderr)
                self.assertIn(message.strip(), result.stderr)
                self.assertEqual(tip, self.tip())

    def test_an_archiver_that_writes_elsewhere_or_changes_a_package_is_refused(self):
        self.refused({
            'a path it may not write': "(root / 'README.md').write_text('changed by the archiver\\n')\n",
            'a path it may not write ': "(root / '_data/other.json').write_text('{}\\n')\n",
            'packages are add-only': "(package / 'receipt.json').write_text('{}\\n')\n",
            'packages are add-only ': "(package / 'receipt.json').unlink()\n",
            # A file added to a package that is already archived: its inventory no longer matches its manifest.
            'packages are add-only  ': "(package / 'extra.json').write_text('{}\\n')\n",
            'packages are add-only   ': "(package / 'results').mkdir(exist_ok=True)\n"
                                        "(package / 'results/forged.json').write_text('{}\\n')\n",
        })

    def test_an_archiver_that_removes_or_replaces_the_index_is_refused(self):
        message = 'the evidence index must stay a regular file holding a JSON object'
        self.refused({
            message: 'index.unlink()\n',
            message + ' ': "index.unlink()\nindex.symlink_to('/etc/passwd')\n",
            message + '  ': "index.unlink()\nindex.symlink_to(package / 'receipt.json')\n",
            message + '   ': "index.write_text('not JSON\\n')\n",
            message + '    ': "index.write_text('[]\\n')\n",
            message + '     ': 'index.chmod(0o755)\n',
        })

    def test_one_attempt_and_a_rejected_push_fails(self):
        competing = self.race('README.md', 'changed by someone else\n')
        result = self.archive(PUSH_ATTEMPTS='1')
        self.assertEqual(1, result.returncode, result.stderr)
        self.assertIn('could not push to main after 1 attempts', result.stderr)
        self.assertEqual(competing, self.tip())
        self.assertEqual([self.first], self.packages())

    def test_attempts_must_be_a_positive_integer(self):
        tip = self.tip()
        for value in ('0', '00', '000', 'many', '-1', '1.5'):
            with self.subTest(value=value):
                result = self.archive(PUSH_ATTEMPTS=value)
                self.assertEqual(1, result.returncode, result.stderr)
                self.assertIn('PUSH_ATTEMPTS must be a positive integer', result.stderr)
                self.assertEqual(tip, self.tip())

    def test_the_back_off_must_be_a_whole_number_of_seconds(self):
        tip = self.tip()
        for value in ('1.5', 'soon', '-1', '1 2'):
            with self.subTest(value=value):
                result = self.archive(PUSH_BACKOFF=value)  # refused at the start, not after a rejected push
                self.assertEqual(1, result.returncode, result.stderr)
                self.assertIn('PUSH_BACKOFF must be a whole number of seconds', result.stderr)
                self.assertEqual(tip, self.tip())
                self.assertEqual([self.first], self.packages())

    def test_leading_zeros_in_the_settings_are_decimal(self):
        competing = self.race('README.md', 'changed by someone else\n')
        result = self.archive(PUSH_ATTEMPTS='02', PUSH_BACKOFF='00')  # 08 would be an octal error in bash
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn('push to main rejected (attempt 1/2)', result.stdout)
        self.assertEqual(competing, self.remote('rev-parse', 'main~1'))


if __name__ == '__main__':
    unittest.main()
