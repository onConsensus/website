"""Go-free tests for the cold replay preflight, isolation and refusals (B2). The replay itself runs in cold-replay.yml."""
import contextlib
import io
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest import mock

import cold_replay
from replay_experiment_evidence import verify_package

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((ROOT / '_data/experiment_evidence.json').read_text())
PACKAGE = ROOT / INDEX['experiment-raft-prevote']['package'].lstrip('/')
RAFT = ('go.etcd.io/raft/v3', 'v3.6.0')


class PreflightTests(unittest.TestCase):
    def setUp(self):
        self.receipt = verify_package(PACKAGE)
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.staged = Path(temporary.name) / 'go-modules'
        shutil.copytree(ROOT / '_third_party/go-modules', self.staged)

    def zip(self, module, version):
        return self.staged / module / '@v' / (version + '.zip')

    def test_staged_tree_passes(self):
        with mock.patch('shutil.which', return_value='/usr/bin/tool'):
            cold_replay.preflight(self.receipt, None, self.staged, offline=True)

    def test_tools_follow_the_selected_studies(self):
        self.assertEqual(['git', 'go'], cold_replay.needed_tools(self.receipt, 'experiment-raft-prevote'))
        self.assertEqual(['git', 'node'], cold_replay.needed_tools(self.receipt, 'experiment-wrapped-key-lengths'))
        self.assertEqual(['git'], cold_replay.needed_tools(self.receipt, 'experiment-apportionment'))
        self.assertEqual(['git', 'go', 'node'], cold_replay.needed_tools(self.receipt, None))

    def test_modules_follow_the_selected_studies(self):
        modules = {(m, v) for m, v, _ in cold_replay.needed_modules(self.receipt, 'experiment-raft-prevote')}
        self.assertIn(RAFT, modules)
        self.assertNotIn(('github.com/transparency-dev/merkle', 'v0.0.2'), modules)
        self.assertEqual([], cold_replay.needed_modules(self.receipt, 'experiment-apportionment'))

    def test_removed_zip_gives_one_actionable_line(self):
        self.zip(*RAFT).unlink()
        with mock.patch('shutil.which', return_value='/usr/bin/tool'):
            with self.assertRaisesRegex(cold_replay.Refusal, r'missing staged module go.etcd.io/raft/v3@v3.6.0 .*stage_go_modules.py stage'):
                cold_replay.preflight(self.receipt, 'experiment-raft-prevote', self.staged, offline=True)

    def test_flipped_byte_names_the_module(self):
        path = self.zip(*RAFT)
        raw = bytearray(path.read_bytes())
        raw[len(raw) // 2] ^= 0x01
        path.write_bytes(bytes(raw))
        with mock.patch('shutil.which', return_value='/usr/bin/tool'):
            with self.assertRaisesRegex(cold_replay.Refusal, 'staged module go.etcd.io/raft/v3@v3.6.0 does not match go.sum'):
                cold_replay.preflight(self.receipt, None, self.staged, offline=True)

    def test_missing_tool_is_named(self):
        with mock.patch('shutil.which', side_effect=lambda tool: None if tool == 'go' else '/usr/bin/' + tool):
            with self.assertRaisesRegex(cold_replay.Refusal, '^missing tool go'):
                cold_replay.preflight(self.receipt, 'experiment-raft-prevote', self.staged, offline=True)

    def test_online_replay_does_not_need_the_staged_tree(self):
        shutil.rmtree(self.staged)
        with mock.patch('shutil.which', return_value='/usr/bin/tool'):
            cold_replay.preflight(self.receipt, None, self.staged, offline=False)


class CommandTests(unittest.TestCase):
    def call(self, *argv, environment=None):
        stderr = io.StringIO()
        with mock.patch.dict(os.environ, environment or {}), contextlib.redirect_stderr(stderr):
            code = cold_replay.main([str(PACKAGE), *argv])
        return code, stderr.getvalue()

    def test_require_netns_refuses_when_no_namespace_can_be_made(self):
        with mock.patch.object(cold_replay, 'interfaces', return_value=['eth0', 'lo']):
            code, stderr = self.call('--require-netns', environment={cold_replay.SIMULATE_NO_NETNS: '1', cold_replay.INSIDE: ''})
        self.assertEqual(2, code)
        self.assertIn('refusing to replay: --require-netns', stderr)
        self.assertNotIn('Traceback', stderr)

    def test_unknown_study_and_unreadable_package_exit_2(self):
        code, stderr = self.call('--study', 'experiment-not-here', environment={cold_replay.INSIDE: ''})
        self.assertEqual(2, code)
        self.assertIn('experiment-not-here: study is absent', stderr)
        stderr = io.StringIO()
        with contextlib.redirect_stderr(stderr):
            self.assertEqual(2, cold_replay.main(['/nonexistent/package']))
        self.assertIn('cannot read package', stderr.getvalue())

    def test_the_receipt_records_disk_use_and_cleanup(self):
        def replay(package, study):
            with tempfile.TemporaryDirectory(prefix='replay-') as folder:
                (Path(folder) / 'result').write_bytes(b'x' * 5000)
                seen.append(folder)
                time.sleep(0.6)  # longer than one sampling interval
            if leave:
                Path(tempfile.gettempdir(), 'left-behind').write_text('y')

        before = os.environ.get('TMPDIR'), tempfile.gettempdir()
        for leave in (False, True):
            seen = []
            with self.subTest(leave=leave), tempfile.TemporaryDirectory() as out, \
                    mock.patch.object(cold_replay.replayer, 'replay', side_effect=replay), \
                    mock.patch.object(cold_replay, 'preflight'), \
                    contextlib.redirect_stdout(io.StringIO()) as stdout:
                receipt = Path(out) / 'receipt.json'
                self.assertEqual(0, cold_replay.main([str(PACKAGE), '--study', 'experiment-raft-prevote',
                                                      '--receipt-out', str(receipt)]))
                disk = json.loads(receipt.read_text())['disk']
                self.assertGreaterEqual(disk['work_peak_bytes'], 5000)
                self.assertEqual(['left-behind'] if leave else [], disk['left_in_work'])
                self.assertTrue(disk['scratch_removed'])
                self.assertFalse(Path(seen[0]).exists())
                self.assertIn('(scratch removed)', stdout.getvalue())
        self.assertEqual(before, (os.environ.get('TMPDIR'), tempfile.gettempdir()))

    def test_isolation_levels(self):
        with mock.patch.dict(os.environ, {cold_replay.INSIDE: '1', 'GOPROXY': 'file:///x'}):
            with mock.patch.object(cold_replay, 'interfaces', return_value=['lo']):
                self.assertEqual('netns', cold_replay.isolation())
            with mock.patch.object(cold_replay, 'interfaces', return_value=['eth0', 'lo']):
                self.assertEqual('env', cold_replay.isolation())
        with mock.patch.dict(os.environ, {cold_replay.INSIDE: '', 'GOPROXY': ''}):
            with mock.patch.object(cold_replay, 'interfaces', return_value=['eth0', 'lo']):
                self.assertEqual('none', cold_replay.isolation())
            # A container started with --network none is a namespace with only loopback.
            with mock.patch.object(cold_replay, 'interfaces', return_value=['lo']):
                self.assertEqual('netns', cold_replay.isolation())


class DevcontainerTests(unittest.TestCase):
    """B4: the Codespace image is pinned by digest and the Go variables point at the staged modules."""

    def config(self):
        text = (ROOT / '.devcontainer/devcontainer.json').read_text()
        return json.loads(text)

    def test_image_is_referenced_by_digest(self):
        image = self.config()['image']
        self.assertRegex(image, r'^ghcr\.io/onconsensus/website-research@sha256:[0-9a-f]{64}$')
        for tagged in ('ghcr.io/onconsensus/website-research:latest', 'ghcr.io/onconsensus/website-research'):
            self.assertIsNone(cold_replay.pinned_image(tagged), tagged)
        self.assertEqual(image, cold_replay.pinned_image(image))

    def test_go_variables_use_the_staged_modules(self):
        environment = self.config()['containerEnv']
        self.assertEqual('file://${containerWorkspaceFolder}/_third_party/go-modules', environment['GOPROXY'])
        self.assertEqual(('off', 'local', '-mod=readonly'),
                         (environment['GOSUMDB'], environment['GOTOOLCHAIN'], environment['GOFLAGS']))


if __name__ == '__main__':
    unittest.main()
