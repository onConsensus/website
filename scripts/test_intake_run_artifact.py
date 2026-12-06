"""Unit tests for scripts/intake_run_artifact.py. Standard library only.

    python3 -I -m unittest discover -s scripts -p 'test_intake_run_artifact.py'

Each negative test builds a small, otherwise valid package and breaks one thing.
"""
import copy
import hashlib
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('intake', Path(__file__).with_name('intake_run_artifact.py'))
intake = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(intake)

RUN_ID = 900001
ART_ID = 700001
JOB_ID = 500001


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


class Fixture:
    """A one-seed package: 10 cases, 1 control, summary.json and receipt.json (13 members)."""

    def __init__(self, root):
        self.root = Path(root)
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        git(self.repo, 'init', '-q')
        git(self.repo, 'config', 'user.email', 'test@example.invalid')
        git(self.repo, 'config', 'user.name', 'test')
        (self.repo / '.github/workflows').mkdir(parents=True)
        (self.repo / '.github/workflows/experiments.yml').write_text('name: test\n')
        (self.repo / 'pilot.go').write_text('package main\n')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-q', '-m', 'source')
        self.head = git(self.repo, 'rev-parse', 'HEAD')
        self.package = self.root / 'package'
        self.members, self.summary, self.receipt = self.contents()

    def contents(self):
        members, cases = {}, []
        for member in intake.MEMBERS:
            for policy in intake.POLICIES:
                name = f'seed-1-{member}-{policy}.json'
                members[name] = json.dumps({'member': member, 'policy': policy}).encode()
                cases.append({'seed': 1, 'maintenance_member': member, 'policy': policy, 'complete': True,
                              'final_logical_tick': 0, 'trace': name, 'trace_sha256': sha(members[name])})
        members['seed-1-invalid-authorization.json'] = b'{"control": true}'
        summary = {'profile': 'explore', 'seed_start': 1, 'seeds': 1, 'logical_tick_limit': 16, 'cases': cases,
                   'negative_controls': [{'seed': 1, 'rejected_before_proposal': True,
                                          'trace': 'seed-1-invalid-authorization.json',
                                          'trace_sha256': sha(members['seed-1-invalid-authorization.json'])}],
                   'checks': {'all_cases_checked': True}}
        receipt = {'run_id': str(RUN_ID), 'attempt': '1', 'source_commit': self.head, 'go': intake.GO,
                   'profile': 'explore', 'seed_start': 1, 'seeds': 1, 'ticks': 16,
                   'inputs': {'pilot.go': sha(b'package main\n')}}
        return members, summary, receipt

    def zip_bytes(self, members=None, summary=None, receipt=None, extra=None, infos=None):
        members = dict(self.members if members is None else members)
        summary = self.summary if summary is None else summary
        receipt = dict(self.receipt if receipt is None else receipt)
        summary_bytes = json.dumps(summary).encode()
        receipt.setdefault('summary_sha256', sha(summary_bytes))
        members['summary.json'] = summary_bytes
        members['receipt.json'] = json.dumps(receipt).encode()
        buffer = io.BytesIO()
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')  # duplicate names are written on purpose in one test
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
                for name, data in members.items():
                    archive.writestr(name, data)
                for name, data in (extra or []):
                    archive.writestr(name, data)
                for info, data in (infos or []):
                    archive.writestr(info, data)
        return buffer.getvalue()

    def build(self, zip_bytes=None, log_inputs=None, run_changes=None):
        data = self.zip_bytes() if zip_bytes is None else zip_bytes
        prov = self.package / 'provenance'
        prov.mkdir(parents=True, exist_ok=True)
        (self.package / 'artifact.zip').write_bytes(data)
        run = {'id': RUN_ID, 'run_attempt': 1, 'event': 'workflow_dispatch', 'conclusion': 'success',
               'path': intake.WORKFLOW, 'head_sha': self.head, 'head_branch': 'test',
               'created_at': '2026-12-06T14:46:50Z', 'run_started_at': '2026-12-06T14:46:50Z',
               'updated_at': '2026-12-06T14:47:56Z', 'html_url': 'https://example.invalid/run',
               'actor': {'login': 'tester'}}
        run.update(run_changes or {})
        (prov / 'run.json').write_text(json.dumps(run))
        (prov / 'jobs.json').write_text(json.dumps({'jobs': [{'id': JOB_ID, 'name': 'Manually bounded council handover pilot',
                                                             'conclusion': 'success', 'started_at': 'a', 'completed_at': 'b'}]}))
        (prov / 'artifact.json').write_text(json.dumps({
            'id': ART_ID, 'name': f'council-pilot-{RUN_ID}-1', 'size_in_bytes': len(data), 'digest': f'sha256:{sha(data)}',
            'created_at': 'c', 'expires_at': 'd', 'workflow_run': {'id': RUN_ID, 'head_sha': self.head}}))
        values = {'PROFILE': 'explore', 'SEED_START': '1', 'SEEDS': '1', 'TICKS': '16'}
        values.update(log_inputs or {})
        (prov / 'pilot-job.log').write_text(''.join(f'2026-12-06T14:47:22.0Z   {k}: {v}\n' for k, v in values.items()))
        return data

    def record(self, decision='pending_review'):
        return intake.record(self.package, decision, None, None,
                             [{'role': 'operator', 'sha256': sha((self.package / 'artifact.zip').read_bytes())}],
                             {'criterion': {'status': 'pass', 'observation': 'test'}, 'statement': 'test'},
                             'test', repo=self.repo)

    def verify(self):
        return intake.verify(self.package, repo=self.repo)


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.f = Fixture(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def assertFails(self, pattern, call):
        with self.assertRaises(intake.IntakeError) as caught:
            call()
        self.assertRegex(str(caught.exception), pattern)

    def valid(self):
        self.f.build()
        self.f.record()

    # ---------------------------------------------------------------- positive

    def test_valid_package_records_and_verifies(self):
        self.valid()
        lines = self.f.verify()
        self.assertIn('decision pending_review', lines[0])
        self.assertEqual([line.split()[0] for line in lines[1:]], ['E1', 'E2', 'E3', 'E4', 'E5', 'E6', 'E7', 'E8'])
        record = json.loads((self.f.package / 'intake.json').read_text())
        self.assertEqual(record['class'], 'exploratory')
        self.assertEqual(len(record['cases']), 10)
        self.assertEqual(record['criteria']['E7']['status'], 'not_performed')

    def test_intake_json_is_written_once(self):
        self.valid()
        self.assertFails('written once', self.f.record)

    # ---------------------------------------------------------------- bytes and archive safety

    def test_flipped_byte_fails(self):
        self.valid()
        path = self.f.package / 'artifact.zip'
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 0x01
        path.write_bytes(bytes(data))
        self.assertFails('E1|ZIP|cannot read', self.f.verify)

    def zip_with(self, **kwargs):
        return lambda: intake.read_zip(self.f.zip_bytes(**kwargs))

    def test_parent_path_member_fails(self):
        self.assertFails('escapes', self.zip_with(extra=[('../x', b'x')]))

    def test_absolute_member_fails(self):
        self.assertFails('absolute', self.zip_with(extra=[('/x', b'x')]))

    def test_nested_member_fails(self):
        self.assertFails('inside a folder', self.zip_with(extra=[('folder/x', b'x')]))

    def test_repeated_member_fails(self):
        name = 'seed-1-A-retain_e_until_handoff.json'
        self.assertFails('repeated member', self.zip_with(extra=[(name, self.f.members[name])]))

    def test_encrypted_member_fails(self):
        # zipfile clears flag bits when writing, so set the "encrypted" bit in the bytes afterwards.
        data = bytearray(self.f.zip_bytes(extra=[('locked.json', b'{}')]))
        name = b'locked.json'
        for signature, flag_offset, name_offset in ((b'PK\x03\x04', 6, 30), (b'PK\x01\x02', 8, 46)):
            start = 0
            while (start := data.find(signature, start)) != -1:
                if data[start + name_offset:start + name_offset + len(name)] == name:
                    data[start + flag_offset] |= 0x01
                start += 4
        self.assertFails('encrypted', lambda: intake.read_zip(bytes(data)))

    def test_symlink_member_fails(self):
        info = zipfile.ZipInfo('link.json')
        info.external_attr = (0o120777 << 16)
        self.assertFails('regular file', self.zip_with(infos=[(info, b'target')]))

    def test_too_many_members_fails(self):
        extra = [(f'x{i}.json', b'{}') for i in range(intake.MAX_MEMBERS - len(self.f.members) - 2 + 1)]
        self.assertFails('members; at most 64', self.zip_with(extra=extra))

    def test_large_member_fails(self):
        self.assertFails('larger than 4 MiB', self.zip_with(extra=[('big.json', b'0' * (intake.MAX_MEMBER_BYTES + 1))]))

    # ---------------------------------------------------------------- coverage (E5)

    def test_listed_trace_absent_fails(self):
        members = dict(self.f.members)
        del members['seed-1-B-retain_e_until_handoff.json']
        self.f.build(self.f.zip_bytes(members=members))
        self.assertFails('absent from the ZIP: seed-1-B-retain_e_until_handoff.json', self.f.record)

    def test_extra_member_fails(self):
        self.f.build(self.f.zip_bytes(extra=[('notes.txt', b'x')]))
        self.assertFails(r"not listed in summary.json: \['notes.txt'\]", self.f.record)

    def test_missing_case_fails(self):
        summary = copy.deepcopy(self.f.summary)
        summary['cases'] = [c for c in summary['cases'] if c['maintenance_member'] != 'G' or c['policy'] != intake.POLICIES[0]]
        members = {k: v for k, v in self.f.members.items() if k != f'seed-1-G-{intake.POLICIES[0]}.json'}
        self.f.build(self.f.zip_bytes(members=members, summary=summary))
        self.assertFails(r"missing cases: \[\(1, 'G'", self.f.record)

    def test_repeated_case_fails(self):
        summary = copy.deepcopy(self.f.summary)
        twin = dict(summary['cases'][0], trace='twin.json', trace_sha256=sha(b'{}'))
        summary['cases'].append(twin)
        self.f.build(self.f.zip_bytes(summary=summary, extra=[('twin.json', b'{}')]))
        self.assertFails('repeated cases', self.f.record)

    def test_trace_digest_mismatch_fails(self):
        members = dict(self.f.members)
        members['seed-1-A-retain_e_until_handoff.json'] = b'{"changed": true}'
        self.f.build(self.f.zip_bytes(members=members))
        self.assertFails('does not match its trace_sha256', self.f.record)

    def test_summary_digest_mismatch_fails(self):
        receipt = dict(self.f.receipt, summary_sha256='0' * 64)
        self.f.build(self.f.zip_bytes(receipt=receipt))
        self.assertFails('summary_sha256', self.f.record)

    # ---------------------------------------------------------------- provenance, parameters and checks

    def test_receipt_run_id_differs_fails(self):
        self.f.build(self.f.zip_bytes(receipt=dict(self.f.receipt, run_id='123')))
        self.assertFails('E2: receipt run_id', self.f.record)

    def test_run_not_dispatched_fails(self):
        self.f.build(run_changes={'event': 'push'})
        self.assertFails('not workflow_dispatch', self.f.record)

    def test_source_not_in_history_fails(self):
        self.f.build(run_changes={'head_sha': '1' * 40})
        self.assertFails('E2|E3', self.f.record)

    def test_input_digest_mismatch_fails(self):
        receipt = dict(self.f.receipt, inputs={'pilot.go': '0' * 64})
        self.f.build(self.f.zip_bytes(receipt=receipt))
        self.assertFails('E3: input pilot.go', self.f.record)

    def test_parameters_differ_from_log_fails(self):
        self.f.build(log_inputs={'TICKS': '12'})
        self.assertFails('E4', self.f.record)

    def test_false_check_fails(self):
        summary = dict(self.f.summary, checks={'all_cases_checked': False})
        self.f.build(self.f.zip_bytes(summary=summary))
        self.assertFails(r"E6: checks not true: \['all_cases_checked'\]", self.f.record)

    def test_empty_checks_fails(self):
        summary = dict(self.f.summary, checks={})
        self.f.build(self.f.zip_bytes(summary=summary))
        self.assertFails('E6: summary.json has no checks', self.f.record)

    # ---------------------------------------------------------------- record consistency and decisions

    def edit_record(self, change):
        path = self.f.package / 'intake.json'
        record = json.loads(path.read_text())
        change(record)
        path.write_text(json.dumps(record))

    def test_retained_without_zip_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(decision='retained'))
        (self.f.package / 'artifact.zip').unlink()
        self.assertFails('requires artifact.zip', self.f.verify)

    def test_excluded_with_zip_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(decision='excluded'))
        self.assertFails('must not ship artifact.zip', self.f.verify)

    def test_retained_needs_two_digests(self):
        self.valid()
        self.edit_record(lambda r: r.update(decision='retained'))
        self.assertFails('two independent digests', self.f.verify)

    def test_unknown_class_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update({'class': 'confirmatory'}))
        self.assertFails('exploratory', self.f.verify)

    def test_edited_case_table_fails(self):
        self.valid()
        self.edit_record(lambda r: r['cases'][0].update(complete=False))
        self.assertFails('cases differ', self.f.verify)

    def test_e7_pass_with_wrong_digest_fails(self):
        self.valid()

        def change(record):
            record['criteria']['E7'] = {'status': 'pass', 'observation': 'claimed'}
            record['regeneration'] = {'summary_sha256': '0' * 64}
        self.edit_record(change)
        self.assertFails('E7 is recorded as pass', self.f.verify)

    def test_missing_provenance_fails(self):
        self.valid()
        (self.f.package / 'provenance' / 'pilot-job.log').unlink()
        self.assertFails('provenance/pilot-job.log', self.f.verify)


if __name__ == '__main__':
    unittest.main()
