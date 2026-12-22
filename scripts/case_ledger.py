"""Plan, shard, run, aggregate and compare bounded dispatches with complete case accounting (#129).

Every case is planned before anything runs. Shards are assigned deterministically
from the plan alone, both arms of a pair run on one shard, and each shard appends
one case-ledger row per case as it finishes. `aggregate` reads every shard of
every attempt and refuses (exit 1, no summary.json) unless every planned case is
accounted for once, consistently and within the ceiling.

    python3 scripts/case_ledger.py plan --study S --profile P [--shards N] ...
    python3 scripts/case_ledger.py run-shard --shard K --out DIR ...
    python3 scripts/case_ledger.py aggregate --out DIR (--shard-dir DIR ... | --zips DIR --artifacts API.json) ...
    python3 scripts/case_ledger.py compare DIR_A DIR_B

The study, profile and pilot arguments are given to every subcommand, and every
subcommand recomputes the plan from its own checkout: no job trusts a plan file
handed over by another. The file name deliberately avoids "experiment" so that
editing the tool does not change the input digest of every study
(scripts/experiment_evidence.py hashes scripts/*experiment*.py).

Standard library only.
"""
import argparse
from dataclasses import dataclass
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / 'methodology/schemas/case-ledger.schema.json'
WORKFLOW = ROOT / '.github/workflows/bounded-dispatch.yml'
CASE_ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$')
SHARD_CHOICES = (1, 2, 4)
CEILING = {'shards': 4, 'minutes_per_shard': 10, 'max_parallel': 2, 'compressed_bytes': 26_214_400}
SHARD_DEADLINE_SECONDS = 8 * 60       # a shard starts no new case after this, so its upload fits in 10 minutes
FINAL_FAILURES = ('exit', 'invalid_output', 'control')   # deterministic: no later attempt may clear them
REPLACEABLE_FAILURES = ('timeout',)                       # a lost runner leaves no row and is replaceable too
ARTIFACT = re.compile(r'^bounded-(?P<run>[0-9]+)-shard-(?P<shard>[0-9]+)-(?P<attempt>[0-9]+)$')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


# --------------------------------------------------------------------------
# Studies. Each adapter plans its cases, gives the argument list for one case
# (a list, never a shell string), classifies the output and summarizes a
# complete set of outputs. The allowlist below is the only place a study and
# profile map to a command.

class Selftest:
    """A built-in study that runs this file as the case program. `faults` plants one case of each kind."""
    name = 'selftest'

    def plan(self, profile, args):
        kinds = ['ok'] * 8
        if profile == 'faults':
            kinds = ['ok', 'ok', 'censored', 'exit', 'ok', 'timeout', 'invalid', 'ok', 'lost_runner', 'ok', 'ok', 'ok']
        cases = []
        for index, kind in enumerate(kinds):
            pair = f'p{index // 2:02d}'
            case_id = f'selftest-{pair}-{"ab"[index % 2]}'
            cases.append({'case_id': case_id, 'pair_id': f'selftest-{pair}', 'seed': index,
                          'params': {'kind': kind, 'value': index}, 'output': f'{case_id}.json'})
        return cases

    def prepare(self, workdir):
        return None

    def command(self, context, case, ticks):
        params = case['params']
        return [sys.executable, '-I', str(Path(__file__).resolve()), 'selftest-case',
                '--kind', params['kind'], '--value', str(params['value'])]

    def classify(self, case, raw):
        try:
            result = json.loads(raw)
        except ValueError as error:
            return 'failed', 'invalid_output', f'not JSON: {error}'
        if result.get('value') != case['params']['value']:
            return 'failed', 'control', 'echoed value differs from the planned value'
        return ('censored' if result.get('censored') else 'completed'), None, ''

    def summarize(self, plan, outputs):
        values = [json.loads((outputs / case['output']).read_bytes())['value'] for case in plan['cases']]
        return {'schema_version': 1, 'study': 'selftest', 'profile': plan['profile'], 'cases': len(values),
                'sum_of_values': sum(values), 'checks': {'every_value_echoed': values == [c['params']['value'] for c in plan['cases']]}}


class CouncilPilot:
    """The existing council-handover pilot, reused unchanged at the binary level."""
    name = 'council-handover-pilot'

    def pilot(self):
        sys.path.insert(0, str(ROOT / 'scripts'))
        import run_council_pilot
        return run_council_pilot

    def namespace(self, profile, args):
        return argparse.Namespace(profile=profile, case='all', seed_start=args.seed_start, seeds=args.seeds, ticks=args.ticks)

    def plan(self, profile, args):
        pilot = self.pilot()
        if not hasattr(pilot, 'plan_cases'):
            raise ValueError('scripts/run_council_pilot.py lacks plan_cases/summarize; apply the three-function split first')
        cases = []
        for seed, member, policy in pilot.plan_cases(self.namespace(profile, args)):
            control = member is None
            case_id = f'seed-{seed}-invalid-authorization' if control else f'seed-{seed}-{member}-{policy}'
            cases.append({'case_id': case_id, 'pair_id': None if control else f'seed-{seed}-{member}', 'seed': seed,
                          'params': {'seed': seed, 'case': member, 'policy': policy, 'ticks': args.ticks, 'invalid_authorization': control},
                          'output': pilot.trace_name(seed, member, policy)})
        return cases

    def prepare(self, workdir):
        binary = Path(workdir) / 'council-pilot'
        subprocess.run(['go', 'build', '-mod=readonly', '-o', str(binary), '.'], cwd=self.pilot().PILOT, check=True)
        return binary

    def command(self, binary, case, ticks):
        p = case['params']
        return self.pilot().case_command(binary, p['seed'], p['case'], p['policy'], p['ticks'])

    def classify(self, case, raw):
        try:
            result = json.loads(raw)
        except ValueError as error:
            return 'failed', 'invalid_output', f'not JSON: {error}'
        if case['params']['invalid_authorization']:
            if self.pilot().rejected_before_proposal(result):
                return 'completed', None, ''
            return 'failed', 'control', 'invalid authorization was not rejected before any proposal'
        if result.get('complete'):
            return 'completed', None, ''
        if result.get('waiting_at_limit'):
            return 'censored', None, ''
        return 'failed', 'invalid_output', 'neither complete nor waiting at the logical-tick limit'

    def summarize(self, plan, outputs):
        a = plan['arguments']
        args = argparse.Namespace(profile=plan['profile'], case='all', seed_start=a['seed_start'], seeds=a['seeds'], ticks=a['ticks'])
        return self.pilot().summarize(args, outputs)


class ValidatorReturn:
    """methodology/experiment-validator-return (#130). The grid profile rehearses the canonical block g, whose
    outcomes are already public in result.json; confirm runs the 1,088 held-out cases once, under protocol v1."""
    name = 'validator-return'
    folder = ROOT / 'methodology/experiment-validator-return'

    def __init__(self):
        self.header = None

    def module(self, name):
        import importlib.util
        spec = importlib.util.spec_from_file_location(f'validator_return_{name}', self.folder / f'{name}.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def plan(self, profile, args):
        cases = self.module('cases')
        if profile == 'grid':
            runs, self.header = cases.plan('g'), {'block': 'g', 'order': 'canonical'}
        else:
            confirm = cases.confirm_plan(args.protocol_sha256, args.ref, args.source_commit)
            runs = confirm['runs']
            self.header = {'freeze_commit': confirm['freeze_commit'], 'block_seeds': confirm['block_seeds']}
        # Both arms of every pair, and the pair's keep twin, share the group (block, m, d) and so one shard.
        return [{'case_id': run['case_id'], 'pair_id': run['group'], 'seed': run['params'].get('order_seed'),
                 'params': {**run['params'], 'kind': run['kind']}, 'output': f'{run["case_id"]}.json'} for run in runs]

    def prepare(self, workdir):
        binary = Path(workdir) / 'validator-return'
        subprocess.run(['go', 'build', '-mod=readonly', '-o', str(binary), '.'], cwd=self.folder, check=True)
        confirmation = None
        if self.header and 'block_seeds' in self.header:
            # The harness accepts a held-out seed only from a confirmation receipt. This run's receipt is written
            # here, from the seeds confirm_plan() just derived; intake commits it with the run's evidence.
            run_id = os.environ.get('GITHUB_RUN_ID') or 'local'
            confirmation = Path(workdir) / 'experiment-validator-return' / 'confirmation' / run_id
            confirmation.mkdir(parents=True)
            dump(confirmation / 'receipt.json', self.header)
        return binary, confirmation

    def command(self, context, case, ticks):
        binary, confirmation = context
        p = case['params']
        command = [str(binary), '--fixture', str(ROOT / 'methodology/experiment-raft-handover-trace/council.json'),
                   '--case', p['maintenance'], '--policy', p['policy'], '--delay', str(p['delay']), '--ticks', str(p['ticks']),
                   '--order', 'canonical' if p['order'] == 'canonical' else str(p['order_seed'])]
        if p['policy'] == 'ret':
            command += ['--return-tick', 'never' if p['return_tick'] is None else str(p['return_tick'])]
        if p['invalid_authorization']:
            command.append('--invalid-authorization')
        if p['order'] != 'canonical':
            command += ['--confirmation', str(confirmation)]
        return command

    def classify(self, case, raw):
        try:
            trace = json.loads(raw)
        except ValueError as error:
            return 'failed', 'invalid_output', f'not JSON: {error}'
        if case['params']['kind'] == 'control':
            if self.module('experiment').control_ok(trace):
                return 'completed', None, ''
            return 'failed', 'control', 'invalid authorization reached a proposal or changed the configuration'
        return ('completed' if trace['applied_by_limit'] else 'censored'), None, ''

    def summarize(self, plan, outputs):
        experiment, oracle = self.module('experiment'), self.module('oracle')
        rows, traces = [], {}
        for case in plan['cases']:
            raw = (outputs / case['output']).read_bytes()
            trace = traces[case['case_id']] = json.loads(raw)
            p = case['params']
            rows.append({'case_id': case['case_id'], 'kind': p['kind'], 'applied_by_limit': trace['applied_by_limit'],
                         'first_applied_tick': trace['first_applied_tick'], 'trace_sha256': sha256(raw)})
        by_id = {case['case_id']: case for case in plan['cases']}
        keep = lambda c: traces[c.replace(c.split('-')[2], 'rna').rsplit('-', 1)[0] + '-keep']
        checks = {
            'oracle_safety': all(oracle.o1_o2(by_id[r['case_id']]['params']['maintenance'], by_id[r['case_id']]['params']['policy'],
                                              by_id[r['case_id']]['params']['return_tick'], r['first_applied_tick'])
                                 for r in rows if r['kind'] != 'control'),
            'invalid_authorization_never_proposed': all(experiment.control_ok(traces[r['case_id']]) for r in rows if r['kind'] == 'control'),
            'placebo_zero_absence': all(experiment.without_params(traces[r['case_id']]) == experiment.without_params(keep(r['case_id']))
                                        for r in rows if r['kind'] == 'placebo'),
            'paired_starting_states_match': all(traces[r['case_id']]['initial_state_sha256'] == keep(r['case_id'])['initial_state_sha256']
                                                for r in rows if r['kind'] in ('pair', 'placebo')),
        }
        result = json.loads((self.folder / 'result.json').read_text())
        columns = result['grid']['columns']
        committed = {row[0]: dict(zip(columns, row)) for row in result['grid']['runs']}
        summary = {'schema_version': 1, 'study': 'experiment-validator-return', 'profile': plan['profile'],
                   'header': self.header, 'outcomes': rows, 'checks': checks}
        if plan['profile'] == 'grid':
            checks['trace_digests_equal_result_json'] = all(committed[r['case_id']]['trace_sha256'] == r['trace_sha256'] for r in rows)
        else:
            canonical = []
            for run in self.module('cases').plan('g'):
                row = committed[run['case_id']]
                canonical.append({'case_id': run['case_id'], 'kind': run['kind'], 'applied_by_limit': row['first_applied_tick'] is not None})
            summary['h4'] = experiment.heldout_agreement(canonical, {r['case_id']: r for r in rows})
        if not all(checks.values()):
            raise ValueError(f'validator-return control failed: {checks}')
        return summary


class ApportionmentTies:
    """methodology/experiment-apportionment-ties (#131). One case is one block: every ordered profile of a cell at
    one house size. sweep runs all 122 blocks once under protocol v1; subgrid rehearses the 30 blocks of cell
    w30-n3, whose block digests are already public in result.json."""

    # Protocol v1 missingness.censored: "None possible: every allocation is computed exactly and no block has a time
    # horizon." classify() never returns censored, and experiment.py read_sweep regenerates the result only from an
    # all-completed ledger, so aggregate refuses any other status before a summary is written (#131).
    statuses = frozenset({'completed'})
    name = 'apportionment-ties'
    folder = ROOT / 'methodology/experiment-apportionment-ties'

    def module(self, name):
        import importlib.util
        spec = importlib.util.spec_from_file_location(f'apportionment_ties_{name}', self.folder / f'{name}.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    # The method's paths. The sweep's freeze commit is the last first-parent commit of the source commit that
    # touched one of them; the owner's go-ahead on #131 quotes it, and intake checks it (D6, D7).
    FROZEN = ('experiment.py', 'oracle.py', 'cases.py', 'protocol')
    header = None

    def freeze_commit(self, source_commit):
        paths = [str((self.folder / path).relative_to(ROOT)) for path in self.FROZEN]
        return git('rev-list', '-1', '--first-parent', source_commit, '--', *paths)

    def plan(self, profile, args):
        cases = self.module('cases')
        self.header = {'freeze_commit': self.freeze_commit(args.source_commit)} if profile == 'sweep' else None
        blocks = cases.subgrid() if profile == 'subgrid' else cases.blocks()
        planned = []
        for total, groups, house in blocks:
            case_id = cases.case_id(total, groups, house)
            planned.append({'case_id': case_id, 'pair_id': None, 'seed': None,
                            'params': {'total': total, 'groups': groups, 'house_before': house}, 'output': f'{case_id}.json'})
        return planned

    def prepare(self, workdir):
        return None

    def command(self, context, case, ticks):
        return [sys.executable, '-I', str(self.folder / 'experiment.py'), '--block', case['case_id']]

    def classify(self, case, raw):
        try:
            table = json.loads(raw)
        except ValueError as error:
            return 'failed', 'invalid_output', f'not JSON: {error}'
        p = case['params']
        if (table.get('case_id'), table.get('total'), table.get('groups'), table.get('house_before')) != \
                (case['case_id'], p['total'], p['groups'], p['house_before']):
            return 'failed', 'invalid_output', 'the block output names another block'
        if raw != canonical(table):
            return 'failed', 'invalid_output', 'the block output is not canonical JSON'
        failed = sorted(name for name, ok in table.get('checks', {}).items() if ok is not True)
        if failed or not table.get('checks'):
            return 'failed', 'control', f'block controls failed: {failed}'
        return 'completed', None, ''

    def summarize(self, plan, outputs):
        experiment = self.module('experiment')
        tables, rows = [], []
        for case in plan['cases']:
            raw = (outputs / case['output']).read_bytes()
            table = json.loads(raw)
            tables.append(table)
            # outcomes carry each block's table, so the committed record holds every count the totals are made of
            rows.append({'case_id': case['case_id'], 'status': 'completed', 'trace_sha256': sha256(raw), 'table': table})
        checks = {'every_block_control_passed': all(all(t['checks'].values()) for t in tables),
                  'outputs_are_canonical': all(sha256(experiment.canonical(t)) == r['trace_sha256'] for t, r in zip(tables, rows))}
        summary = {'schema_version': 1, 'study': 'experiment-apportionment-ties', 'profile': plan['profile'],
                   'outcomes': rows, 'checks': checks, 'reported': experiment.summarise(tables)}
        if plan['profile'] == 'subgrid':
            committed = json.loads((self.folder / 'result.json').read_text())['reported']['suite_blocks']
            checks['block_digests_equal_result_json'] = all(committed[r['case_id']] == r['trace_sha256'] for r in rows)
        else:
            summary['hypothesis'] = experiment.hypothesis(summary['reported'], tables)
        if not all(checks.values()):
            raise ValueError(f'apportionment-ties control failed: {checks}')
        return summary


@dataclass(frozen=True)
class Profile:
    study: object
    klass: str
    protocol: str | None      # repository path of the protocol file the dispatch must name by digest
    main_only: bool
    max_cases: int
    case_timeout: int         # seconds
    compressed_estimate: int  # bytes per case, for the size check before anything runs
    pilot_arguments: bool
    compressed_ceiling: int | None = None  # a protocol's own compute_ceiling, below the global one


def ceiling(profile):
    """The run's ceiling: the global one, with a lower compressed size where the profile's protocol registers one."""
    limit = CEILING['compressed_bytes'] if profile.compressed_ceiling is None else min(profile.compressed_ceiling,
                                                                                       CEILING['compressed_bytes'])
    return {**CEILING, 'compressed_bytes': limit}


SELFTEST, PILOT, VALIDATOR_RETURN, APPORTIONMENT_TIES = Selftest(), CouncilPilot(), ValidatorReturn(), ApportionmentTies()
ALLOWLIST = {
    ('selftest', 'clean'): Profile(SELFTEST, 'none', None, False, 12, 2, 512, False),
    ('selftest', 'faults'): Profile(SELFTEST, 'none', None, False, 12, 2, 512, False),
    ('council-handover-pilot', 'reference'): Profile(PILOT, 'regression', None, False, 11, 60, 8192, True),
    ('council-handover-pilot', 'explore'): Profile(PILOT, 'exploratory', None, False, 88, 60, 8192, True),
    # #130: rehearsal on the canonical order (outcomes already public), then the one-shot held-out confirmation.
    ('validator-return', 'grid'): Profile(VALIDATOR_RETURN, 'regression', None, False, 544, 30, 8192, False),
    ('validator-return', 'confirm'): Profile(VALIDATOR_RETURN, 'confirmatory',
                                             'methodology/experiment-validator-return/protocol/v1.json', True, 1088, 30, 8192, False),
    # #131: rehearsal on cell w30-n3 (block digests already public), then the one registered sweep of all 122 blocks.
    # Both keep the protocol's compute_ceiling of 5 MiB compressed.
    ('apportionment-ties', 'subgrid'): Profile(APPORTIONMENT_TIES, 'regression', None, False, 30, 120, 4096, False,
                                               5 * 1024 * 1024),
    ('apportionment-ties', 'sweep'): Profile(APPORTIONMENT_TIES, 'confirmatory',
                                             'methodology/experiment-apportionment-ties/protocol/v1.json', True, 122, 120, 4096, False,
                                             5 * 1024 * 1024),
}


# --------------------------------------------------------------------------
# Plan and shards

def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT, text=True).strip()


def group_key(case):
    return case['pair_id'] or case['case_id']


def assign_shards(cases, shards):
    """Group by pair, order groups by the SHA-256 of their key, deal group i to shard i mod N."""
    keys = sorted({group_key(c) for c in cases}, key=lambda k: (sha256(k.encode()), k))
    shard_of = {key: index % shards for index, key in enumerate(keys)}
    for case in cases:
        case['shard'] = shard_of[group_key(case)]
    return cases


def build_plan(args):
    profile = ALLOWLIST.get((args.study, args.profile))
    if profile is None:
        raise ValueError(f'{args.study}/{args.profile} is not allowlisted; allowed: {sorted("/".join(k) for k in ALLOWLIST)}')
    if args.shards not in SHARD_CHOICES:
        raise ValueError(f'shards must be one of {SHARD_CHOICES}')
    source_commit = args.source_commit or git('rev-parse', 'HEAD')
    ref = args.ref or os.environ.get('GITHUB_REF', '')
    protocol = None
    if profile.protocol:
        if not args.protocol_sha256:
            raise ValueError(f'{args.study}/{args.profile} needs --protocol-sha256')
        actual = sha256((ROOT / profile.protocol).read_bytes())
        if actual != args.protocol_sha256:
            raise ValueError(f'{profile.protocol} has SHA-256 {actual}, not the dispatched {args.protocol_sha256}')
        protocol = {'path': profile.protocol, 'sha256': actual}
    elif args.protocol_sha256:
        raise ValueError(f'{args.study}/{args.profile} takes no protocol digest')
    if profile.main_only and ref != 'refs/heads/main':
        raise ValueError(f'{args.study}/{args.profile} runs only on refs/heads/main, not {ref or "an unknown ref"}')
    arguments = {'seed_start': args.seed_start, 'seeds': args.seeds, 'ticks': args.ticks} if profile.pilot_arguments else {}
    args.source_commit, args.ref = source_commit, ref
    cases = profile.study.plan(args.profile, args)
    if len(cases) > profile.max_cases:
        raise ValueError(f'{len(cases)} cases exceed the profile maximum of {profile.max_cases}')
    limits = ceiling(profile)
    estimate = len(cases) * profile.compressed_estimate
    if estimate > limits['compressed_bytes']:
        raise ValueError(f'estimated {estimate} compressed bytes exceed the ceiling of {limits["compressed_bytes"]}')
    ids = [c['case_id'] for c in cases]
    bad = [i for i in ids if not CASE_ID.fullmatch(i)]
    if bad or len(set(ids)) != len(ids):
        raise ValueError(f'case IDs must be unique and match {CASE_ID.pattern}: {bad or "duplicates"}')
    for case in cases:
        case['params_sha256'] = sha256(canonical({'study': args.study, 'profile': args.profile, 'params': case['params'],
                                                  'protocol_sha256': protocol and protocol['sha256']}))
    assign_shards(cases, args.shards)
    plan = {'schema_version': 1, 'study': args.study, 'profile': args.profile, 'class': profile.klass,
            'source_commit': source_commit, 'ref': ref, 'protocol': protocol, 'shards': args.shards,
            'ceiling': limits, 'case_timeout_seconds': profile.case_timeout, 'arguments': arguments,
            'estimated_compressed_bytes': estimate, 'study_header': getattr(profile.study, 'header', None),
            'cases': sorted(cases, key=lambda c: c['case_id'])}
    plan['plan_sha256'] = sha256(canonical(plan))
    return plan


def execution_order(plan, shard):
    """Cases of one shard: groups in sorted order, the arm order alternating from pair to pair."""
    groups = {}
    for case in plan['cases']:
        if case['shard'] == shard:
            groups.setdefault(group_key(case), []).append(case)
    order = []
    for index, key in enumerate(sorted(groups)):
        members = sorted(groups[key], key=lambda c: c['case_id'])
        order += members[::-1] if index % 2 else members
    return order


# --------------------------------------------------------------------------
# Running one shard

def runner_name():
    return os.environ.get('RUNNER_NAME') or platform.node()


def append_row(handle, row):
    handle.write(json.dumps(row, sort_keys=True) + '\n')
    handle.flush()
    os.fsync(handle.fileno())


def run_shard(args):
    plan = build_plan(args)
    if args.expect_plan_sha256 and args.expect_plan_sha256 != plan['plan_sha256']:
        raise ValueError(f'this checkout plans {plan["plan_sha256"]}, not {args.expect_plan_sha256}')
    if not 0 <= args.shard < plan['shards']:
        raise ValueError(f'shard {args.shard} is outside 0..{plan["shards"] - 1}')
    profile = ALLOWLIST[(args.study, args.profile)]
    out = args.out.resolve()
    (out / 'outputs').mkdir(parents=True, exist_ok=True)
    (out / 'failed').mkdir(exist_ok=True)
    dump(out / 'plan.json', plan)
    dump(out / 'shard.json', {'plan_sha256': plan['plan_sha256'], 'source_commit': plan['source_commit'],
                              'shard': args.shard, 'run_id': args.run_id, 'attempt': args.attempt})
    deadline = time.monotonic() + args.deadline_seconds
    failures = 0
    with tempfile.TemporaryDirectory() as work, open(out / f'ledger-shard-{args.shard}.jsonl', 'a') as ledger:
        context = profile.study.prepare(work)
        for case in execution_order(plan, args.shard):
            if time.monotonic() > deadline:
                print(f'shard {args.shard}: deadline reached; remaining cases are left missing', flush=True)
                break
            row = {'case_id': case['case_id'], 'pair_id': case['pair_id'], 'shard': args.shard,
                   'run_id': args.run_id, 'attempt': args.attempt, 'seed': case['seed'],
                   'params_sha256': case['params_sha256'], 'exclusion': None,
                   'status': None, 'output_sha256': None, 'failure': None, 'variable': {}}
            started = time.monotonic()
            try:
                done = subprocess.run(profile.study.command(context, case, None), capture_output=True,
                                      timeout=profile.case_timeout)
                raw, err, code = done.stdout, done.stderr, done.returncode
                kind = None if code == 0 else 'exit'
            except subprocess.TimeoutExpired as expired:
                raw, err, code, kind = expired.stdout or b'', expired.stderr or b'', None, 'timeout'
            row['variable'] = {'elapsed_ms': round((time.monotonic() - started) * 1000), 'runner_name': runner_name()}
            detail = err[-2048:].decode('utf-8', 'replace')
            if kind is None:
                status, kind, why = profile.study.classify(case, raw)
                detail = why or detail
            else:
                status = 'failed'
            if status == 'failed':
                failures += 1
                (out / 'failed' / f'{case["case_id"]}.out').write_bytes(raw)
                row.update(status='failed', failure={'kind': kind, 'exit_code': code, 'detail': detail})
            else:
                (out / 'outputs' / case['output']).write_bytes(raw)
                row.update(status=status, output_sha256=sha256(raw))
            append_row(ledger, row)
    print(f'shard {args.shard}: {failures} failed case(s)', flush=True)
    return 1 if failures else 0


def selftest_case(args):
    """The case program of the selftest study."""
    if args.kind == 'exit':
        print('planted failure', file=sys.stderr)
        return 3
    if args.kind == 'timeout':
        time.sleep(60)
    if args.kind == 'invalid':
        sys.stdout.write('not json')
        return 0
    if args.kind == 'lost_runner':   # the runner disappears: the shard process dies with no further row
        os.kill(os.getppid(), signal.SIGKILL)
        time.sleep(5)
        return 0
    sys.stdout.write(json.dumps({'value': args.value, 'censored': args.kind == 'censored'}, sort_keys=True))
    return 0


# --------------------------------------------------------------------------
# Aggregation

def load_schema():
    sys.path.insert(0, str(ROOT / 'scripts'))
    import experiment_evidence
    return experiment_evidence, json.loads(SCHEMA.read_text())


def listed_artifacts(path):
    """The artifacts of a saved API listing; refuse one page of a longer listing."""
    listing = json.loads(Path(path).read_text())
    if not isinstance(listing, dict):
        return listing
    artifacts = listing.get('artifacts', [])
    if listing.get('total_count', len(artifacts)) > len(artifacts):
        raise ValueError(f'the listing holds {len(artifacts)} of {listing["total_count"]} artifacts; page through all of them')
    return artifacts


def read_sources(args, plan, problems, workdir):
    """Yield (attempt, shard, directory) for every shard source, checking ZIP digests against the API record."""
    sources, sizes = [], []
    if args.zips:
        for artifact in sorted(listed_artifacts(args.artifacts), key=lambda a: a['name']):
            match = ARTIFACT.fullmatch(artifact['name'])
            if not match:
                continue
            if args.run_id and match['run'] != args.run_id:
                problems.append(f'rule 4: artifact {artifact["name"]} belongs to run {match["run"]}, not {args.run_id}')
                continue
            sizes.append(int(artifact['size_in_bytes']))
            path = Path(args.zips) / f'{artifact["name"]}.zip'
            if not path.is_file():
                problems.append(f'rule 5: {path.name} listed by the API was not downloaded')
                continue
            raw = path.read_bytes()
            expected = (artifact.get('digest') or '').removeprefix('sha256:')
            if sha256(raw) != expected:
                problems.append(f'rule 5: {path.name} has SHA-256 {sha256(raw)}, the API reports {expected or "no digest"}')
                continue
            target = Path(workdir) / artifact['name']
            target.mkdir()
            sys.path.insert(0, str(ROOT / 'scripts'))
            import experiment_ci
            experiment_ci.unpack(path, expected, target)
            sources.append((int(match['attempt']), int(match['shard']), target))
    for item in args.shard_dir or []:
        header = json.loads((Path(item) / 'shard.json').read_text())
        sources.append((header['attempt'] or 1, header['shard'], Path(item)))
    return sources, sizes


def status_problems(study, profile, rows):
    """Rule 1 for a study that declares the statuses its protocol allows (only apportionment-ties does): any row,
    in any attempt, with another status that is not failed or missing. Other studies keep every status."""
    allowed = getattr(ALLOWLIST[(study, profile)].study, 'statuses', None)
    if allowed is None:
        return []
    other = sorted({r['case_id'] for r in rows if r['status'] not in allowed | {'failed', 'missing'}})
    if not other:
        return []
    return [f'rule 1: {study} allows only {"/".join(sorted(allowed))} cases; {len(other)} other: {", ".join(other[:5])}']


def aggregate(args):
    plan = build_plan(args)
    evidence, schema = load_schema()
    planned = {case['case_id']: case for case in plan['cases']}
    problems, rows_by_case, all_rows = [], {}, []
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        sources, sizes = read_sources(args, plan, problems, work)
        merged = Path(work) / 'merged-outputs'
        merged.mkdir()
        seen_in_attempt = {}
        for attempt, shard, directory in sorted(sources, key=lambda s: (s[0], s[1])):
            header = json.loads((directory / 'shard.json').read_text())
            if header['plan_sha256'] != plan['plan_sha256'] or header['source_commit'] != plan['source_commit']:
                problems.append(f'rule 4: shard {shard} attempt {attempt} ran plan {header["plan_sha256"]} at '
                                f'{header["source_commit"]}, not {plan["plan_sha256"]} at {plan["source_commit"]}')
                continue
            if header['shard'] != shard:
                problems.append(f'rule 4: shard {shard} attempt {attempt} carries a header for shard {header["shard"]}')
                continue
            ledger = directory / f'ledger-shard-{shard}.jsonl'
            lines = ledger.read_text().splitlines() if ledger.is_file() else []
            for line in lines:
                row = json.loads(line)
                row['attempt'] = row['attempt'] if row['attempt'] is not None else attempt
                key = row['case_id']
                if key in seen_in_attempt.get(attempt, set()):
                    problems.append(f'rule 2: {key} appears twice in attempt {attempt}')
                    continue
                seen_in_attempt.setdefault(attempt, set()).add(key)
                case = planned.get(key)
                if case is None:
                    problems.append(f'rule 4: {key} is not in the plan')
                    continue
                if row['shard'] != case['shard'] or shard != case['shard']:
                    problems.append(f'rule 4: {key} ran on shard {row["shard"]}; the plan assigns shard {case["shard"]}')
                    continue
                if row['params_sha256'] != case['params_sha256']:
                    problems.append(f'rule 4: {key} has params_sha256 {row["params_sha256"]}, the plan {case["params_sha256"]}')
                    continue
                for message in evidence.schema_errors(row, schema):
                    problems.append(f'ledger row {key} attempt {attempt}: {message}')
                if row['output_sha256']:
                    output = directory / 'outputs' / case['output']
                    if not output.is_file() or sha256(output.read_bytes()) != row['output_sha256']:
                        problems.append(f'rule 5: the output of {key} in attempt {attempt} does not hash to its row')
                        continue
                    target = merged / case['output']
                    if not target.exists():
                        shutil.copyfile(output, target)
                all_rows.append(row)
                rows_by_case.setdefault(key, []).append(row)
        ledger_rows, replaced, cleared = [], [], []
        for key, case in planned.items():
            rows = sorted(rows_by_case.get(key, []), key=lambda r: r['attempt'])
            digests = {r['output_sha256'] for r in rows if r['output_sha256']}
            if len(digests) > 1:
                problems.append(f'rule 3: {key} has different outputs in different attempts: {sorted(digests)}')
            if not rows:
                ledger_rows.append({'case_id': key, 'pair_id': case['pair_id'], 'shard': case['shard'], 'run_id': args.run_id,
                                    'attempt': None, 'status': 'missing', 'seed': case['seed'],
                                    'params_sha256': case['params_sha256'], 'output_sha256': None,
                                    'exclusion': None, 'failure': None, 'variable': {}})
                continue
            final = next((r for r in rows if r['status'] == 'failed' and r['failure']['kind'] in FINAL_FAILURES), None)
            if final is not None:
                if any(r['attempt'] > final['attempt'] and r['status'] != 'failed' for r in rows):
                    cleared.append({'case_id': key, 'final_attempt': final['attempt'], 'later_attempts': [r['attempt'] for r in rows if r['attempt'] > final['attempt']]})
            else:
                final = rows[-1]
            if len(rows) > 1 or final['attempt'] > 1:
                replaced.append({'case_id': key, 'attempts': [r['attempt'] for r in rows],
                                 'statuses': [r['status'] for r in rows], 'counted_attempt': final['attempt']})
            ledger_rows.append(final)
        counts = {status: sum(r['status'] == status for r in ledger_rows) for status in ('completed', 'censored', 'failed', 'missing')}
        if len(plan['cases']) != sum(counts.values()) or counts['missing'] or counts['failed']:
            problems.append(f'rule 1: planned {len(plan["cases"])}, completed {counts["completed"]}, censored {counts["censored"]}, '
                            f'failed {counts["failed"]}, missing {counts["missing"]}')
        problems += status_problems(args.study, args.profile, all_rows + ledger_rows)
        for item in cleared:
            problems.append(f'{item["case_id"]} failed deterministically in attempt {item["final_attempt"]}; a later attempt cannot clear it')
        summary = None
        if not problems:
            try:
                summary = ALLOWLIST[(args.study, args.profile)].study.summarize(plan, merged)
            except (ValueError, KeyError, OSError) as error:
                problems.append(f'summary: {error}')
    ledger_rows.sort(key=lambda r: r['case_id'])
    all_rows.sort(key=lambda r: (r['attempt'], r['shard'], r['case_id']))
    write_jsonl(out / 'ledger.jsonl', ledger_rows)
    write_jsonl(out / 'attempts.jsonl', all_rows)
    dump(out / 'plan.json', plan)
    accounting = {'plan_sha256': plan['plan_sha256'], 'run_id': args.run_id, 'planned': len(plan['cases']), **counts,
                  'censored_ids': ids(ledger_rows, 'censored'), 'failed_ids': ids(ledger_rows, 'failed'),
                  'missing_ids': ids(ledger_rows, 'missing'), 'replaced_or_retried': replaced,
                  'canonical_ledger_sha256': canonical_ledger_sha256(ledger_rows),
                  'artifact_compressed_bytes': sum(sizes), 'problems': problems}
    if summary is not None:
        dump(out / 'summary.json', summary)
        dump(out / 'receipt.json', receipt(plan, args, out))
    elif (out / 'summary.json').exists():
        (out / 'summary.json').unlink()
    accounting['aggregate_compressed_bytes'] = zipped_size(out)
    total = accounting['artifact_compressed_bytes'] + accounting['aggregate_compressed_bytes']
    limit = ceiling(ALLOWLIST[(args.study, args.profile)])['compressed_bytes']
    accounting['within_ceiling'] = total <= limit
    if not accounting['within_ceiling']:
        problems.append(f'rule 6: {total} compressed bytes exceed the ceiling of {limit}')
        if (out / 'summary.json').exists():
            (out / 'summary.json').unlink()
            (out / 'receipt.json').unlink()
    accounting['complete'] = not problems
    dump(out / 'accounting.json', accounting)
    print(json.dumps({k: accounting[k] for k in ('planned', 'completed', 'censored', 'failed', 'missing', 'complete')}))
    for problem in problems:
        print(f'refused: {problem}', file=sys.stderr)
    return 0 if accounting['complete'] else 1


def ids(rows, status):
    return [r['case_id'] for r in rows if r['status'] == status]


def write_jsonl(path, rows):
    Path(path).write_text(''.join(json.dumps(r, sort_keys=True) + '\n' for r in rows))


def canonical_rows(rows):
    """Ledger rows without the fields that depend on where and when a case ran."""
    return [{k: v for k, v in r.items() if k not in ('shard', 'run_id', 'attempt', 'variable')} for r in rows]


def canonical_ledger_sha256(rows):
    return sha256(b''.join(canonical(r) + b'\n' for r in canonical_rows(sorted(rows, key=lambda r: r['case_id']))))


def zipped_size(directory):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(Path(directory).rglob('*')):
            if path.is_file():
                bundle.write(path, path.relative_to(directory).as_posix())
    return len(buffer.getvalue())


def receipt(plan, args, out):
    tools = {path: sha256((ROOT / path).read_bytes()) for path in ('scripts/case_ledger.py', '.github/workflows/bounded-dispatch.yml')
             if (ROOT / path).is_file()}
    return {'plan_sha256': plan['plan_sha256'], 'source_commit': plan['source_commit'], 'ref': plan['ref'],
            'run_id': args.run_id, 'study': plan['study'], 'profile': plan['profile'], 'class': plan['class'],
            'protocol': plan['protocol'], 'tools': tools,
            'ledger_sha256': sha256((out / 'ledger.jsonl').read_bytes()),
            'summary_sha256': sha256((out / 'summary.json').read_bytes()),
            'python': platform.python_version()}


def fetch_list(path, run_id):
    """The shard artifacts of this run, every attempt, as '<id> <name>' lines (names are digits and hyphens only)."""
    for artifact in sorted(listed_artifacts(path), key=lambda a: a['name']):
        match = ARTIFACT.fullmatch(artifact['name'])
        if match and match['run'] == str(run_id) and not artifact.get('expired'):
            print(f'{int(artifact["id"])} {artifact["name"]}')
    return 0


# --------------------------------------------------------------------------
# Comparing two aggregates (serial against sharded)

def compare(left, right):
    problems = []
    a = [json.loads(line) for line in (Path(left) / 'ledger.jsonl').read_text().splitlines()]
    b = [json.loads(line) for line in (Path(right) / 'ledger.jsonl').read_text().splitlines()]
    if [r['case_id'] for r in a] != [r['case_id'] for r in b]:
        problems.append('planned case IDs differ')
    digests_b = {r['case_id']: r['output_sha256'] for r in b}
    for row in a:
        if row['case_id'] in digests_b and digests_b[row['case_id']] != row['output_sha256']:
            problems.append(f'{row["case_id"]}: output {row["output_sha256"]} against {digests_b[row["case_id"]]}')
    if canonical_ledger_sha256(a) != canonical_ledger_sha256(b):
        problems.append('canonical ledgers differ')
    summaries = [Path(d) / 'summary.json' for d in (left, right)]
    if not all(p.is_file() for p in summaries) or summaries[0].read_bytes() != summaries[1].read_bytes():
        problems.append('summary.json is missing or not byte-identical')
    for problem in problems:
        print(f'differs: {problem}', file=sys.stderr)
    if not problems:
        print(f'identical: {len(a)} cases, canonical ledger {canonical_ledger_sha256(a)}')
    return 1 if problems else 0


# --------------------------------------------------------------------------

def add_plan_arguments(parser):
    parser.add_argument('--study', required=True)
    parser.add_argument('--profile', required=True)
    parser.add_argument('--shards', type=int, default=1)
    parser.add_argument('--seed-start', type=int, default=0)
    parser.add_argument('--seeds', type=int, default=1)
    parser.add_argument('--ticks', type=int, default=12)
    parser.add_argument('--protocol-sha256', default='')
    parser.add_argument('--source-commit', default='', help='default: git rev-parse HEAD')
    parser.add_argument('--ref', default='', help='default: $GITHUB_REF')
    parser.add_argument('--run-id', default=os.environ.get('GITHUB_RUN_ID'))


def parser():
    top = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = top.add_subparsers(dest='mode', required=True)
    plan = sub.add_parser('plan', help='write plan.json and print the shard list')
    add_plan_arguments(plan)
    plan.add_argument('--out', type=Path)
    plan.add_argument('--github-output', action='store_true', help='also write plan-sha256 and shards to $GITHUB_OUTPUT')
    shard = sub.add_parser('run-shard', help='run one shard, appending one ledger row per case')
    add_plan_arguments(shard)
    shard.add_argument('--shard', type=int, required=True)
    shard.add_argument('--attempt', type=int, default=int(os.environ.get('GITHUB_RUN_ATTEMPT') or 1))
    shard.add_argument('--out', type=Path, required=True)
    shard.add_argument('--expect-plan-sha256', default='')
    shard.add_argument('--deadline-seconds', type=float, default=SHARD_DEADLINE_SECONDS)
    agg = sub.add_parser('aggregate', help='account for every planned case, or refuse')
    add_plan_arguments(agg)
    agg.add_argument('--out', type=Path, required=True)
    agg.add_argument('--shard-dir', type=Path, action='append')
    agg.add_argument('--zips', type=Path, help='directory of downloaded bounded-<run>-shard-<k>-<attempt>.zip files')
    agg.add_argument('--artifacts', type=Path, help='saved API response listing the run\'s artifacts')
    listing = sub.add_parser('fetch-list', help='print "<id> <name>" for each shard artifact of this run in a saved API listing')
    listing.add_argument('artifacts', type=Path)
    listing.add_argument('--run-id', default=os.environ.get('GITHUB_RUN_ID'))
    cmp = sub.add_parser('compare', help='require two aggregates to agree case by case')
    cmp.add_argument('left', type=Path)
    cmp.add_argument('right', type=Path)
    case = sub.add_parser('selftest-case', help=argparse.SUPPRESS)
    case.add_argument('--kind', required=True)
    case.add_argument('--value', type=int, required=True)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.mode == 'plan':
            plan = build_plan(args)
            if args.out:
                dump(args.out, plan)
            if args.github_output:
                with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
                    output.write(f'plan-sha256={plan["plan_sha256"]}\nshards={json.dumps(list(range(plan["shards"])))}\n')
            print(json.dumps({'plan_sha256': plan['plan_sha256'], 'cases': len(plan['cases']),
                              'shards': list(range(plan['shards']))}))
            return 0
        if args.mode == 'run-shard':
            return run_shard(args)
        if args.mode == 'aggregate':
            if bool(args.zips) != bool(args.artifacts) or not (args.zips or args.shard_dir):
                raise ValueError('aggregate needs --zips with --artifacts, or --shard-dir')
            return aggregate(args)
        if args.mode == 'compare':
            return compare(args.left, args.right)
        if args.mode == 'fetch-list':
            return fetch_list(args.artifacts, args.run_id)
        return selftest_case(args)
    except ValueError as error:
        print(f'case_ledger: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
