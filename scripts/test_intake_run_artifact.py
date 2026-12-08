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
import sys
import tempfile
import unittest
from unittest import mock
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
        git(self.repo, 'init', '-q', '-b', 'main')
        git(self.repo, 'config', 'user.email', 'test@example.invalid')
        git(self.repo, 'config', 'user.name', 'test')
        (self.repo / '.github/workflows').mkdir(parents=True)
        (self.repo / '.github/workflows/experiments.yml').write_text('name: test\n')
        (self.repo / 'pilot.go').write_text('package main\n')
        git(self.repo, 'add', '.')
        git(self.repo, 'commit', '-q', '-m', 'source')
        self.head = git(self.repo, 'rev-parse', 'HEAD')
        self.package = self.root / f'council-pilot-{RUN_ID}'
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

    def build(self, zip_bytes=None, log_inputs=None, run_changes=None, job_changes=None, log_tail=None):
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
        job = {'id': JOB_ID, 'run_id': RUN_ID, 'run_attempt': 1, 'head_sha': run['head_sha'],
               'name': intake.PILOT_JOB, 'conclusion': 'success', 'started_at': 'a', 'completed_at': 'b'}
        job.update(job_changes or {})
        (prov / 'jobs.json').write_text(json.dumps({'jobs': [job]}))
        (prov / 'artifact.json').write_text(json.dumps({
            'id': ART_ID, 'name': f'council-pilot-{RUN_ID}-1', 'size_in_bytes': len(data), 'digest': f'sha256:{sha(data)}',
            'created_at': '2026-12-06T14:47:34Z', 'expires_at': '2026-12-20T14:47:32Z', 'workflow_run': {'id': RUN_ID, 'head_sha': run['head_sha']}}))
        values = {'PROFILE': 'explore', 'SEED_START': '1', 'SEEDS': '1', 'TICKS': '16'}
        values.update(log_inputs or {})
        log = ''.join(f'2026-12-06T14:47:22.0Z   {k}: {v}\n' for k, v in values.items())
        if log_tail is None:
            log_tail = (f'2026-12-06T14:47:34.1Z SHA256 digest of uploaded artifact is {sha(data)}\n'
                        f'2026-12-06T14:47:34.7Z Artifact council-pilot-{RUN_ID}-1 successfully finalized. Artifact ID {ART_ID}\n'
                        f'2026-12-06T14:47:34.7Z Artifact download URL: https://github.com/{intake.REPOSITORY}'
                        f'/actions/runs/{RUN_ID}/artifacts/{ART_ID}\n')
        (prov / 'pilot-job.log').write_text(log + log_tail)
        return data

    def digest_entry(self, role='operator'):
        return {'role': role, 'computed_at': '2026-12-06T22:52:35Z',
                'sha256': sha((self.package / 'artifact.zip').read_bytes()), 'how': 'sha256 of the downloaded bytes'}

    def regeneration(self, summary_sha256=None):
        summary_bytes = json.dumps(self.summary).encode()
        return {'command': 'python3 scripts/run_council_pilot.py --profile explore --seed-start 1 --seeds 1 --ticks 16 '
                           '--output-dir <temporary folder>',
                'source_commit': self.head, 'toolchain': intake.GO + ' linux/amd64', 'where': 'a test',
                'performed_at': '2026-12-06T22:53:17Z', 'summary_sha256': summary_sha256 or sha(summary_bytes),
                'observation': 'regenerated'}

    def record(self, decision='pending_review', regeneration=None, digests=None, superseded_by=None):
        return intake.record(self.package, decision, superseded_by, regeneration,
                             [self.digest_entry()] if digests is None else digests,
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
        self.assertFails('^E1: artifact.zip has|^E1: artifact.zip SHA-256', self.f.verify)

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

    def build_at(self, head):
        """A package whose run, job, artifact record and receipt all name `head`."""
        self.f.build(self.f.zip_bytes(receipt=dict(self.f.receipt, source_commit=head)), run_changes={'head_sha': head})

    def test_source_not_in_history_fails(self):
        self.build_at('1' * 40)
        self.assertFails(r'^E3: commit 1{40} is not in this clone', self.f.record)

    def test_source_not_on_main_fails(self):
        git(self.f.repo, 'checkout', '-q', '-b', 'side')
        (self.f.repo / 'other.txt').write_text('x\n')
        git(self.f.repo, 'add', '.')
        git(self.f.repo, 'commit', '-q', '-m', 'side')
        self.build_at(git(self.f.repo, 'rev-parse', 'HEAD'))
        self.assertFails(r'^E3: commit [0-9a-f]{40} is not an ancestor of main \(refs/heads/main\)', self.f.record)

    def test_symbolic_head_fails(self):
        self.build_at('HEAD')
        self.assertFails(r"^E2: run head_sha 'HEAD' is not a full commit ID", self.f.record)

    def test_no_main_branch_fails(self):
        git(self.f.repo, 'branch', '-m', 'main', 'upstream/main')
        self.f.build()
        self.assertFails('no main branch', self.f.record)
        rights = {'criterion': {'status': 'pass', 'observation': 'test'}, 'statement': 'test'}
        self.assertFails('must name a main branch', lambda: intake.record(
            self.f.package, 'pending_review', None, None, [self.f.digest_entry()], rights, 'test', repo=self.f.repo, ref='HEAD'))
        self.assertFails('does not name a commit', lambda: intake.record(
            self.f.package, 'pending_review', None, None, [self.f.digest_entry()], rights, 'test', repo=self.f.repo, ref='origin/main'))
        self.assertTrue(intake.record(self.f.package, 'pending_review', None, None, [self.f.digest_entry()], rights,
                                      'test', repo=self.f.repo, ref='upstream/main'))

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
        self.f.build()
        self.f.record(regeneration=self.f.regeneration())
        self.assertEqual(json.loads((self.f.package / 'intake.json').read_text())['criteria']['E7']['status'], 'pass')
        self.f.verify()
        self.edit_record(lambda r: r['regeneration'].update(summary_sha256='0' * 64))
        self.assertFails('E7 is recorded as pass but the regenerated summary digest differs', self.f.verify)

    def test_e7_fail_with_matching_digest_fails(self):
        self.f.build()
        self.f.record(regeneration=self.f.regeneration())
        self.edit_record(lambda r: r['criteria']['E7'].update(status='fail'))
        self.assertFails('E7 is recorded as fail but the regenerated summary digest equals', self.f.verify)

    def test_e7_mismatch_is_recorded_as_fail(self):
        self.f.build()
        out = self.f.record(regeneration=self.f.regeneration(summary_sha256='0' * 64))
        self.assertEqual(out['criteria']['E7']['status'], 'fail')
        self.f.verify()

    def test_e7_pass_without_regeneration_fails(self):
        self.valid()
        self.edit_record(lambda r: r['criteria'].update(E7={'status': 'pass', 'observation': 'claimed'}))
        self.assertFails('E7 without a regeneration block', self.f.verify)

    def test_regeneration_at_another_commit_fails(self):
        self.f.build()
        self.f.record(regeneration=self.f.regeneration())
        self.edit_record(lambda r: r['regeneration'].update(source_commit='2' * 40))
        self.assertFails('regeneration source_commit', self.f.verify)

    # ---------------------------------------------------------------- digests computed by people

    def test_retained_with_two_digests_verifies(self):
        self.valid()
        second = self.f.digest_entry('second editor')

        def change(record):
            record['decision'] = 'retained'
            record['artifact']['digest_computed_by'].append(second)
        self.edit_record(change)
        self.assertIn('decision retained', self.f.verify()[0])

    def test_retained_with_same_role_twice_fails(self):
        self.valid()

        def change(record):
            record['decision'] = 'retained'
            record['artifact']['digest_computed_by'].append(record['artifact']['digest_computed_by'][0])
        self.edit_record(change)
        self.assertFails('same role twice', self.f.verify)

    def test_retained_with_placeholder_digests_fails(self):
        self.valid()
        self.edit_record(lambda r: (r.update(decision='retained'), r['artifact'].update(digest_computed_by=['x', 'x'])))
        self.assertFails('digest_computed_by entry must hold', self.f.verify)

    def test_retained_with_string_digests_fails(self):
        self.valid()
        self.edit_record(lambda r: (r.update(decision='retained'), r['artifact'].update(digest_computed_by='ab')))
        self.assertFails('must be a list', self.f.verify)

    def test_wrong_second_digest_fails(self):
        self.valid()
        second = dict(self.f.digest_entry('second editor'), sha256='0' * 64)
        self.edit_record(lambda r: (r.update(decision='retained'), r['artifact']['digest_computed_by'].append(second)))
        self.assertFails("digest recorded by 'second editor' differs", self.f.verify)

    def test_pending_review_without_digest_fails(self):
        self.valid()
        self.edit_record(lambda r: r['artifact'].update(digest_computed_by=[]))
        self.assertFails('needs the operator digest', self.f.verify)

    def test_wrong_operator_digest_fails(self):
        self.valid()
        self.edit_record(lambda r: r['artifact']['digest_computed_by'][0].update(sha256='0' * 64))
        self.assertFails("digest recorded by 'operator' differs", self.f.verify)

    def test_record_refuses_invalid_context_before_writing(self):
        self.f.build()
        self.assertFails('needs the operator digest', lambda: self.f.record(digests=[]))
        self.assertFalse((self.f.package / 'intake.json').exists())

    # ---------------------------------------------------------------- every derived field is recomputed

    def test_edited_derived_fields_fail(self):
        edits = {
            'checks': lambda r: r['checks'].update(all_cases_checked=False),
            'negative_controls': lambda r: r['negative_controls'][0].update(rejected_before_proposal=False),
            'job': lambda r: r['job']['inputs_from_log']['SEEDS'].update(value='999'),
            'run': lambda r: r['run'].update(event='push'),
            'artifact': lambda r: r['artifact'].update(expires_at='2099-01-01T00:00:00Z'),
            'criteria': lambda r: r['criteria']['E5'].update(observation='made up'),
            'parameters': lambda r: r['parameters'].update(seeds=True),
        }
        for key, change in edits.items():
            with self.subTest(key=key):
                if (self.f.package / 'intake.json').exists():
                    (self.f.package / 'intake.json').unlink()
                self.valid()
                self.edit_record(change)
                self.assertFails(f'intake.json {key} differs from what the package recomputes', self.f.verify)

    def test_missing_rights_fails(self):
        self.valid()
        self.edit_record(lambda r: r.pop('rights'))
        self.assertFails(r"missing \['rights'\]", self.f.verify)

    def test_null_limits_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(limits=None))
        self.assertFails('limits must be a statement', self.f.verify)

    def test_unknown_key_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(finding='yes'))
        self.assertFails(r"keys \['finding'\] that decision \"pending_review\" does not allow", self.f.verify)

    def test_boolean_schema_version_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(schema_version=True))
        self.assertFails('schema_version', self.f.verify)

    def test_malformed_superseded_by_fails(self):
        self.valid()
        self.edit_record(lambda r: r.update(superseded_by={'run_id': '1'}))
        self.assertFails('superseded_by must be null', self.f.verify)

    # ---------------------------------------------------------------- job and log bound to the run

    def test_job_from_another_run_fails(self):
        self.f.build(job_changes={'run_id': RUN_ID + 1})
        self.assertFails('E2: the pilot job in jobs.json belongs to run', self.f.record)

    def test_no_pilot_job_fails(self):
        self.f.build()
        (self.f.package / 'provenance' / 'jobs.json').write_text('{"jobs": []}')
        self.assertFails('exactly one "Manually bounded council handover pilot" job', self.f.record)

    def test_log_without_upload_lines_fails(self):
        self.f.build(log_tail='')
        self.assertFails('E2: pilot-job.log must name exactly one uploaded artifact digest', self.f.record)

    def test_log_from_another_run_fails(self):
        self.f.build(log_tail=None)
        log = self.f.package / 'provenance' / 'pilot-job.log'
        log.write_text(log.read_text().replace(f'/runs/{RUN_ID}/', f'/runs/{RUN_ID + 1}/'))
        self.assertFails('E2: the artifact download URL', self.f.record)

    def test_log_with_another_digest_fails(self):
        self.f.build()
        log = self.f.package / 'provenance' / 'pilot-job.log'
        data = (self.f.package / 'artifact.zip').read_bytes()
        log.write_text(log.read_text().replace(sha(data), '0' * 64))
        self.assertFails('E2: the digest uploaded in pilot-job.log differs', self.f.record)

    def test_swapped_job_log_fails_after_recording(self):
        self.valid()
        log = self.f.package / 'provenance' / 'pilot-job.log'
        log.write_text(log.read_text().replace(f'Artifact ID {ART_ID}', f'Artifact ID {ART_ID + 1}'))
        self.assertFails('E2: the artifact finalized in pilot-job.log', self.f.verify)

    # ---------------------------------------------------------------- malformed input is reported, not raised

    def test_malformed_inputs_fail_cleanly(self):
        prov = self.f.package / 'provenance'
        cases = {
            'intake.json is a list': lambda: (self.f.package / 'intake.json').write_text('[]'),
            'intake.json is not UTF-8': lambda: (self.f.package / 'intake.json').write_bytes(b'\xff\xfe{}'),
            'criteria is a list': lambda: self.edit_record(lambda r: r.update(criteria=[])),
            'criterion is text': lambda: self.edit_record(lambda r: r['criteria'].update(E1='pass')),
            'no artifact block': lambda: self.edit_record(lambda r: r.pop('artifact')),
            'regeneration is text': lambda: self.edit_record(lambda r: r.update(regeneration='done')),
            'run.json is a list': lambda: (prov / 'run.json').write_text('[]'),
            'artifact.json without size': lambda: (prov / 'artifact.json').write_text(json.dumps(
                {k: v for k, v in json.loads((prov / 'artifact.json').read_text()).items() if k != 'size_in_bytes'})),
            'artifact.json without workflow run': lambda: (prov / 'artifact.json').write_text(json.dumps(
                dict(json.loads((prov / 'artifact.json').read_text()), workflow_run=None))),
            'log not UTF-8': lambda: (prov / 'pilot-job.log').write_bytes(b'\x80\x81'),
            'SEEDS is a word': lambda: (prov / 'pilot-job.log').write_text(
                (prov / 'pilot-job.log').read_text().replace('SEEDS: 1', 'SEEDS: three')),
            'run.json without actor': lambda: (prov / 'run.json').write_text(json.dumps(
                {k: v for k, v in json.loads((prov / 'run.json').read_text()).items() if k != 'actor'})),
        }
        for name, damage in cases.items():
            with self.subTest(name=name):
                for path in (self.f.package / 'intake.json',):
                    if path.exists():
                        path.unlink()
                self.valid()
                damage()
                with self.assertRaises(intake.IntakeError):
                    self.f.verify()

    def test_malformed_zip_contents_fail_cleanly(self):
        broken = {
            'summary is not JSON': {'summary.json': b'{not json'},
            'summary is a list': {'summary.json': b'[]'},
            'receipt is a list': {'receipt.json': b'[]'},
            'summary not UTF-8': {'summary.json': b'\x80\x81'},
        }
        for name, replace in broken.items():
            with self.subTest(name=name):
                members = dict(self.f.members)
                summary_bytes = json.dumps(self.f.summary).encode()
                members['summary.json'] = replace.get('summary.json', summary_bytes)
                members['receipt.json'] = replace.get('receipt.json', json.dumps(
                    dict(self.f.receipt, summary_sha256=sha(summary_bytes))).encode())
                buffer = io.BytesIO()
                with zipfile.ZipFile(buffer, 'w') as archive:
                    for member, data in members.items():
                        archive.writestr(member, data)
                self.f.build(buffer.getvalue())
                with self.assertRaises(intake.IntakeError):
                    self.f.record()

    def test_summary_without_cases_fails_cleanly(self):
        summary = {k: v for k, v in self.f.summary.items() if k != 'cases'}
        self.f.build(self.f.zip_bytes(summary=summary))
        self.assertFails('E5: summary.json cases must be a list', self.f.record)

    def test_case_without_seed_fails_cleanly(self):
        summary = copy.deepcopy(self.f.summary)
        del summary['cases'][0]['seed']
        self.f.build(self.f.zip_bytes(summary=summary))
        self.assertFails('malformed input: KeyError', self.f.record)

    def test_command_line_reports_without_traceback(self):
        self.valid()
        (self.f.package / 'intake.json').write_text('[]')
        result = subprocess.run([sys.executable, '-I', str(Path(intake.__file__)), 'verify', str(self.f.package),
                                 '--repo', str(self.f.repo)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stderr.startswith('intake check failed: '), result.stderr)
        self.assertNotIn('Traceback', result.stderr)

    # ---------------------------------------------------------------- records without a ZIP

    def write_without_zip(self, decision, criteria_status):
        self.valid()
        (self.f.package / 'artifact.zip').unlink()

        def change(record):
            record['decision'] = decision
            for key in ('job', 'parameters', 'inventory', 'cases', 'negative_controls', 'checks', 'regeneration'):
                record.pop(key)
            for key, status in criteria_status.items():
                record['criteria'][key]['status'] = status
            if decision == 'expired_before_intake':
                for key in ('bytes', 'sha256', 'digest_computed_by'):
                    record['artifact'].pop(key)
        self.edit_record(change)

    def test_excluded_with_a_failed_criterion_verifies(self):
        self.write_without_zip('excluded', {'E6': 'fail'})
        self.assertIn('decision excluded', self.f.verify()[0])

    def test_excluded_with_every_criterion_passing_fails(self):
        self.write_without_zip('excluded', {'E7': 'pass'})
        self.assertFails('needs at least one failed criterion', self.f.verify)

    def test_expired_cannot_record_e1(self):
        self.write_without_zip('expired_before_intake', {})
        self.assertFails(r"has no bytes, so \['E1', 'E4', 'E5', 'E6'\] must be not_performed", self.f.verify)

    def test_expired_with_another_run_fails(self):
        self.write_without_zip('expired_before_intake', {k: 'not_performed' for k in intake.CRITERIA})
        self.f.verify()
        self.edit_record(lambda r: r['run'].update(id=1))
        self.assertFails('run differs from provenance', self.f.verify)

    def test_missing_provenance_fails(self):
        self.valid()
        (self.f.package / 'provenance' / 'pilot-job.log').unlink()
        self.assertFails('provenance/pilot-job.log', self.f.verify)


    def test_expired_with_bogus_provenance_fails(self):
        self.write_without_zip('expired_before_intake', {k: 'not_performed' for k in intake.CRITERIA})
        run_path = self.f.package / 'provenance' / 'run.json'
        run_path.write_text(json.dumps(dict(json.loads(run_path.read_text()), head_sha='HEAD')))
        self.edit_record(lambda r: r['run'].update(head_sha='HEAD'))
        self.assertFails("head_sha 'HEAD' is not a full commit ID", self.f.verify)

    def test_expired_carrying_zip_blocks_fails(self):
        self.write_without_zip('expired_before_intake', {k: 'not_performed' for k in intake.CRITERIA})
        self.edit_record(lambda r: r.update(inventory=[{'name': 'x', 'bytes': 1, 'sha256': 'f' * 64}]))
        self.assertFails(r"keys \['inventory'\] that decision", self.f.verify)

    def test_excluded_cannot_record_e7_pass(self):
        self.write_without_zip('excluded', {'E6': 'fail', 'E7': 'pass'})
        self.assertFails('E7 cannot be recorded as pass', self.f.verify)

    def test_excluded_with_wrong_digest_fails(self):
        self.write_without_zip('excluded', {'E6': 'fail'})
        self.edit_record(lambda r: r['artifact']['digest_computed_by'][0].update(sha256='0' * 64))
        self.assertFails("digest recorded by 'operator' differs", self.f.verify)

    # ---------------------------------------------------------------- second review round

    def test_package_folder_named_after_another_run_fails(self):
        self.valid()
        moved = self.f.package.with_name('council-pilot-1')
        self.f.package.rename(moved)
        self.f.package = moved
        self.assertFails("folder is named 'council-pilot-1', not council-pilot-900001", self.f.verify)

    def test_artifact_named_after_another_run_fails(self):
        self.f.build()
        path = self.f.package / 'provenance' / 'artifact.json'
        path.write_text(json.dumps(dict(json.loads(path.read_text()), name='council-pilot-1-1')))
        self.assertFails("E2: the artifact is named 'council-pilot-1-1'", self.f.record)

    def test_superseded_by_own_run_fails(self):
        self.f.build()
        self.assertFails('superseded by its own run',
                         lambda: self.f.record(superseded_by={'run_id': RUN_ID, 'reason': 'self'}))
        self.assertFalse((self.f.package / 'intake.json').exists())

    def test_corrections_are_accepted_and_checked(self):
        self.valid()
        self.edit_record(lambda r: r.update(corrections=[{'date': '2026-12-11', 'change': 'second editor reviewed'}]))
        self.f.verify()
        self.edit_record(lambda r: r.update(corrections=[{'date': 'soon', 'change': 'x'}]))
        self.assertFails('corrections must be a list', self.f.verify)

    def test_e7_not_performed_may_say_why(self):
        self.valid()
        self.edit_record(lambda r: r['criteria']['E7'].update(observation='not performed: Go 1.27.4 was unavailable'))
        self.f.verify()

    def test_regeneration_with_other_parameters_fails(self):
        self.f.build()
        regeneration = self.f.regeneration()
        regeneration['command'] = regeneration['command'].replace('--seeds 1', '--seeds 40')
        self.assertFails('regeneration command parameters differ', lambda: self.f.record(regeneration=regeneration))

    def test_regeneration_with_other_go_fails(self):
        self.f.build()
        regeneration = dict(self.f.regeneration(), toolchain='go1.19 darwin/arm64')
        self.assertFails('toolchain must start with go1.27.4', lambda: self.f.record(regeneration=regeneration))

    def test_impossible_or_early_times_fail(self):
        self.f.build()
        self.assertFails('not a valid UTC time',
                         lambda: self.f.record(digests=[dict(self.f.digest_entry(), computed_at='1999-13-45T25:61:61Z')]))
        self.assertFails('dated before the artifact existed',
                         lambda: self.f.record(digests=[dict(self.f.digest_entry(), computed_at='2026-01-01T00:00:00Z')]))
        self.assertFails('performed_at is before the run',
                         lambda: self.f.record(regeneration=dict(self.f.regeneration(), performed_at='2000-01-01T00:00:00Z')))

    def test_role_differing_only_in_case_or_space_is_the_same_role(self):
        self.valid()
        copy_ = dict(self.f.digest_entry(), role='Operator ')
        self.edit_record(lambda r: (r.update(decision='retained'), r['artifact']['digest_computed_by'].append(copy_)))
        self.assertFails('same role twice', self.f.verify)

    def test_annotated_tag_is_not_a_commit(self):
        git(self.f.repo, 'tag', '-a', 'v1', '-m', 'tag')
        tag = git(self.f.repo, 'rev-parse', 'v1')
        self.build_at(tag)
        self.assertFails(r'E3: [0-9a-f]{40} is a tag, not a commit', self.f.record)

    def test_not_a_git_repository_fails(self):
        self.valid()
        self.assertFails('is not a git repository', lambda: intake.verify(self.f.package, repo=self.f.root))

    def deep(self, depth=200000):
        return '[' * depth + ']' * depth

    def test_deeply_nested_json_fails_cleanly(self):
        for target in ('intake.json', 'provenance/run.json'):
            with self.subTest(target=target):
                if (self.f.package / 'intake.json').exists():
                    (self.f.package / 'intake.json').unlink()
                self.valid()
                (self.f.package / target).write_text(self.deep())
                self.assertFails('nested too deeply', self.f.verify)

    def test_deeply_nested_summary_fails_cleanly(self):
        members = dict(self.f.members, **{'summary.json': self.deep().encode(), 'receipt.json': b'{}'})
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, data in members.items():
                archive.writestr(name, data)
        self.f.build(buffer.getvalue())
        self.assertFails('nested too deeply', self.f.record)

    def test_corrupt_deflate_member_fails_cleanly(self):
        data = bytearray(self.f.zip_bytes())
        start = data.find(b'PK\x03\x04')
        name_length, extra_length = int.from_bytes(data[start + 26:start + 28], 'little'), int.from_bytes(data[start + 28:start + 30], 'little')
        body = start + 30 + name_length + extra_length
        data[body:body + 16] = b'\xff' * 16
        self.f.build(bytes(data))
        self.assertFails("cannot read member|E1", self.f.record)
        self.assertFails("cannot read member", lambda: intake.read_zip(bytes(data)))

    def test_lzma_member_is_refused(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_LZMA) as archive:
            archive.writestr('x.json', b'{}')
        self.assertFails('compression method 14', lambda: intake.read_zip(buffer.getvalue()))

    def test_huge_seed_count_fails_cleanly(self):
        summary = dict(self.f.summary, seeds=999999999)
        receipt = dict(self.f.receipt, seeds=999999999)
        self.f.build(self.f.zip_bytes(summary=summary, receipt=receipt), log_inputs={'SEEDS': '999999999'})
        self.assertFails('999999999 seeds cannot fit', self.f.record)

    def test_symlinked_files_are_refused(self):
        self.valid()
        zip_path = self.f.package / 'artifact.zip'
        target = self.f.root / 'elsewhere.zip'
        zip_path.rename(target)
        zip_path.symlink_to(target)
        self.assertFails('symbolic link', self.f.verify)

    def test_difference_pointer_is_short(self):
        self.valid()
        self.edit_record(lambda r: r['cases'][3].update(complete=1))
        with self.assertRaises(intake.IntakeError) as caught:
            self.f.verify()
        self.assertIn('cases[3].complete is 1; the package gives true', str(caught.exception))
        self.assertLess(len(str(caught.exception)), 400)

    def test_record_rejects_malformed_context(self):
        self.f.build()
        self.assertFails('context rights must hold', lambda: intake.record(
            self.f.package, 'pending_review', None, None, [self.f.digest_entry()], 'rights', 'test', repo=self.f.repo))


# ---------------------------------------------------------------------------
# Bounded-dispatch intake (dispatch-check, dispatch-record, dispatch-verify), #129 C4 and #130 C9.

import os  # noqa: E402
import shutil  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

DISPATCH_RUN = 424242
DISPATCH_HEAD = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
DISPATCH_LEDGER = [sys.executable, '-I', str(ROOT / 'scripts/case_ledger.py')]
DISPATCH_PLAN = ['--study', 'selftest', '--profile', 'clean', '--shards', '2', '--ref', 'refs/heads/topic', '--run-id', str(DISPATCH_RUN)]


def dispatch_zip(folder, path):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for item in sorted(Path(folder).rglob('*')):
            if item.is_file():
                bundle.write(item, item.relative_to(folder).as_posix())


def dispatch_listing(zips):
    artifacts = []
    for i, path in enumerate(sorted(Path(zips).glob('*.zip')), start=1):
        raw = path.read_bytes()
        artifacts.append({'id': i, 'name': path.stem, 'size_in_bytes': len(raw), 'digest': 'sha256:' + hashlib.sha256(raw).hexdigest()})
    return {'total_count': len(artifacts), 'artifacts': artifacts}


class DispatchFixture(unittest.TestCase):
    """One real selftest dispatch, laid out as dispatch-collect saves it. Built once per test process."""
    source = None

    @classmethod
    def setUpClass(cls):
        if DispatchFixture.source is None:
            work = Path(tempfile.mkdtemp())
            folder = work / 'run'
            (folder / 'zips').mkdir(parents=True)
            env = {**os.environ, 'GITHUB_RUN_ID': str(DISPATCH_RUN), 'GITHUB_RUN_ATTEMPT': '1'}
            for shard in (0, 1):
                out = work / f'shard{shard}'
                subprocess.run([*DISPATCH_LEDGER, 'run-shard', *DISPATCH_PLAN, '--shard', str(shard), '--out', str(out)], env=env, check=True,
                               capture_output=True, cwd=ROOT)
                dispatch_zip(out, folder / 'zips' / f'bounded-{DISPATCH_RUN}-shard-{shard}-1.zip')
            # The workflow's aggregate job lists the shard artifacts, aggregates them, then uploads its own artifact.
            (work / 'shard-listing.json').write_text(json.dumps(dispatch_listing(folder / 'zips')))
            subprocess.run([*DISPATCH_LEDGER, 'aggregate', *DISPATCH_PLAN, '--zips', str(folder / 'zips'), '--artifacts', str(work / 'shard-listing.json'),
                            '--out', str(work / 'aggregate')], env=env, check=True, capture_output=True, cwd=ROOT)
            dispatch_zip(work / 'aggregate', folder / 'zips' / f'bounded-{DISPATCH_RUN}-aggregate-1.zip')
            (folder / 'artifacts.json').write_text(json.dumps(dispatch_listing(folder / 'zips')))
            run = {'id': DISPATCH_RUN, 'run_attempt': 1, 'event': 'workflow_dispatch', 'path': intake.DISPATCH_WORKFLOW,
                   'head_sha': DISPATCH_HEAD, 'created_at': '2026-12-08T10:00:00Z', 'display_title': 'bounded selftest/clean shards=2 ',
                   'triggering_actor': {'login': 'owner', 'type': 'User'},
                   'repository': {'full_name': intake.REPOSITORY, 'owner': {'login': 'owner'}}}
            (folder / 'run.json').write_text(json.dumps(run))
            (folder / 'jobs.json').write_text(json.dumps({'total_count': 0, 'jobs': []}))
            (folder / 'runs.json').write_text(json.dumps({'total_count': 1, 'workflow_runs': [run]}))
            DispatchFixture.source = work

    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)
        self.folder = self.work / 'run'
        shutil.copytree(DispatchFixture.source / 'run', self.folder)

    def check(self):
        return intake.dispatch_check(self.folder, ROOT, None)

    def refused(self, label):
        with self.assertRaises(intake.IntakeError) as caught:
            self.check()
        self.assertIn(label, str(caught.exception))
        return str(caught.exception)


class DispatchCheckTests(DispatchFixture):
    def test_a_complete_run_passes_every_check(self):
        result = self.check()
        self.assertEqual(sorted(result['checks']), ['D1', 'D2', 'D3', 'D5', 'D9'])
        self.assertIn('planned 8 = completed 8 + censored 0', result['checks']['D3'])

    def test_d1_refuses_another_event_workflow_or_a_bot(self):
        for field, value in (('event', 'push'), ('path', '.github/workflows/experiments.yml'),
                             ('triggering_actor', {'login': 'bot', 'type': 'Bot'})):
            with self.subTest(field):
                run = json.loads((self.folder / 'run.json').read_text())
                original = run[field]
                run[field] = value
                (self.folder / 'run.json').write_text(json.dumps(run))
                self.refused('D1')
                run[field] = original
                (self.folder / 'run.json').write_text(json.dumps(run))

    def test_d2_refuses_a_zip_that_differs_from_the_api_digest(self):
        victim = next((self.folder / 'zips').glob('*shard-0-1.zip'))
        victim.write_bytes(victim.read_bytes() + b'\0')
        self.refused('D2')

    def test_d2_refuses_a_partial_listing(self):
        artifacts = json.loads((self.folder / 'artifacts.json').read_text())
        artifacts['total_count'] += 1
        (self.folder / 'artifacts.json').write_text(json.dumps(artifacts))
        self.refused('D2')

    def tamper_aggregate(self, name, change):
        path = next((self.folder / 'zips').glob('*aggregate-1.zip'))
        with zipfile.ZipFile(path) as bundle:
            members = {info.filename: bundle.read(info) for info in bundle.infolist()}
        members[name] = change(members[name])
        with zipfile.ZipFile(path, 'w') as bundle:
            for member, data in members.items():
                bundle.writestr(member, data)
        artifacts = dispatch_listing(self.folder / 'zips')
        (self.folder / 'artifacts.json').write_text(json.dumps(artifacts))

    def test_d3_refuses_an_aggregate_whose_summary_was_edited(self):
        self.tamper_aggregate('summary.json', lambda raw: raw.replace(b'"sum_of_values": 28', b'"sum_of_values": 29'))
        self.refused('D3')

    def test_d3_refuses_an_incomplete_accounting(self):
        def incomplete(raw):
            data = json.loads(raw)
            data.update(complete=False, missing=1)
            return json.dumps(data).encode()
        self.tamper_aggregate('accounting.json', incomplete)
        self.refused('D3')

    def test_d3_refuses_a_shard_ledger_row_changed_inside_a_valid_zip(self):
        # Re-zipped and re-listed, so D2 passes; the re-aggregation catches the forged row.
        path = next((self.folder / 'zips').glob('*shard-0-1.zip'))
        with zipfile.ZipFile(path) as bundle:
            members = {info.filename: bundle.read(info) for info in bundle.infolist()}
        name = next(m for m in members if m.startswith('ledger-shard-'))
        rows = [json.loads(line) for line in members[name].decode().splitlines()]
        rows[0]['output_sha256'] = '0' * 64
        members[name] = ''.join(json.dumps(row) + '\n' for row in rows).encode()
        with zipfile.ZipFile(path, 'w') as bundle:
            for member, data in members.items():
                bundle.writestr(member, data)
        (self.folder / 'artifacts.json').write_text(json.dumps(dispatch_listing(self.folder / 'zips')))
        self.refused('D3')

    def test_record_then_verify(self):
        out, checks = intake.dispatch_record(self.folder, self.work / 'record' / str(DISPATCH_RUN), ROOT, None)
        names = sorted(p.relative_to(out).as_posix() for p in out.rglob('*') if p.is_file())
        self.assertEqual(names, ['accounting.json', 'attempts.jsonl', 'intake.json', 'ledger.jsonl', 'outcomes.jsonl',
                                 'provenance/artifacts.json', 'provenance/jobs.json', 'provenance/run.json',
                                 'provenance/runs.json', 'receipt.json'])
        intake_record = json.loads((out / 'intake.json').read_text())
        self.assertEqual(intake_record['decision'], 'pending_review')
        self.assertIn('no second editor exists', intake_record['note'])
        self.assertTrue(intake_record['note'].startswith('Owner review pending'), intake_record['note'])
        self.assertNotIn('Reviewed by', intake_record['note'])
        self.assertTrue(intake.dispatch_verify(out, ROOT, None))
        (out / 'outcomes.jsonl').write_text('')
        with self.assertRaises(intake.IntakeError):
            intake.dispatch_verify(out, ROOT, None)

    def test_record_refuses_an_existing_folder_and_needs_out_for_non_confirm_runs(self):
        with self.assertRaisesRegex(intake.IntakeError, 'needs --out'):
            intake.dispatch_record(self.folder, None, ROOT, None)
        (self.work / 'taken').mkdir()
        with self.assertRaisesRegex(intake.IntakeError, 'already exists'):
            intake.dispatch_record(self.folder, self.work / 'taken', ROOT, None)


class ConfirmRuleTests(unittest.TestCase):
    """D6 to D8 on fabricated API records."""
    digest, freeze = 'd' * 64, 'f' * 40

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.run = {'id': 9, 'created_at': '2026-12-08T10:00:00Z', 'display_title': f'bounded validator-return/confirm shards=4 {self.digest}'}
        self.plan = {'study_header': {'freeze_commit': self.freeze}, 'protocol': {'sha256': self.digest}}
        self.write('freeze-commit.json', {'sha': self.freeze, 'committer': {'login': 'web-flow'},
                                          'commit': {'verification': {'verified': True}}})
        self.write('go-ahead.json', {'id': 1, 'user': {'login': 'owner'}, 'created_at': '2026-12-08T09:00:00Z',
                                     'updated_at': '2026-12-08T09:05:00Z',
                                     'issue_url': 'https://api.github.com/repos/onConsensus/website/issues/130',
                                     'performed_via_github_app': None,
                                     'body': f'C9 go-ahead: protocol {self.digest}, freeze commit {self.freeze}.'})
        self.write('runs.json', {'total_count': 1, 'workflow_runs': [self.run]})

    def write(self, name, value):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(value))

    def edit(self, name, **changes):
        data = json.loads((self.folder / name).read_text())
        data.update(changes)
        self.write(name, data)

    def checks(self):
        return intake.confirm_checks(self.folder, self.run, self.plan, 'owner')

    def test_good_records_pass(self):
        self.assertEqual(sorted(self.checks()), ['D6', 'D7', 'D8'])

    def test_d6_freeze_commit(self):
        for change in ({'committer': {'login': 'someone'}}, {'commit': {'verification': {'verified': False}}}, {'sha': 'e' * 40}):
            with self.subTest(change):
                self.setUp()
                self.edit('freeze-commit.json', **change)
                with self.assertRaisesRegex(intake.IntakeError, 'D6'):
                    self.checks()

    def test_d7_go_ahead(self):
        for change in ({'body': f'Go ahead, freeze commit {self.freeze}.'}, {'body': f'Go ahead, protocol {self.digest}.'},
                       {'user': {'login': 'someone'}}, {'created_at': '2026-12-08T11:00:00Z'},
                       {'updated_at': '2026-12-08T10:30:00Z'},
                       {'issue_url': 'https://api.github.com/repos/onConsensus/website/issues/129'},
                       {'performed_via_github_app': {'id': 1236702, 'slug': 'claude', 'name': 'Claude'}},
                       {'body': f'C9 go-ahead: protocol {self.digest}, freeze commit {self.freeze}.\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_'},
                       {'body': f'Go ahead: protocol {self.digest}, freeze commit {self.freeze}.'},
                       {'body': f'Status report.\nC9 go-ahead: protocol {self.digest}, freeze commit {self.freeze}.'}):
            with self.subTest(change):
                self.setUp()
                self.edit('go-ahead.json', **change)
                with self.assertRaisesRegex(intake.IntakeError, 'D7'):
                    self.checks()

    def test_d7_an_unedited_record_without_updated_at_passes(self):
        data = json.loads((self.folder / 'go-ahead.json').read_text())
        del data['updated_at']
        self.write('go-ahead.json', data)
        self.assertIn('last edited before the run', self.checks()['D7'])

    def test_d7_needs_the_app_field(self):
        data = json.loads((self.folder / 'go-ahead.json').read_text())
        del data['performed_via_github_app']
        self.write('go-ahead.json', data)
        with self.assertRaisesRegex(intake.IntakeError, 'D7: the go-ahead record lacks performed_via_github_app'):
            self.checks()

    def test_d7_leading_blank_lines_and_spaces_are_ignored(self):
        self.edit('go-ahead.json', body=f'\n  \n  C9 go-ahead\nprotocol {self.digest}, freeze commit {self.freeze}')
        self.assertIn('C9 go-ahead', self.checks()['D7'])


    def test_d8_one_shot(self):
        earlier = {**self.run, 'id': 8, 'created_at': '2026-12-08T09:30:00Z'}
        self.write('runs.json', {'total_count': 2, 'workflow_runs': [self.run, earlier]})
        self.write('earlier/8.jobs.json', {'jobs': [{'name': 'plan', 'started_at': '2026-12-08T09:30:05Z'},
                                                     {'name': 'shard (0)', 'started_at': None}]})
        self.assertIn('1 earlier confirm run', self.checks()['D8'])
        self.write('earlier/8.jobs.json', {'jobs': [{'name': 'shard (0)', 'started_at': '2026-12-08T09:31:00Z'}]})
        with self.assertRaisesRegex(intake.IntakeError, 'D8: earlier confirm run 8 started a shard'):
            self.checks()
        self.edit('runs.json', total_count=3)
        with self.assertRaisesRegex(intake.IntakeError, 'partial'):
            self.checks()


class ConfirmRuleTableTests(unittest.TestCase):
    """The rules are per study and profile. validator-return/confirm keeps exactly the values that were constants."""

    def test_validator_return_keeps_its_rule(self):
        rule = intake.CONFIRM_RULES[0]
        self.assertEqual((rule.study, rule.profile, rule.folder, rule.issue, rule.prefix, rule.record_dir, rule.title),
                         ('validator-return', 'confirm', 'methodology/experiment-validator-return', 130, 'C9 go-ahead',
                          'confirmation', 'bounded validator-return/confirm '))
        self.assertEqual((intake.CONFIRM_TITLE, intake.STUDY_FOLDER, intake.GO_AHEAD_PREFIX),
                         ('bounded validator-return/confirm ', 'methodology/experiment-validator-return', 'C9 go-ahead'))
        plan = {'study': 'validator-return', 'profile': 'confirm', 'class': 'confirmatory'}
        self.assertEqual(intake.default_record_folder(plan, {'id': 7}, ROOT),
                         ROOT / 'methodology/experiment-validator-return/confirmation/7')

    def test_every_rule_is_a_confirmatory_profile_with_its_protocol(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import case_ledger
        for rule in intake.CONFIRM_RULES:
            with self.subTest(rule.study):
                profile = case_ledger.ALLOWLIST[(rule.study, rule.profile)]
                self.assertEqual((profile.klass, profile.protocol, profile.main_only),
                                 ('confirmatory', f'{rule.folder}/protocol/v1.json', True))
        confirmatory = {key for key, profile in case_ledger.ALLOWLIST.items() if profile.klass == 'confirmatory'}
        self.assertEqual(confirmatory, {(r.study, r.profile) for r in intake.CONFIRM_RULES})

    def test_apportionment_ties_sweep_records_under_sweep(self):
        plan = {'study': 'apportionment-ties', 'profile': 'sweep', 'class': 'confirmatory'}
        self.assertEqual(intake.default_record_folder(plan, {'id': 7}, ROOT),
                         ROOT / 'methodology/experiment-apportionment-ties/sweep/7')
        for other in ({**plan, 'profile': 'subgrid', 'class': 'regression'}, {**plan, 'study': 'selftest'}):
            with self.subTest(other), self.assertRaisesRegex(intake.IntakeError, 'needs --out'):
                intake.default_record_folder(other, {'id': 7}, ROOT)

    def test_a_run_name_and_plan_must_agree(self):
        run = {'display_title': 'bounded apportionment-ties/sweep shards=4 ' + 'd' * 64}
        self.assertEqual(intake.confirm_rule(run).issue, 131)
        self.assertEqual(intake.confirm_rule(run, {'study': 'apportionment-ties', 'profile': 'sweep'}).issue, 131)
        with self.assertRaisesRegex(intake.IntakeError, 'but the plan is for validator-return/confirm'):
            intake.confirm_rule(run, {'study': 'validator-return', 'profile': 'confirm'})
        with self.assertRaisesRegex(intake.IntakeError, 'no confirm rules for selftest/clean'):
            intake.confirm_rule(run, {'study': 'selftest', 'profile': 'clean'})
        with self.assertRaisesRegex(intake.IntakeError, 'no confirm rules for a run named'):
            intake.confirm_rule({'display_title': 'bounded apportionment-ties/subgrid shards=2 '})


class SweepConfirmRuleTests(ConfirmRuleTests):
    """D6 to D8 for apportionment-ties/sweep on fabricated API records: the same guards as validator-return's,
    on #131 with "Sweep go-ahead". It re-runs the ConfirmRuleTests cases against the sweep; the cases whose bodies
    begin "C9 go-ahead" are overridden below, so each guard is exercised with a "Sweep go-ahead" body."""

    def setUp(self):
        super().setUp()
        self.run = {'id': 9, 'created_at': '2026-12-08T10:00:00Z',
                    'display_title': f'bounded apportionment-ties/sweep shards=4 {self.digest}'}
        self.plan = {'study': 'apportionment-ties', 'profile': 'sweep', 'study_header': {'freeze_commit': self.freeze},
                     'protocol': {'sha256': self.digest}}
        self.edit('go-ahead.json', issue_url='https://api.github.com/repos/onConsensus/website/issues/131',
                  body=f'Sweep go-ahead: protocol {self.digest}, freeze commit {self.freeze}.')
        self.write('runs.json', {'total_count': 1, 'workflow_runs': [self.run]})

    def test_d7_leading_blank_lines_and_spaces_are_ignored(self):
        self.edit('go-ahead.json', body=f'\n  \n  Sweep go-ahead\nprotocol {self.digest}, freeze commit {self.freeze}')
        self.assertIn('begins "Sweep go-ahead"', self.checks()['D7'])

    def test_d7_go_ahead(self):
        good = f'Sweep go-ahead: protocol {self.digest}, freeze commit {self.freeze}.'
        footer = f'{good}\n\n---\n_Generated by [Claude Code](https://claude.ai/code)_'
        for change, message in (({'body': f'Go ahead, freeze commit {self.freeze}.'}, 'protocol digest'),
                                ({'body': f'Sweep go-ahead: protocol {self.digest}.'}, 'freeze commit'),
                                ({'user': {'login': 'someone'}}, 'by someone'),
                                ({'created_at': '2026-12-08T11:00:00Z'}, 'predate'),
                                ({'updated_at': '2026-12-08T10:30:00Z'}, 'edited after'),
                                ({'issue_url': 'https://api.github.com/repos/onConsensus/website/issues/129'}, 'not on #131'),
                                ({'performed_via_github_app': {'id': 1236702, 'slug': 'claude', 'name': 'Claude'}}, 'GitHub App'),
                                ({'body': footer}, 'footer'),
                                ({'body': f'Go ahead: protocol {self.digest}, freeze commit {self.freeze}.'}, 'first line'),
                                ({'body': f'Status report.\n{good}'}, 'first line')):
            with self.subTest(change):
                self.setUp()
                self.edit('go-ahead.json', **change)
                with self.assertRaisesRegex(intake.IntakeError, f'D7: .*{message}'):
                    self.checks()

    def test_d7_the_footer_guard_itself_refuses_a_sweep_go_ahead(self):
        # The body's first line is a valid "Sweep go-ahead", so only the footer guard can refuse it.
        self.edit('go-ahead.json', body=f'Sweep go-ahead: protocol {self.digest}, freeze commit {self.freeze}.\n\n'
                                        f'---\n_Generated by [Claude Code](https://claude.ai/code)_')
        with self.assertRaisesRegex(intake.IntakeError, 'D7: the go-ahead comment carries a session'):
            self.checks()
        with mock.patch.object(intake, 'SESSION_FOOTER', 'a string that never matches'):
            self.assertIn('D7', self.checks())

    def test_a_go_ahead_quoting_an_older_freeze_commit_is_refused_once_the_freeze_moves(self):
        # A method file changed after the go-ahead: the plan's freeze commit moved, so a fresh go-ahead is needed.
        moved = 'e' * 40
        self.plan['study_header'] = {'freeze_commit': moved}
        self.edit('freeze-commit.json', sha=moved)
        with self.assertRaisesRegex(intake.IntakeError, 'D7: the go-ahead comment does not quote the freeze commit'):
            self.checks()
        self.edit('go-ahead.json', body=f'Sweep go-ahead: protocol {self.digest}, freeze commit {moved}.')
        self.assertIn('D7', self.checks())

    def test_d8_a_run_created_in_the_same_second_with_a_lower_id_is_earlier(self):
        same = {**self.run, 'id': 8}
        later = {**self.run, 'id': 10}
        self.write('runs.json', {'total_count': 3, 'workflow_runs': [self.run, same, later]})
        for other in (8, 10):
            self.write(f'earlier/{other}.jobs.json', {'jobs': [{'name': 'shard (0)', 'started_at': '2026-12-08T10:00:30Z'}]})
        with self.assertRaisesRegex(intake.IntakeError, 'D8: earlier confirm run 8 started a shard'):
            self.checks()
        # Seen from run 8, run 9 (same second, higher ID) and run 10 are not earlier.
        self.run = same
        self.assertIn('0 earlier confirm run', self.checks()['D8'])

    def test_good_records_name_131(self):
        checks = self.checks()
        self.assertIn('on #131', checks['D7'])

    def test_d7_refuses_the_other_studys_issue_or_prefix(self):
        for change, message in (({'issue_url': 'https://api.github.com/repos/onConsensus/website/issues/130'}, 'not on #131'),
                                ({'body': f'C9 go-ahead: protocol {self.digest}, freeze commit {self.freeze}.'},
                                 'does not begin with "Sweep go-ahead"')):
            with self.subTest(change):
                self.setUp()
                self.edit('go-ahead.json', **change)
                with self.assertRaisesRegex(intake.IntakeError, f'D7: .*{message}'):
                    self.checks()

    def test_d8_counts_only_earlier_runs_of_this_study_and_profile(self):
        def earlier(run_id, title):
            return {'id': run_id, 'created_at': '2026-12-08T09:30:00Z', 'display_title': title}
        others = [earlier(5, f'bounded validator-return/confirm shards=4 {self.digest}'),
                  earlier(6, f'bounded apportionment-ties/subgrid shards=2 '),
                  earlier(7, f'bounded apportionment-ties/sweep shards=4 {"e" * 64}')]
        self.write('runs.json', {'total_count': 4, 'workflow_runs': [self.run, *others]})
        self.assertIn('0 earlier confirm run', self.checks()['D8'])
        replication = earlier(8, f'bounded apportionment-ties/sweep shards=4 {self.digest}')
        self.write('runs.json', {'total_count': 5, 'workflow_runs': [self.run, *others, replication]})
        self.write('earlier/8.jobs.json', {'jobs': [{'name': 'shard (2)', 'started_at': '2026-12-08T09:31:00Z'}]})
        with self.assertRaisesRegex(intake.IntakeError, 'D8: earlier confirm run 8 started a shard'):
            self.checks()

    def test_a_plan_of_another_study_is_refused(self):
        self.plan['study'] = 'validator-return'
        self.plan['profile'] = 'confirm'
        with self.assertRaisesRegex(intake.IntakeError, 'but the plan is for validator-return/confirm'):
            self.checks()


class SweepRecordVerifyTests(unittest.TestCase):
    """dispatch-verify re-applies the sweep's D6 to D8 offline, from a synthetic committed record (no block is computed)."""
    digest, freeze = 'd' * 64, 'f' * 40

    def setUp(self):
        self.work = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.work)
        self.out = self.work / 'methodology/experiment-apportionment-ties/sweep/9'
        (self.out / 'provenance').mkdir(parents=True)
        run = {'id': 9, 'head_sha': DISPATCH_HEAD, 'created_at': '2026-12-08T10:00:00Z',
               'display_title': f'bounded apportionment-ties/sweep shards=4 {self.digest}'}
        rows = [{'case_id': f'w30-n3-h{h:02d}', 'status': 'completed', 'output_sha256': f'{h:064x}'} for h in range(3)]
        self.put('ledger.jsonl', ''.join(json.dumps(r) + '\n' for r in rows))
        self.put('outcomes.jsonl', ''.join(json.dumps({'case_id': r['case_id'], 'status': 'completed',
                                                        'trace_sha256': r['output_sha256']}) + '\n' for r in rows))
        self.put('accounting.json', json.dumps({'complete': True, 'plan_sha256': 'p' * 64, 'planned': 3}))
        self.put('receipt.json', json.dumps({'run_id': 9, 'head_sha': DISPATCH_HEAD, 'study': 'apportionment-ties',
                                             'profile': 'sweep', 'class': 'confirmatory', 'plan_sha256': 'p' * 64,
                                             'protocol': {'path': 'methodology/experiment-apportionment-ties/protocol/v1.json',
                                                          'sha256': self.digest}, 'freeze_commit': self.freeze}))
        self.put('provenance/run.json', json.dumps(run))
        self.put('provenance/runs.json', json.dumps({'total_count': 1, 'workflow_runs': [run]}))
        self.put('provenance/freeze-commit.json', json.dumps({'sha': self.freeze, 'committer': {'login': 'web-flow'},
                                                              'commit': {'verification': {'verified': True}}}))
        self.put('provenance/go-ahead.json', json.dumps({
            'id': 1, 'user': {'login': intake.OWNER_LOGIN}, 'created_at': '2026-12-08T09:00:00Z',
            'issue_url': 'https://api.github.com/repos/onConsensus/website/issues/131', 'performed_via_github_app': None,
            'body': f'Sweep go-ahead: protocol {self.digest}, freeze commit {self.freeze}.'}))

        # D5 (first-parent line of main) is checked elsewhere; here it holds by construction.
        # Kept so one test can stop just these two and run against the real git checks. The cleanup is registered
        # first and a patcher is listed only once started, so a failed start() leaks nothing.
        self.real = (intake.main_ref, intake.first_parent_of_main)
        self.patchers = []
        self.addCleanup(self.stop_patchers)
        for patch in (mock.patch.object(intake, 'main_ref', lambda repo, ref: 'refs/heads/main'),
                      mock.patch.object(intake, 'first_parent_of_main', lambda head, repo, ref: True)):
            patch.start()
            self.patchers.append(patch)

    def stop_patchers(self):
        while self.patchers:
            self.patchers.pop().stop()

    def put(self, name, text):
        (self.out / name).write_text(text)

    def test_a_good_record_verifies_and_a_go_ahead_on_130_does_not(self):
        lines = intake.dispatch_verify(self.out, ROOT, None)
        self.assertTrue(any(line.startswith('D7: ') and 'on #131' in line for line in lines), lines)
        go_ahead = json.loads((self.out / 'provenance/go-ahead.json').read_text())
        go_ahead['issue_url'] = go_ahead['issue_url'].replace('/131', '/130')
        self.put('provenance/go-ahead.json', json.dumps(go_ahead))
        with self.assertRaisesRegex(intake.IntakeError, 'D7: the go-ahead comment is not on #131'):
            intake.dispatch_verify(self.out, ROOT, None)

    def edit_json(self, name, **changes):
        data = json.loads((self.out / name).read_text())
        data.update(changes)
        self.put(name, json.dumps(data))

    def test_a_receipt_of_another_study_is_refused(self):
        self.edit_json('receipt.json', study='validator-return', profile='confirm')
        with self.assertRaisesRegex(intake.IntakeError,
                                    'the run is for apportionment-ties/sweep, but its receipt names validator-return/confirm'):
            intake.dispatch_verify(self.out, ROOT, None)

    def test_a_sweep_run_whose_receipt_is_not_confirmatory_is_refused(self):
        # Even with every go-ahead guard broken, a receipt claiming another class must not skip D6 to D8.
        self.edit_json('receipt.json', **{'class': 'regression'})
        self.edit_json('provenance/go-ahead.json', user={'login': 'someone'}, created_at='2026-12-08T11:00:00Z',
                       issue_url='https://api.github.com/repos/onConsensus/website/issues/130',
                       performed_via_github_app={'id': 1, 'slug': 'claude'})
        self.edit_json('provenance/freeze-commit.json', committer={'login': 'someone'})
        with self.assertRaisesRegex(intake.IntakeError,
                                    "the run is for apportionment-ties/sweep, but its receipt says class 'regression'"):
            intake.dispatch_verify(self.out, ROOT, None)

    def test_a_record_outside_the_rules_folder_is_refused(self):
        for place in ('methodology/experiment-validator-return/confirmation/9', 'elsewhere/sweep/9', 'sweep/9'):
            with self.subTest(place):
                moved = self.work / 'moved' / place
                shutil.copytree(self.out, moved)
                with self.assertRaisesRegex(intake.IntakeError, 'belong in methodology/experiment-apportionment-ties/sweep/9/'):
                    intake.dispatch_verify(moved, ROOT, None)

    def test_a_validator_return_record_placed_under_the_sweep_is_refused(self):
        run = json.loads((self.out / 'provenance/run.json').read_text())
        run['display_title'] = f'bounded validator-return/confirm shards=4 {self.digest}'
        self.put('provenance/run.json', json.dumps(run))
        self.edit_json('receipt.json', study='validator-return', profile='confirm')
        with self.assertRaisesRegex(intake.IntakeError, 'belong in methodology/experiment-validator-return/confirmation/9/'):
            intake.dispatch_verify(self.out, ROOT, None)

    def test_the_committed_validator_return_record_still_verifies(self):
        record = ROOT / 'methodology/experiment-validator-return/confirmation/47952445659'
        if not record.is_dir():
            self.skipTest('no committed validator-return confirmation record in this checkout')
        # A patch this class did not start must survive, which rules out mock.patch.stopall().
        other = mock.patch.object(intake, 'OWNER_LOGIN', 'someone-else')
        other.start()
        self.addCleanup(other.stop)
        self.stop_patchers()
        self.assertEqual(self.patchers, [])
        self.assertIs(intake.main_ref, self.real[0])
        self.assertIs(intake.first_parent_of_main, self.real[1])
        self.assertEqual(intake.OWNER_LOGIN, 'someone-else')
        other.stop()
        lines = intake.dispatch_verify(record, ROOT, None)
        self.assertTrue(lines[0].endswith('run 47952445659, 1088 cases, accounting complete'), lines)
        self.assertEqual([line.split(':')[0] for line in lines[1:]], ['D6', 'D7', 'D8'])


class GoAheadFixtureTests(unittest.TestCase):
    """D7 on the real #130 status comments (7478965419, the C7 freeze record; 7480812614, the C8 report) and on
    a fabricated accepted comment. Both real ones are by the owner's login, on #130, quote the digest and the
    freeze commit and predate a confirm run, so the older D7 accepted them; sessions posted them through the
    Claude GitHub App."""
    digest = '5c9b8ecffb4348d481ae56c6ea5ad718a22dbdb9df7d76e3758f0acefcb1d275'
    freeze = 'd9224619cba2c97393136c033e5b157cb2a72337'
    fixtures = ROOT / 'methodology/exploratory/d7-go-ahead-fixtures'

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.run = {'id': 9, 'created_at': '2026-12-31T00:00:00Z',
                    'display_title': f'bounded validator-return/confirm shards=4 {self.digest}'}
        self.plan = {'study_header': {'freeze_commit': self.freeze}, 'protocol': {'sha256': self.digest}}
        (self.folder / 'freeze-commit.json').write_text(json.dumps(
            {'sha': self.freeze, 'committer': {'login': 'web-flow'}, 'commit': {'verification': {'verified': True}}}))
        (self.folder / 'runs.json').write_text(json.dumps({'total_count': 1, 'workflow_runs': [self.run]}))

    def check(self, comment):
        (self.folder / 'go-ahead.json').write_text(json.dumps(comment))
        return intake.confirm_checks(self.folder, self.run, self.plan, intake.approver_or_owner(None))

    def test_status_comments_posted_by_sessions_are_refused(self):
        for name in ('rejected-7478965419.json', 'rejected-7480812614.json'):
            comment = json.loads((self.fixtures / name).read_text())
            with self.subTest(name):
                # What the older D7 checked holds for both.
                self.assertEqual(intake.OWNER_LOGIN, comment['user']['login'])
                self.assertIn(self.digest, comment['body'])
                self.assertIn(self.freeze, comment['body'])
                self.assertTrue(comment['issue_url'].endswith('/issues/130'))
                with self.assertRaisesRegex(intake.IntakeError, "D7: .*GitHub App 'claude'"):
                    self.check(comment)
                # Each newer guard refuses on its own.
                with self.assertRaisesRegex(intake.IntakeError, 'D7: .*footer'):
                    self.check({**comment, 'performed_via_github_app': None})
                body = comment['body'].replace(intake.SESSION_FOOTER, 'footer removed')
                with self.assertRaisesRegex(intake.IntakeError, 'D7: .*first line'):
                    self.check({**comment, 'performed_via_github_app': None, 'body': body})

    def test_a_typed_go_ahead_is_accepted(self):
        comment = json.loads((self.fixtures / 'accepted.json').read_text())
        self.assertIn('typed on github.com', self.check(comment)['D7'])

    def test_a_go_ahead_edited_after_the_run_is_refused(self):
        comment = json.loads((self.fixtures / 'edited-after-run.json').read_text())
        self.assertLess(comment['created_at'], self.run['created_at'])
        self.assertGreater(comment['updated_at'], self.run['created_at'])
        with self.assertRaisesRegex(intake.IntakeError, 'D7: the go-ahead comment was edited after the run was created'):
            self.check(comment)
        self.assertIn('last edited before the run', self.check({**comment, 'updated_at': comment['created_at']})['D7'])


class ApproverTests(unittest.TestCase):
    def test_the_default_approver_is_the_owner_in_people_json(self):
        people = json.loads((ROOT / '.github/research-desk/people.json').read_text())
        self.assertEqual(people['owner'], intake.OWNER_LOGIN)
        self.assertEqual('guillaumelauzier', intake.approver_or_owner(None))
        self.assertEqual('someone', intake.approver_or_owner('someone'))

    def test_the_cli_help_names_the_owner_not_the_repository_owner(self):
        out = subprocess.run([sys.executable, '-I', str(ROOT / 'scripts/intake_run_artifact.py'), 'dispatch-check', '--help'],
                             capture_output=True, text=True)
        self.assertEqual(0, out.returncode, out.stderr)
        self.assertIn('guillaumelauzier', ' '.join(out.stdout.split()))
        self.assertNotIn('repository owner', ' '.join(out.stdout.split()))


def tearDownModule():
    if DispatchFixture.source is not None:
        shutil.rmtree(DispatchFixture.source, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
