"""Tests for the workflows that push to main: main only, and never inside an embargo lift's window (#278).

    python3 -m unittest scripts/test_publication_bot_writers.py

Standard library, git and Ruby. The pushes go to a bare repository in a temporary folder.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / '.github/workflows'
# The archive job has no schedule, so refusing its push would drop an evidence package for good.
EXEMPT = {'experiments.yml': 'archive_evidence_with_retry.sh'}
RETRY = {'audio.yml', 'broadsheet.yml', 'broadsheet-vrt.yml', 'list-bundles.yml'}
OTHER_BRANCH = {'preview.yml', 'screenshot-baselines.yml'}


def commands(source):
    return [line.strip() for line in source.splitlines() if not line.strip().startswith('#')]


class WriterTests(unittest.TestCase):
    def test_every_workflow_that_pushes_is_known(self):
        found = {path.name for path in WORKFLOWS.glob('*.yml')
                 if re.search(r'git (?:-C \S+ )?push|bash scripts/(?:push|archive_evidence)_with_retry\.sh',
                              '\n'.join(commands(path.read_text())))}
        self.assertEqual(RETRY | OTHER_BRANCH | set(EXEMPT) | {'timestamps.yml'}, found)

    def test_the_timestamps_writer_runs_on_main_only_and_asks_before_each_push(self):
        source = (WORKFLOWS / 'timestamps.yml').read_text()
        stamp = source.split('\n  stamp:\n', 1)[1]
        self.assertIn("    if: github.event_name != 'pull_request' && github.ref == 'refs/heads/main'\n", stamp)
        self.assertRegex(stamp, r'uses: actions/checkout@\S+.*\n        with:\n          ref: main\n')
        lines = commands(stamp)
        pushes = [index for index, line in enumerate(lines) if 'git push' in line]
        self.assertEqual(2, len(pushes))
        for index in pushes:
            self.assertEqual('if frozen; then exit 0; fi', lines[index - 1])
        self.assertIn('ruby scripts/merge_freeze.rb || status=$?', lines)

    def test_the_other_writers_push_through_the_guarded_script(self):
        for name in sorted(RETRY):
            lines = commands((WORKFLOWS / name).read_text())
            self.assertIn('bash scripts/push_with_retry.sh', lines, name)
            self.assertFalse([line for line in lines if 'git push' in line], name)

    def test_the_archive_job_is_exempt(self):
        for name, script in EXEMPT.items():
            self.assertIn(script, (WORKFLOWS / name).read_text())
            self.assertNotIn('merge_freeze', (ROOT / 'scripts' / script).read_text())


@unittest.skipUnless(shutil.which('ruby'), 'needs ruby')
class PushTests(unittest.TestCase):
    """push_with_retry.sh and the timestamps step against a bare repository."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tmp = Path(folder.name)
        self.repo = self.tmp / 'work'
        self.git('init', '--quiet', '--bare', '-b', 'main', str(self.tmp / 'origin.git'), cwd=self.tmp)
        self.git('init', '--quiet', '-b', 'main', str(self.repo), cwd=self.tmp)
        for name in ('push_with_retry.sh', 'merge_freeze.rb'):
            (self.repo / 'scripts').mkdir(exist_ok=True)
            shutil.copyfile(ROOT / 'scripts' / name, self.repo / 'scripts' / name)
        (self.repo / '_data').mkdir()
        (self.repo / '_data/embargoes.yml').write_text("---\npost:\n  embargo_until: '2030-01-01T12:00:00Z'\n")
        self.git('add', '.')
        self.git('commit', '--quiet', '-m', 'base')
        self.git('remote', 'add', 'origin', str(self.tmp / 'origin.git'))
        self.git('push', '--quiet', 'origin', 'main')
        (self.repo / 'made.txt').write_text('generated\n')
        self.git('add', '.')
        self.git('commit', '--quiet', '-m', 'bot')

    def environment(self, clock=None):
        identity = {f'GIT_{who}_{what}': value for who in ('AUTHOR', 'COMMITTER')
                    for what, value in (('NAME', 'Bot'), ('EMAIL', 'bot@example.invalid'))}
        extra = {'EMBARGO_NOW': clock} if clock else {}
        return {**os.environ, **identity, 'GIT_CONFIG_GLOBAL': os.devnull, 'GIT_CONFIG_NOSYSTEM': '1', **extra}

    def git(self, *arguments, cwd=None):
        return subprocess.run(['git', *arguments], cwd=cwd or self.repo, env=self.environment(), check=True,
                              capture_output=True, text=True).stdout.strip()

    def push(self, clock, *arguments):
        return subprocess.run(['bash', 'scripts/push_with_retry.sh', *arguments], cwd=self.repo,
                              env=self.environment(clock), capture_output=True, text=True)

    def pushed(self, branch='main'):
        return self.git('ls-remote', 'origin', f'refs/heads/{branch}').split('\t')[0] == self.git('rev-parse', 'HEAD')

    def test_main_is_not_pushed_inside_the_window(self):
        for clock in ('2030-01-01T10:00:00Z', '2030-01-01T12:00:00Z', '2030-01-01T13:00:00Z', 'not a time'):
            with self.subTest(clock):
                done = self.push(clock)
                self.assertEqual(1, done.returncode)
                self.assertIn('main is frozen for an embargo lift or its state is unknown', done.stderr)
                self.assertFalse(self.pushed())

    def test_main_is_pushed_outside_the_window(self):
        done = self.push('2030-01-01T09:59:59Z')
        self.assertEqual(0, done.returncode, done.stderr)
        self.assertTrue(self.pushed())

    def test_another_branch_is_not_frozen(self):
        self.git('checkout', '--quiet', '-b', 'design')
        self.assertEqual(0, self.push('2030-01-01T12:00:00Z').returncode)
        self.assertTrue(self.pushed('design'))

    def test_the_timestamps_guard(self):
        step = (WORKFLOWS / 'timestamps.yml').read_text()
        body = re.search(r'^          frozen\(\) \{\n.*?^          \}\n', step, re.M | re.S).group(0)
        script = f'set -euo pipefail\n{body}\nif frozen; then exit 0; fi\necho pushing\n'
        for clock, code, output in (('2030-01-01T12:00:00Z', 0, '::notice title=Timestamps not pushed::'),
                                    ('2030-01-01T13:00:01Z', 0, 'pushing'), ('not a time', 1, '')):
            with self.subTest(clock):
                done = subprocess.run(['bash', '-c', script], cwd=self.repo, env=self.environment(clock),
                                      capture_output=True, text=True)
                self.assertEqual(code, done.returncode, done.stderr)
                self.assertIn(output, done.stdout)
                self.assertEqual(output == 'pushing', 'pushing' in done.stdout)


if __name__ == '__main__':
    unittest.main()
