"""Tests for scripts/case_ledger.py: planning, sharding, the shard loop, the six aggregation rules and compare."""
import argparse
import dataclasses
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import case_ledger  # noqa: E402
import experiment_evidence  # noqa: E402

COMMIT = 'a' * 40
SCHEMA = json.loads((ROOT / 'methodology/schemas/case-ledger.schema.json').read_text())


def plan_args(study='selftest', profile='clean', shards=1, **extra):
    values = dict(study=study, profile=profile, shards=shards, seed_start=0, seeds=1, ticks=12, protocol_sha256='',
                  source_commit=COMMIT, ref='refs/heads/topic', run_id='4242')
    values.update(extra)
    return argparse.Namespace(**values)


def cli(*arguments):
    return ['--source-commit', COMMIT, '--ref', 'refs/heads/topic', '--run-id', '4242', *arguments]


def pilot_split_present():
    import run_council_pilot
    return hasattr(run_council_pilot, 'plan_cases')


class Workspace(unittest.TestCase):
    """Each distinct shard run happens once per test process; tests get private copies to tamper with."""
    cache = None

    @classmethod
    def setUpClass(cls):
        if Workspace.cache is None:
            Workspace.cache = (Path(tempfile.mkdtemp()), {})

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def run_shard(self, shard, shards=1, profile='clean', attempt=1, name=None):
        out = self.tmp / (name or f'a{attempt}-s{shard}-of{shards}-{profile}')
        store, runs = Workspace.cache
        key = (shard, shards, profile, attempt)
        if key not in runs:
            fresh = store / '-'.join(map(str, key))
            command = [sys.executable, str(ROOT / 'scripts/case_ledger.py'), 'run-shard',
                       *cli('--study', 'selftest', '--profile', profile, '--shards', str(shards),
                            '--shard', str(shard), '--attempt', str(attempt), '--out', str(fresh))]
            runs[key] = (fresh, subprocess.run(command, capture_output=True, text=True).returncode)
        shutil.copytree(runs[key][0], out)
        return out, runs[key][1]

    def aggregate(self, dirs, shards=1, profile='clean', name='agg', extra=()):
        out = self.tmp / name
        arguments = cli('--study', 'selftest', '--profile', profile, '--shards', str(shards), '--out', str(out), *extra)
        for item in dirs:
            arguments += ['--shard-dir', str(item)]
        with mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            code = case_ledger.main(['aggregate', *arguments])
        accounting = json.loads((out / 'accounting.json').read_text())
        return out, code, accounting

    def rows(self, directory, shard=0):
        return [json.loads(line) for line in (directory / f'ledger-shard-{shard}.jsonl').read_text().splitlines()]

    def write_rows(self, directory, rows, shard=0):
        (directory / f'ledger-shard-{shard}.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))


class PlanTests(unittest.TestCase):
    def test_shards_partition_the_plan_and_keep_pairs_together(self):
        for shards in (1, 2, 4):
            plan = case_ledger.build_plan(plan_args(profile='faults', shards=shards))
            per_shard = [{c['case_id'] for c in case_ledger.execution_order(plan, k)} for k in range(shards)]
            self.assertEqual(set().union(*per_shard), {c['case_id'] for c in plan['cases']})
            self.assertEqual(sum(map(len, per_shard)), len(plan['cases']))
            pairs = {}
            for case in plan['cases']:
                pairs.setdefault(case['pair_id'], set()).add(case['shard'])
            self.assertTrue(all(len(s) == 1 for s in pairs.values()))
            groups = [len({case_ledger.group_key(c) for c in plan['cases'] if c['shard'] == k}) for k in range(shards)]
            self.assertLessEqual(max(groups) - min(groups), 1)

    def test_shard_assignment_depends_only_on_the_plan(self):
        one = case_ledger.build_plan(plan_args(profile='faults', shards=4))
        two = case_ledger.build_plan(plan_args(profile='faults', shards=4))
        self.assertEqual(one['plan_sha256'], two['plan_sha256'])
        self.assertNotEqual(one['plan_sha256'], case_ledger.build_plan(plan_args(profile='faults', shards=2))['plan_sha256'])

    def test_hash_ordering_spreads_a_regular_grid_over_shards(self):
        cases = [{'case_id': f'g-{m}-d{d}-{arm}', 'pair_id': f'g-{m}-d{d}'} for m in 'ABCFG' for d in range(4) for arm in ('ret', 'keep')]
        case_ledger.assign_shards(cases, 4)
        delays_per_shard = [{c['case_id'].split('-')[2] for c in cases if c['shard'] == k} for k in range(4)]
        self.assertTrue(any(len(s) > 1 for s in delays_per_shard), 'every shard holds one delay level')

    def test_arm_order_alternates_from_pair_to_pair(self):
        plan = case_ledger.build_plan(plan_args(profile='faults'))
        order = [c['case_id'][-1] for c in case_ledger.execution_order(plan, 0)]
        self.assertEqual(order[:4], ['a', 'b', 'b', 'a'])

    def test_refusals_before_anything_runs(self):
        refusals = {
            'unknown study': plan_args(study='nope'),
            'unknown profile': plan_args(profile='nope'),
            '3 shards': plan_args(shards=3),
            '5 shards': plan_args(shards=5),
            'digest for a profile without protocol': plan_args(protocol_sha256='0' * 64),
        }
        for label, args in refusals.items():
            with self.subTest(label), self.assertRaises(ValueError):
                case_ledger.build_plan(args)

    def test_profile_maximum_and_size_ceiling(self):
        base = case_ledger.ALLOWLIST[('selftest', 'faults')]
        for label, profile in (('max cases', dataclasses.replace(base, max_cases=11)),
                               ('size estimate', dataclasses.replace(base, compressed_estimate=case_ledger.CEILING['compressed_bytes']))):
            with self.subTest(label), mock.patch.dict(case_ledger.ALLOWLIST, {('selftest', 'faults'): profile}):
                with self.assertRaises(ValueError):
                    case_ledger.build_plan(plan_args(profile='faults'))

    def test_protocol_binding_and_main_ref(self):
        path = 'methodology/schemas/README.md'
        digest = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
        registered = dataclasses.replace(case_ledger.ALLOWLIST[('selftest', 'clean')], protocol=path, main_only=True)
        with mock.patch.dict(case_ledger.ALLOWLIST, {('selftest', 'clean'): registered}):
            with self.assertRaisesRegex(ValueError, 'needs --protocol-sha256'):
                case_ledger.build_plan(plan_args(ref='refs/heads/main'))
            with self.assertRaisesRegex(ValueError, 'not the dispatched'):
                case_ledger.build_plan(plan_args(ref='refs/heads/main', protocol_sha256='0' * 64))
            with self.assertRaisesRegex(ValueError, 'only on refs/heads/main'):
                case_ledger.build_plan(plan_args(ref='refs/heads/topic', protocol_sha256=digest))
            plan = case_ledger.build_plan(plan_args(ref='refs/heads/main', protocol_sha256=digest))
        self.assertEqual(plan['protocol'], {'path': path, 'sha256': digest})
        unbound = case_ledger.build_plan(plan_args())
        self.assertNotEqual(plan['cases'][0]['params_sha256'], unbound['cases'][0]['params_sha256'])

    @unittest.skipUnless(pilot_split_present(), 'run_council_pilot.py split (plan_cases, summarize) not applied')
    def test_pilot_plan_keeps_the_pilot_bounds(self):
        plan = case_ledger.build_plan(plan_args(study='council-handover-pilot', profile='explore', seed_start=1, seeds=3, ticks=16, shards=4))
        self.assertEqual(len(plan['cases']), 33)
        self.assertEqual(sum(c['pair_id'] is None for c in plan['cases']), 3)
        for args in (plan_args(study='council-handover-pilot', profile='explore', seeds=9),
                     plan_args(study='council-handover-pilot', profile='explore', ticks=41),
                     plan_args(study='council-handover-pilot', profile='reference', ticks=16)):
            with self.subTest(args), self.assertRaises(ValueError):
                case_ledger.build_plan(args)


class ShardAndAggregateTests(Workspace):
    def clean_run(self, shards):
        dirs = [self.run_shard(k, shards)[0] for k in range(shards)]
        return self.aggregate(dirs, shards, name=f'agg-{shards}')

    def test_serial_and_sharded_runs_agree(self):
        results = {shards: self.clean_run(shards) for shards in (1, 2, 4)}
        for shards, (out, code, accounting) in results.items():
            self.assertEqual(code, 0, accounting['problems'])
            self.assertEqual((accounting['planned'], accounting['completed']), (8, 8))
        serial = results[1][0]
        for shards in (2, 4):
            self.assertEqual((serial / 'summary.json').read_bytes(), (results[shards][0] / 'summary.json').read_bytes())
            self.assertEqual(results[1][2]['canonical_ledger_sha256'], results[shards][2]['canonical_ledger_sha256'])
            with mock.patch('sys.stdout'):
                self.assertEqual(case_ledger.compare(serial, results[shards][0]), 0)

    def test_every_ledger_row_matches_the_case_ledger_schema(self):
        out, code, _ = self.clean_run(2)
        for line in (out / 'ledger.jsonl').read_text().splitlines():
            self.assertEqual(experiment_evidence.schema_errors(json.loads(line), SCHEMA), [])

    def test_planted_faults_are_accounted_for_and_do_not_stop_the_shard(self):
        out, code = self.run_shard(0, 1, 'faults')
        self.assertNotEqual(code, 0)
        agg, code, accounting = self.aggregate([out], 1, 'faults')
        self.assertEqual(code, 1)
        self.assertFalse((agg / 'summary.json').exists())
        plan = case_ledger.build_plan(plan_args(profile='faults'))
        kinds = {c['case_id']: c['params']['kind'] for c in plan['cases']}
        order = [c['case_id'] for c in case_ledger.execution_order(plan, 0)]
        lost = order.index(next(i for i in order if kinds[i] == 'lost_runner'))
        self.assertEqual(sorted(accounting['missing_ids']), sorted(order[lost:]))
        self.assertEqual(sorted(kinds[i] for i in accounting['failed_ids']), ['exit', 'invalid', 'timeout'])
        self.assertEqual([kinds[i] for i in accounting['censored_ids']], ['censored'])
        ran = [r['case_id'] for r in self.rows(out)]
        after_timeout = order[order.index(next(i for i in order if kinds[i] == 'timeout')) + 1]
        self.assertIn(after_timeout, ran, 'a timed-out case stopped the shard')
        self.assertTrue(any('rule 1' in p for p in accounting['problems']))
        self.assertEqual(accounting['planned'], sum(accounting[k] for k in ('completed', 'censored', 'failed', 'missing')))

    def test_rule_2_duplicate_case_in_one_attempt(self):
        out, _ = self.run_shard(0)
        rows = self.rows(out)
        self.write_rows(out, rows + rows[:1])
        _, code, accounting = self.aggregate([out])
        self.assertEqual(code, 1)
        self.assertTrue(any('rule 2' in p for p in accounting['problems']))

    def test_rule_2_same_case_in_two_shards_of_one_attempt(self):
        a, _ = self.run_shard(0, 2)
        b, _ = self.run_shard(1, 2)
        stolen = self.rows(b, shard=1)[0]
        self.write_rows(a, self.rows(a) + [stolen])
        _, code, accounting = self.aggregate([a, b], 2)
        self.assertEqual(code, 1)
        self.assertTrue(any('rule 2' in p or 'rule 4' in p for p in accounting['problems']))

    def second_attempt(self, first, mutate):
        second = self.tmp / 'second'
        shutil.copytree(first, second)
        header = json.loads((second / 'shard.json').read_text())
        header['attempt'] = 2
        (second / 'shard.json').write_text(json.dumps(header))
        rows = self.rows(second)
        for row in rows:
            row['attempt'] = 2
        self.write_rows(second, mutate(second, rows))
        return second

    def test_rule_3_two_attempts_disagree(self):
        first, _ = self.run_shard(0)

        def change(directory, rows):
            row = rows[0]
            case = next(c for c in case_ledger.build_plan(plan_args())['cases'] if c['case_id'] == row['case_id'])
            raw = b'{"censored": false, "value": %d, "x": 1}' % case['params']['value']
            (directory / 'outputs' / case['output']).write_bytes(raw)
            row['output_sha256'] = hashlib.sha256(raw).hexdigest()
            return [row]
        second = self.second_attempt(first, change)
        _, code, accounting = self.aggregate([first, second])
        self.assertEqual(code, 1)
        self.assertTrue(any('rule 3' in p for p in accounting['problems']))

    def test_rule_4_unplanned_wrong_shard_and_wrong_params(self):
        for label, mutate in (('unplanned', lambda r: r.update(case_id='selftest-p99-a')),
                              ('shard', lambda r: r.update(shard=3)),
                              ('params', lambda r: r.update(params_sha256='0' * 64))):
            with self.subTest(label):
                out, _ = self.run_shard(0, name=f'r4-{label}')
                rows = self.rows(out)
                mutate(rows[0])
                self.write_rows(out, rows)
                _, code, accounting = self.aggregate([out], name=f'agg-r4-{label}')
                self.assertEqual(code, 1)
                self.assertTrue(any('rule 4' in p for p in accounting['problems']), accounting['problems'])

    def test_rule_4_shard_from_another_plan_or_commit(self):
        out, _ = self.run_shard(0)
        header = json.loads((out / 'shard.json').read_text())
        header['source_commit'] = 'b' * 40
        (out / 'shard.json').write_text(json.dumps(header))
        _, code, accounting = self.aggregate([out])
        self.assertEqual(code, 1)
        self.assertTrue(any('rule 4' in p for p in accounting['problems']))

    def test_rule_5_output_bytes_do_not_match_the_row(self):
        out, _ = self.run_shard(0)
        victim = next((out / 'outputs').iterdir())
        victim.write_bytes(victim.read_bytes() + b' ')
        _, code, accounting = self.aggregate([out])
        self.assertEqual(code, 1)
        self.assertTrue(any('rule 5' in p for p in accounting['problems']))

    def zip_shard(self, directory, name):
        zips = self.tmp / 'zips'
        zips.mkdir(exist_ok=True)
        path = zips / f'{name}.zip'
        with zipfile.ZipFile(path, 'w') as bundle:
            for item in sorted(directory.rglob('*')):
                if item.is_file():
                    bundle.write(item, item.relative_to(directory).as_posix())
        return path

    def test_rule_5_and_6_api_digest_and_ceiling(self):
        out, _ = self.run_shard(0)
        path = self.zip_shard(out, 'bounded-4242-shard-0-1')
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        listing = self.tmp / 'artifacts.json'
        cases = {'good': (f'sha256:{digest}', path.stat().st_size, 0),
                 'rule 5': ('sha256:' + '0' * 64, path.stat().st_size, 1),
                 'rule 6': (f'sha256:{digest}', case_ledger.CEILING['compressed_bytes'], 1)}
        for label, (claimed, size, expected) in cases.items():
            with self.subTest(label):
                listing.write_text(json.dumps({'artifacts': [{'name': 'bounded-4242-shard-0-1', 'digest': claimed, 'size_in_bytes': size}]}))
                _, code, accounting = self.aggregate([], extra=('--zips', str(self.tmp / 'zips'), '--artifacts', str(listing)), name=f'agg-{label}')
                self.assertEqual(code, expected, accounting['problems'])
                if expected:
                    self.assertTrue(any(label in p for p in accounting['problems']), accounting['problems'])
                else:
                    self.assertTrue(accounting['within_ceiling'])

    def test_rule_6_uses_a_profiles_own_lower_ceiling(self):
        # A selftest profile carrying compressed_ceiling (no apportionment-ties data): the aggregate must apply it,
        # not the global CEILING. The ceiling equals the shard ZIP, so the aggregate's own ZIP pushes it over.
        out, _ = self.run_shard(0)
        path = self.zip_shard(out, 'bounded-4242-shard-0-1')
        listing = self.tmp / 'artifacts.json'
        listing.write_text(json.dumps({'artifacts': [{'name': 'bounded-4242-shard-0-1', 'size_in_bytes': path.stat().st_size,
                                                      'digest': 'sha256:' + hashlib.sha256(path.read_bytes()).hexdigest()}]}))
        extra = ('--zips', str(self.tmp / 'zips'), '--artifacts', str(listing))
        _, code, accounting = self.aggregate([], extra=extra, name='agg-global')
        self.assertEqual((code, accounting['within_ceiling']), (0, True), accounting['problems'])
        lower = dataclasses.replace(case_ledger.ALLOWLIST[('selftest', 'clean')], compressed_ceiling=path.stat().st_size)
        with mock.patch.dict(case_ledger.ALLOWLIST, {('selftest', 'clean'): lower}):
            _, code, accounting = self.aggregate([], extra=extra, name='agg-lower')
        self.assertEqual((code, accounting['within_ceiling']), (1, False))
        self.assertTrue(any('rule 6: ' in p and f'ceiling of {path.stat().st_size}' in p for p in accounting['problems']),
                        accounting['problems'])

    def test_a_timeout_may_be_replaced_but_a_deterministic_failure_may_not(self):
        for kind, expected in (('timeout', 0), ('exit', 1)):
            with self.subTest(kind):
                first, _ = self.run_shard(0, name=f'first-{kind}')
                rows = self.rows(first)
                target = rows[0]
                second = self.tmp / f'second-{kind}'
                shutil.copytree(first, second)
                header = json.loads((second / 'shard.json').read_text())
                header['attempt'] = 2
                (second / 'shard.json').write_text(json.dumps(header))
                retry = dict(target, attempt=2)
                self.write_rows(second, [retry])
                failed = dict(target, status='failed', output_sha256=None,
                              failure={'kind': kind, 'exit_code': None if kind == 'timeout' else 3, 'detail': ''})
                self.write_rows(first, [failed] + rows[1:])
                _, code, accounting = self.aggregate([first, second], name=f'agg-retry-{kind}')
                self.assertEqual(code, expected, accounting['problems'])
                self.assertEqual([r['case_id'] for r in accounting['replaced_or_retried']], [target['case_id']])
                if expected:
                    self.assertIn(target['case_id'], accounting['failed_ids'])

    def test_a_failure_repeated_in_a_later_attempt_is_not_reported_as_cleared(self):
        first, _ = self.run_shard(0, name='first-repeat')
        rows = self.rows(first)
        failed = dict(rows[0], status='failed', output_sha256=None, failure={'kind': 'exit', 'exit_code': 3, 'detail': ''})
        self.write_rows(first, [failed] + rows[1:])
        second = self.tmp / 'second-repeat'
        shutil.copytree(first, second)
        header = json.loads((second / 'shard.json').read_text())
        header['attempt'] = 2
        (second / 'shard.json').write_text(json.dumps(header))
        self.write_rows(second, [dict(failed, attempt=2)])
        _, code, accounting = self.aggregate([first, second], name='agg-repeat')
        self.assertEqual(code, 1)
        self.assertIn(rows[0]['case_id'], accounting['failed_ids'])
        self.assertFalse(any('cannot clear' in p for p in accounting['problems']), accounting['problems'])

    def test_variable_fields_do_not_enter_the_canonical_digest(self):
        out, _ = self.run_shard(0)
        rows = self.rows(out)
        base = case_ledger.canonical_ledger_sha256(rows)
        timing = [dict(r, variable={'elapsed_ms': 1, 'runner_name': 'elsewhere'}, shard=0, attempt=5) for r in rows]
        self.assertEqual(case_ledger.canonical_ledger_sha256(timing), base)
        changed = [dict(rows[0], output_sha256='0' * 64)] + rows[1:]
        self.assertNotEqual(case_ledger.canonical_ledger_sha256(changed), base)

    def test_compare_fails_on_one_differing_digest(self):
        left, code, _ = self.clean_run(1)
        right = self.tmp / 'right'
        shutil.copytree(left, right)
        rows = [json.loads(line) for line in (right / 'ledger.jsonl').read_text().splitlines()]
        rows[3]['output_sha256'] = '0' * 64
        case_ledger.write_jsonl(right / 'ledger.jsonl', rows)
        with mock.patch('sys.stderr'):
            self.assertEqual(case_ledger.compare(left, right), 1)

    def test_shard_stops_starting_cases_after_its_deadline(self):
        out = self.tmp / 'deadline'
        command = [sys.executable, str(ROOT / 'scripts/case_ledger.py'), 'run-shard',
                   *cli('--study', 'selftest', '--profile', 'clean', '--shard', '0', '--out', str(out), '--deadline-seconds', '0')]
        subprocess.run(command, capture_output=True, check=True)
        self.assertEqual(self.rows(out), [])
        _, code, accounting = self.aggregate([out])
        self.assertEqual((code, accounting['missing']), (1, 8))


class WorkflowShapeTests(unittest.TestCase):
    """Static checks of .github/workflows/bounded-dispatch.yml (standard library; no YAML parser in CI)."""
    text = (ROOT / '.github/workflows/bounded-dispatch.yml').read_text()

    def job(self, name):
        match = re.search(rf'^  {name}:\n(.*?)(?=^  [a-z_-]+:\n|\Z)', self.text.split('\njobs:\n', 1)[1], re.M | re.S)
        self.assertIsNotNone(match, name)
        return match.group(1)

    def test_only_manual_dispatch(self):
        triggers = re.search(r'^on:\n((?:  .*\n|\n)*?)(?=^\S)', self.text, re.M).group(1)
        self.assertEqual(re.findall(r'^  ([a-z_]+):', triggers, re.M), ['workflow_dispatch'])
        self.assertNotRegex(self.text, r'(?m)^\s*schedule:',
                            'No schedule until a manual run has produced a case whose outcome differs from its oracle or '
                            'its canonical-order twin, and that case is a checked-in regression fixture (#129).')

    def test_permissions_read_only_except_aggregate_reads_actions(self):
        self.assertRegex(self.text, r'(?m)^permissions:\n  contents: read\n')
        self.assertEqual(len(re.findall(r'actions: read', self.text)), 1)
        self.assertIn('actions: read', self.job('aggregate'))
        self.assertNotRegex(self.text, r'(?m)^\s*(contents|actions|packages|id-token|pull-requests): write')

    def test_every_action_is_pinned_to_a_commit(self):
        uses = re.findall(r'uses:\s*(\S+)', self.text)
        self.assertTrue(uses)
        for item in uses:
            self.assertRegex(item, r'^[\w.-]+/[\w.-]+@[0-9a-f]{40}$')

    def test_shard_matrix_bounds(self):
        shard = self.job('shard')
        self.assertIn('fail-fast: false', shard)
        self.assertIn('max-parallel: 2', shard)
        self.assertRegex(shard, r'timeout-minutes: 10\n')
        self.assertIn("bounded-${{ github.run_id }}-shard-${{ matrix.shard }}-${{ github.run_attempt }}", shard)
        self.assertRegex(shard, r'if: always\(\)\n\s+with:\n\s+name: bounded-')
        self.assertEqual([int(n) for n in re.findall(r"options: \['(\d)', '(\d)', '(\d)'\]", self.text)[0]],
                         list(case_ledger.SHARD_CHOICES))
        self.assertLessEqual(case_ledger.SHARD_DEADLINE_SECONDS, 8 * 60)
        for job in ('plan', 'aggregate'):
            self.assertRegex(self.job(job), r'timeout-minutes: 5\n')

    def test_one_run_at_a_time(self):
        self.assertRegex(self.text, r'(?m)^concurrency:\n  group: bounded-dispatch\n  cancel-in-progress: false\n')
        self.assertNotIn('queue:', self.text)

    def test_inputs_reach_commands_only_through_env(self):
        for block in re.findall(r'run: [|>]-?\n((?:\s{10,}.*\n)+)|run: (.*)\n', self.text):
            body = ''.join(block)
            self.assertNotIn('${{', body, body)

    def test_allowlist_choices_match_the_tool(self):
        studies = re.search(r'study:\n\s+type: choice\n\s+options: \[(.*?)\]', self.text).group(1).split(', ')
        profiles = re.search(r'profile:\n(?:\s+description:.*\n)?\s+type: choice\n\s+options: \[(.*?)\]', self.text).group(1).split(', ')
        self.assertEqual(set(studies), {study for study, _ in case_ledger.ALLOWLIST})
        self.assertEqual(set(profiles), {profile for _, profile in case_ledger.ALLOWLIST})

    def test_fetch_list_selects_this_runs_shards_of_every_attempt(self):
        listing = {'total_count': 4, 'artifacts': [
            {'id': 1, 'name': 'bounded-7-shard-0-1'}, {'id': 2, 'name': 'bounded-7-shard-0-2'},
            {'id': 3, 'name': 'bounded-7-aggregate-1'}, {'id': 4, 'name': 'bounded-8-shard-0-1'}]}
        with tempfile.NamedTemporaryFile('w', suffix='.json') as handle:
            json.dump(listing, handle)
            handle.flush()
            with mock.patch('sys.stdout', new=io.StringIO()) as printed:
                case_ledger.fetch_list(handle.name, '7')
            self.assertEqual(printed.getvalue().split(), ['1', 'bounded-7-shard-0-1', '2', 'bounded-7-shard-0-2'])
            listing['total_count'] = 200
            handle.seek(0)
            handle.truncate()
            json.dump(listing, handle)
            handle.flush()
            with self.assertRaisesRegex(ValueError, 'page through'):
                case_ledger.fetch_list(handle.name, '7')

    def test_one_page_of_a_longer_listing_is_refused_everywhere(self):
        page = [{'id': n, 'name': f'bounded-7-shard-{n}-1', 'size_in_bytes': 1} for n in range(100)]
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'artifacts.json'
            path.write_text(json.dumps({'total_count': 101, 'artifacts': page}))
            args = mock.Mock(zips=folder, artifacts=str(path), run_id='7')
            for read in (lambda: case_ledger.fetch_list(path, '7'),
                         lambda: case_ledger.read_sources(args, {}, [], folder)):
                with self.assertRaisesRegex(ValueError, 'holds 100 of 101 artifacts; page through'):
                    read()
            path.write_text(json.dumps(page))
            self.assertEqual(100, len(case_ledger.listed_artifacts(path)))


class PilotSplitTests(unittest.TestCase):
    """run_council_pilot.py's plan_cases and summarize reproduce an archived hosted run without Go."""
    package = ROOT / 'methodology/exploratory/council-pilot-47663300311/artifact.zip'

    def setUp(self):
        if not pilot_split_present():
            self.skipTest('run_council_pilot.py split (plan_cases, summarize) not applied')
        import run_council_pilot
        self.pilot = run_council_pilot

    def args(self, **values):
        base = dict(profile='explore', case='all', seed_start=1, seeds=3, ticks=16)
        base.update(values)
        return argparse.Namespace(**base)

    def test_plan_cases_lists_pairs_then_the_seed_control(self):
        planned = self.pilot.plan_cases(self.args())
        self.assertEqual(len(planned), 33)
        self.assertEqual(planned[:3], [(1, 'A', self.pilot.POLICIES[0]), (1, 'A', self.pilot.POLICIES[1]), (1, 'B', self.pilot.POLICIES[0])])
        self.assertEqual([p for p in planned if p[1] is None], [(1, None, None), (2, None, None), (3, None, None)])
        self.assertEqual(self.pilot.trace_name(2, None, None), 'seed-2-invalid-authorization.json')

    def test_summarize_reproduces_the_archived_summary_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(self.package) as bundle:
            bundle.extractall(folder)
            archived = (Path(folder) / 'summary.json').read_bytes()
            (Path(folder) / 'summary.json').unlink()
            summary = self.pilot.summarize(self.args(), Path(folder))
            self.pilot.dump(Path(folder) / 'summary.json', summary)
            self.assertEqual((Path(folder) / 'summary.json').read_bytes(), archived)

    def test_summarize_refuses_a_failed_semantic_control(self):
        with tempfile.TemporaryDirectory() as folder, zipfile.ZipFile(self.package) as bundle:
            bundle.extractall(folder)
            trace = Path(folder) / 'seed-1-F-retain_e_until_handoff.json'
            data = json.loads(trace.read_text())
            data['complete'] = False
            trace.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, 'semantic control failed'):
                self.pilot.summarize(self.args(), Path(folder))


class ValidatorReturnTests(unittest.TestCase):
    """The #130 profiles. The confirm path is tested with synthetic seeds only: the registered held-out orders
    are derived and run in the one confirmation dispatch, never here."""
    digest = hashlib.sha256((ROOT / 'methodology/experiment-validator-return/protocol/v1.json').read_bytes()).hexdigest()

    def synthetic(self):
        real = case_ledger.ValidatorReturn.module

        def module(adapter, name):
            loaded = real(adapter, name)
            if name == 'cases':
                seeds = {'h1': 7, 'h2': 11}
                loaded.confirm_plan = lambda digest, ref, source: {
                    'freeze_commit': 'f' * 40, 'block_seeds': seeds,
                    'runs': [run for block in loaded.HELD_OUT for run in loaded.plan(block, seeds[block])]}
            return loaded
        return mock.patch.object(case_ledger.ValidatorReturn, 'module', module)

    def test_grid_plan_keeps_each_pair_group_on_one_shard(self):
        for shards in (1, 2, 4):
            plan = case_ledger.build_plan(plan_args(study='validator-return', profile='grid', shards=shards))
            self.assertEqual(len(plan['cases']), 544)
            groups = {}
            for case in plan['cases']:
                groups.setdefault(case['pair_id'], set()).add(case['shard'])
            self.assertEqual(len(groups), 20)
            self.assertTrue(all(len(s) == 1 for s in groups.values()))
            if shards == 4:
                delays = [{c['params']['delay'] for c in plan['cases'] if c['shard'] == k} for k in range(4)]
                self.assertTrue(all(len(d) > 1 for d in delays), 'a shard holds a single delay level')

    def test_confirm_is_refused_without_digest_off_main_or_with_a_wrong_digest(self):
        for label, args in (('no digest', plan_args(study='validator-return', profile='confirm', ref='refs/heads/main')),
                            ('wrong digest', plan_args(study='validator-return', profile='confirm', ref='refs/heads/main',
                                                       protocol_sha256='0' * 64)),
                            ('topic ref', plan_args(study='validator-return', profile='confirm', protocol_sha256=self.digest))):
            with self.subTest(label), self.assertRaises(ValueError):
                case_ledger.build_plan(args)
        with self.assertRaisesRegex(ValueError, 'takes no protocol digest'):
            case_ledger.build_plan(plan_args(study='validator-return', profile='grid', protocol_sha256=self.digest))

    def test_confirm_plan_records_freeze_commit_and_seeds_and_binds_the_protocol(self):
        with self.synthetic():
            plan = case_ledger.build_plan(plan_args(study='validator-return', profile='confirm', ref='refs/heads/main',
                                                    protocol_sha256=self.digest, shards=4))
        self.assertEqual(len(plan['cases']), 1088)
        self.assertEqual(plan['study_header'], {'freeze_commit': 'f' * 40, 'block_seeds': {'h1': 7, 'h2': 11}})
        self.assertEqual(plan['protocol']['sha256'], self.digest)
        self.assertEqual(plan['class'], 'confirmatory')
        sizes = sorted(sum(c['shard'] == k for c in plan['cases']) for k in range(4))
        self.assertLessEqual(sizes[-1] - sizes[0], 28)

    def test_command_passes_a_held_out_seed_only_with_this_runs_receipt(self):
        adapter = case_ledger.ValidatorReturn()
        adapter.header = {'freeze_commit': 'f' * 40, 'block_seeds': {'h1': 7, 'h2': 11}}
        with tempfile.TemporaryDirectory() as work, mock.patch('subprocess.run'):
            binary, folder = adapter.prepare(work)
            self.assertEqual(json.loads((folder / 'receipt.json').read_text())['block_seeds'], {'h1': 7, 'h2': 11})
            self.assertIn('experiment-validator-return/confirmation/', folder.as_posix())
            seeded = {'params': {'maintenance': 'C', 'policy': 'ret', 'return_tick': None, 'delay': 1, 'ticks': 24,
                                 'order': 'seeded', 'order_seed': 7, 'invalid_authorization': False, 'kind': 'pair'}}
            command = adapter.command((binary, folder), seeded, None)
            self.assertEqual(command[command.index('--order') + 1], '7')
            self.assertEqual(command[command.index('--confirmation') + 1], str(folder))
            self.assertEqual(command[command.index('--return-tick') + 1], 'never')
            canonical = {'params': {**seeded['params'], 'order': 'canonical', 'order_seed': None, 'policy': 'keep'}}
            command = adapter.command((binary, None), canonical, None)
            self.assertNotIn('--confirmation', command)
            self.assertNotIn('--return-tick', command)

    def test_classification(self):
        adapter = case_ledger.ValidatorReturn()
        pair = {'params': {'kind': 'pair'}}
        self.assertEqual(adapter.classify(pair, b'{"applied_by_limit": true}')[0], 'completed')
        self.assertEqual(adapter.classify(pair, b'{"applied_by_limit": false}')[0], 'censored')
        self.assertEqual(adapter.classify(pair, b'oops')[:2], ('failed', 'invalid_output'))
        control = {'params': {'kind': 'control'}}
        proposed = {'exit_proposed': True, 'authorization': {'accepted': False, 'valid_signatures': 3, 'distinct_institutions': 2},
                    'events': [{'kind': 'propose_exit'}], 'frames': []}
        self.assertEqual(adapter.classify(control, json.dumps(proposed).encode())[:2], ('failed', 'control'))
        clean = {**proposed, 'exit_proposed': False, 'events': []}
        self.assertEqual(adapter.classify(control, json.dumps(clean).encode())[0], 'completed')


class ApportionmentTiesTests(unittest.TestCase):
    """The #131 profiles. The sweep's outcomes are produced only by the one registered dispatch; here the adapter is
    exercised on cell w30-n3, whose block digests result.json already publishes."""
    digest = hashlib.sha256((ROOT / 'methodology/experiment-apportionment-ties/protocol/v1.json').read_bytes()).hexdigest()

    def test_sweep_plans_all_122_blocks_and_subgrid_the_30_public_ones(self):
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        sweep = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='sweep', shards=4, source_commit=head,
                                                 ref='refs/heads/main', protocol_sha256=self.digest))
        self.assertEqual(len(sweep['cases']), 122)
        self.assertEqual(sweep['class'], 'confirmatory')
        self.assertEqual(sweep['protocol'], {'path': 'methodology/experiment-apportionment-ties/protocol/v1.json',
                                             'sha256': self.digest})
        self.assertEqual(sweep['cases'][0]['case_id'], 'w30-n3-h00')
        self.assertEqual(sweep['cases'][-1]['case_id'], 'w31-n4-h30')
        sizes = sorted(sum(c['shard'] == k for c in sweep['cases']) for k in range(4))
        self.assertLessEqual(sizes[-1] - sizes[0], 1)
        subgrid = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid', shards=2))
        self.assertEqual([c['case_id'] for c in subgrid['cases']], [f'w30-n3-h{h:02d}' for h in range(30)])

    def test_the_sweep_plan_records_the_freeze_commit_intake_checks(self):
        # The last first-parent commit that touched the method's paths, which the go-ahead on #131 must quote.
        head = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip()
        paths = [f'methodology/experiment-apportionment-ties/{p}' for p in ('experiment.py', 'oracle.py', 'cases.py', 'protocol')]
        expected = subprocess.check_output(['git', 'rev-list', '-1', '--first-parent', head, '--', *paths], cwd=ROOT, text=True).strip()
        self.assertRegex(expected, '^[0-9a-f]{40}$')
        sweep = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='sweep', shards=4, source_commit=head,
                                                 ref='refs/heads/main', protocol_sha256=self.digest))
        self.assertEqual(sweep['study_header'], {'freeze_commit': expected})
        subgrid = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid', shards=2))
        self.assertIsNone(subgrid['study_header'])

    def test_both_profiles_keep_the_protocols_5_mib_ceiling(self):
        protocol = json.loads((ROOT / 'methodology/experiment-apportionment-ties/protocol/v1.json').read_text())
        limit = protocol['compute_ceiling']['compressed_mib'] * 1024 * 1024
        for profile in ('subgrid', 'sweep'):
            with self.subTest(profile=profile):
                self.assertEqual(case_ledger.ceiling(case_ledger.ALLOWLIST[('apportionment-ties', profile)])['compressed_bytes'], limit)
        plan = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid', shards=2))
        self.assertEqual(plan['ceiling']['compressed_bytes'], limit)
        self.assertEqual(case_ledger.ceiling(case_ledger.ALLOWLIST[('selftest', 'clean')]), case_ledger.CEILING)
        too_big = dataclasses.replace(case_ledger.ALLOWLIST[('apportionment-ties', 'subgrid')], compressed_estimate=limit // 29)
        with mock.patch.dict(case_ledger.ALLOWLIST, {('apportionment-ties', 'subgrid'): too_big}), \
                self.assertRaisesRegex(ValueError, f'exceed the ceiling of {limit}'):
            case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid', shards=2))

    def test_sweep_is_refused_without_digest_off_main_or_with_a_wrong_digest(self):
        for label, args in (('no digest', plan_args(study='apportionment-ties', profile='sweep', ref='refs/heads/main')),
                            ('wrong digest', plan_args(study='apportionment-ties', profile='sweep', ref='refs/heads/main',
                                                       protocol_sha256='0' * 64)),
                            ('topic ref', plan_args(study='apportionment-ties', profile='sweep', protocol_sha256=self.digest))):
            with self.subTest(label), self.assertRaises(ValueError):
                case_ledger.build_plan(args)
        with self.assertRaisesRegex(ValueError, 'takes no protocol digest'):
            case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid', protocol_sha256=self.digest))

    def test_command_runs_one_block_of_the_study(self):
        adapter = case_ledger.ApportionmentTies()
        command = adapter.command(None, {'case_id': 'w31-n4-h03'}, None)
        self.assertEqual(command[-2:], ['--block', 'w31-n4-h03'])
        self.assertTrue(command[2].endswith('methodology/experiment-apportionment-ties/experiment.py'))
        self.assertIn('-I', command)

    def block(self, case_id='w30-n3-h05'):
        adapter = case_ledger.ApportionmentTies()
        experiment = adapter.module('experiment')
        table = experiment.compute_block(*adapter.module('cases').parse(case_id))
        case = {'case_id': case_id, 'output': f'{case_id}.json',
                'params': {'total': table['total'], 'groups': table['groups'], 'house_before': table['house_before']}}
        return adapter, experiment, table, case

    def test_classification(self):
        adapter, experiment, table, case = self.block()
        self.assertEqual(adapter.classify(case, experiment.canonical(table)), ('completed', None, ''))
        self.assertEqual(adapter.classify(case, b'oops')[:2], ('failed', 'invalid_output'))
        self.assertEqual(adapter.classify(case, json.dumps(table, indent=1).encode())[:2], ('failed', 'invalid_output'))
        other = {**case, 'case_id': 'w30-n3-h06', 'params': {**case['params'], 'house_before': 6}}
        self.assertEqual(adapter.classify(other, experiment.canonical(table))[:2], ('failed', 'invalid_output'))
        broken = json.loads(json.dumps(table))
        broken['checks']['hamilton_period'] = False
        self.assertEqual(adapter.classify(case, experiment.canonical(broken))[:2], ('failed', 'control'))

    def test_subgrid_summary_matches_result_json_and_refuses_a_changed_block(self):
        adapter = case_ledger.ApportionmentTies()
        experiment, cases = adapter.module('experiment'), adapter.module('cases')
        plan = case_ledger.build_plan(plan_args(study='apportionment-ties', profile='subgrid'))
        with tempfile.TemporaryDirectory() as folder:
            outputs = Path(folder)
            for total, groups, house in cases.subgrid():
                table = experiment.compute_block(total, groups, house)
                (outputs / f'{table["case_id"]}.json').write_bytes(experiment.canonical(table))
            summary = adapter.summarize(plan, outputs)
            self.assertTrue(all(summary['checks'].values()))
            self.assertEqual(len(summary['outcomes']), 30)
            committed = json.loads((ROOT / 'methodology/experiment-apportionment-ties/result.json').read_text())
            self.assertEqual(summary['reported']['hamilton'], committed['reported']['subgrid']['hamilton'])
            changed = json.loads((outputs / 'w30-n3-h07.json').read_text())
            changed['hamilton']['strata']['S0']['losses']['index'] += 1
            (outputs / 'w30-n3-h07.json').write_bytes(experiment.canonical(changed))
            with self.assertRaisesRegex(ValueError, 'block_digests_equal_result_json'):
                adapter.summarize(plan, outputs)


class ApportionmentTiesStatusTests(Workspace):
    """#131: aggregate refuses a censored apportionment-ties block (protocol v1: none possible); others keep censored."""

    def ties(self, rows_change=None):
        shard_out = self.tmp / 'ties-shard'
        command = [sys.executable, str(ROOT / 'scripts/case_ledger.py'), 'run-shard',
                   *cli('--study', 'apportionment-ties', '--profile', 'subgrid', '--shards', '1', '--shard', '0',
                        '--attempt', '1', '--out', str(shard_out))]
        self.assertEqual(0, subprocess.run(command, capture_output=True, text=True).returncode)
        if rows_change:
            self.write_rows(shard_out, rows_change(self.rows(shard_out)))
        out = self.tmp / 'ties-agg'
        arguments = cli('--study', 'apportionment-ties', '--profile', 'subgrid', '--shards', '1', '--out', str(out),
                        '--shard-dir', str(shard_out))
        with mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            code = case_ledger.main(['aggregate', *arguments])
        return out, code, json.loads((out / 'accounting.json').read_text())

    def test_an_all_completed_block_set_aggregates(self):
        out, code, accounting = self.ties()
        self.assertEqual((0, [], 30, 0), (code, accounting['problems'], accounting['completed'], accounting['censored']))
        self.assertTrue((out / 'summary.json').is_file())

    def test_a_censored_block_is_refused_before_a_summary_is_written(self):
        def censor(rows):
            rows[0] = {**rows[0], 'status': 'censored'}
            return rows
        out, code, accounting = self.ties(censor)
        self.assertEqual((1, 1), (code, accounting['censored']))
        self.assertTrue(any(p.startswith('rule 1: apportionment-ties allows only completed cases; 1 other:')
                            for p in accounting['problems']), accounting['problems'])
        self.assertFalse((out / 'summary.json').exists())

    def test_only_apportionment_ties_declares_statuses(self):
        declared = {key: getattr(profile.study, 'statuses', None) for key, profile in case_ledger.ALLOWLIST.items()}
        self.assertEqual({('apportionment-ties', 'subgrid'): frozenset({'completed'}),
                          ('apportionment-ties', 'sweep'): frozenset({'completed'})},
                         {key: value for key, value in declared.items() if value is not None})

    def test_every_other_study_keeps_a_censored_row(self):
        row = {'case_id': 'c1', 'status': 'censored'}
        for study, profile in case_ledger.ALLOWLIST:
            with self.subTest(study=study, profile=profile):
                problems = case_ledger.status_problems(study, profile, [row])
                if study == 'apportionment-ties':
                    self.assertEqual([f'rule 1: apportionment-ties allows only completed cases; 1 other: c1'], problems)
                else:
                    self.assertEqual([], problems)

    def test_a_censored_row_in_an_earlier_attempt_is_refused_too(self):
        rows = [{'case_id': 'b', 'status': 'censored', 'attempt': 1}, {'case_id': 'b', 'status': 'completed', 'attempt': 2}]
        self.assertEqual(1, len(case_ledger.status_problems('apportionment-ties', 'sweep', rows)))

    def test_a_censored_first_attempt_fails_the_aggregate_even_when_a_retry_completes(self):
        dirs = []
        for attempt in (1, 2):
            shard_out = self.tmp / f'ties-attempt-{attempt}'
            command = [sys.executable, str(ROOT / 'scripts/case_ledger.py'), 'run-shard',
                       *cli('--study', 'apportionment-ties', '--profile', 'subgrid', '--shards', '1', '--shard', '0',
                            '--attempt', str(attempt), '--out', str(shard_out))]
            self.assertEqual(0, subprocess.run(command, capture_output=True, text=True).returncode)
            dirs.append(shard_out)
        rows = self.rows(dirs[0])
        rows[0] = {**rows[0], 'status': 'censored'}
        self.write_rows(dirs[0], rows)
        out = self.tmp / 'ties-retry-agg'
        arguments = cli('--study', 'apportionment-ties', '--profile', 'subgrid', '--shards', '1', '--out', str(out),
                        *[a for d in dirs for a in ('--shard-dir', str(d))])
        with mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            code = case_ledger.main(['aggregate', *arguments])
        accounting = json.loads((out / 'accounting.json').read_text())
        self.assertEqual((1, 0), (code, accounting['censored']))
        self.assertTrue(any(p.startswith('rule 1: apportionment-ties allows only completed cases; 1 other:')
                            for p in accounting['problems']), accounting['problems'])
        self.assertFalse((out / 'summary.json').exists())

    def test_failed_and_missing_rows_are_left_to_the_retry_rules(self):
        rows = [{'case_id': 'a', 'status': 'failed'}, {'case_id': 'a', 'status': 'completed'},
                {'case_id': 'b', 'status': 'missing'}]
        self.assertEqual([], case_ledger.status_problems('apportionment-ties', 'sweep', rows))

    def test_other_studies_keep_censored_cases(self):
        out, _ = self.run_shard(0, 1, 'faults')
        _, _, accounting = self.aggregate([out], 1, 'faults')
        self.assertEqual(1, accounting['censored'])
        self.assertFalse(any('allows only' in p for p in accounting['problems']), accounting['problems'])
        self.assertIsNone(getattr(case_ledger.ALLOWLIST[('selftest', 'faults')].study, 'statuses', None))


def tearDownModule():
    if Workspace.cache is not None:
        shutil.rmtree(Workspace.cache[0], ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
