"""Replay bounded, paired council handovers through etcd Raft v3.6.0."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'methodology/experiment-council-handover/pilot'
POLICIES = ('retire_d_and_e_before_handoff', 'retain_e_until_handoff')
CASES = ('A', 'B', 'C', 'F', 'G')


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def first_event(left, right):
    a = [e for e in left['delivery_and_application_trace'] if e['kind'] != 'retirement_policy']
    b = [e for e in right['delivery_and_application_trace'] if e['kind'] != 'retirement_policy']
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            return {'position_after_policy_input': i, 'retire': x, 'retain': y}
    return None


def first_state(left, right):
    for x, y in zip(left['frames'], right['frames']):
        for a, b in zip(x['nodes'], y['nodes']):
            # Activation is the prescribed treatment, not a state transition.
            a = {k: v for k, v in a.items() if k != 'active'}
            b = {k: v for k, v in b.items() if k != 'active'}
            if a != b:
                return {'logical_tick': x['logical_tick'], 'retire': a, 'retain': b}
    return None


def plan_cases(args):
    """Check the bounds, then list every case in run order: (seed, maintenance member or None, policy or None).

    None marks the seed's invalid-authorization control. Raises ValueError before anything is built.
    """
    cases = CASES if args.case == 'all' else (args.case,)
    if not 0 <= args.seed_start <= 31 or not 1 <= args.seeds <= 8 or args.seed_start + args.seeds > 32 or not 1 <= args.ticks <= 40:
        raise ValueError('seeds must stay in 0..31, at most 8 per run; logical ticks must be 1..40')
    if args.profile == 'reference' and (args.seed_start, args.seeds, args.ticks) != (0, 1, 12):
        raise ValueError('reference profile fixes seed 0 and the 12-logical-tick stopping rule')
    planned = []
    for seed in range(args.seed_start, args.seed_start + args.seeds):
        planned += [(seed, case, policy) for case in cases for policy in POLICIES]
        planned.append((seed, None, None))
    return planned


def trace_name(seed, case, policy):
    return f'seed-{seed}-invalid-authorization.json' if case is None else f'seed-{seed}-{case}-{policy}.json'


def case_command(binary, seed, case, policy, ticks):
    """The exact argument list for one case; the control runs case C under the retaining policy."""
    command = [str(binary), '--fixture', str(PILOT.parent / 'result.json'), '--seed', str(seed),
               '--case', case or 'C', '--policy', policy or POLICIES[1], '--ticks', str(ticks)]
    return command + (['--invalid-authorization'] if case is None else [])


def run_case(binary, seed, case, policy, ticks, destination):
    """Run one case and write its trace under its fixed name. Returns the raw bytes."""
    raw = subprocess.check_output(case_command(binary, seed, case, policy, ticks))
    (destination / trace_name(seed, case, policy)).write_bytes(raw)
    return raw


def rejected_before_proposal(result):
    return (not result['submitted_to_raft'] and not result['complete'] and result['authorization']['valid_signatures']
            and result['authorization']['distinct_institutions'] == 2
            and all(n['configuration_applied_index'] == 1 and n['incoming_voters'] == 'ABCDE' for n in result['frames'][-1]['nodes'])
            and not any(e['kind'] in ('propose_joint_configuration', 'propose_leave_joint', 'apply_configuration') for e in result['delivery_and_application_trace']))


def summarize(args, destination):
    """Build summary.json's content from the traces in destination; raise ValueError if a semantic control fails."""
    summary = {'schema_version': 1, 'module': 'go.etcd.io/raft/v3 v3.6.0',
               'declared_question': 'Can the authorized joint configuration leave joint consensus and be applied?',
               'starting_state': 'old voters ABCDE and learners FG at index 1; stable leader and committed no-op at index 2 before retirement',
               'transport': 'all 49 directed pairs in seeded order; inactive endpoints drop messages; no other loss',
               'stopping_rule': 'joint entry 3 is committed/applied, then leader and at least three incoming voters apply final entry 4 without outgoing voters, or logical-tick limit',
               'exclusions': ['wall-clock latency', 'disk failure', 'leader failure or elections after retirement', 'transport authentication'],
               'profile': args.profile, 'seed_start': args.seed_start, 'seeds': args.seeds, 'logical_tick_limit': args.ticks,
               'cases': [], 'negative_controls': [], 'checks': {}}
    pair = []
    for seed, case, policy in plan_cases(args):
        name = trace_name(seed, case, policy)
        raw = (destination / name).read_bytes()
        result = json.loads(raw)
        if case is None:
            summary['negative_controls'].append({'seed': seed, 'rejected_before_proposal': rejected_before_proposal(result), 'trace': name, 'trace_sha256': hashlib.sha256(raw).hexdigest()})
            continue
        final = result['frames'][-1]
        pair.append(result)
        summary['cases'].append({'seed': seed, 'maintenance_member': case, 'policy': policy,
                                 'complete': result['complete'], 'waiting_at_limit': result['waiting_at_limit'],
                                 'initial_state_sha256': result['initial_state_sha256'],
                                 'final_logical_tick': final['logical_tick'], 'nodes': final['nodes'],
                                 'trace': name, 'trace_sha256': hashlib.sha256(raw).hexdigest()})
        if len(pair) == 2:
            summary['cases'][-2]['first_divergent_event'] = first_event(*pair)
            summary['cases'][-2]['first_committed_or_applied_divergence'] = first_state(*pair)
            if pair[0]['initial_state_sha256'] != pair[1]['initial_state_sha256']:
                raise ValueError('paired policies did not start in the same state')
            pair = []
    summary['checks'] = {
        'paired_starting_state_digests_match': all(a['initial_state_sha256'] == b['initial_state_sha256'] for a, b in zip(summary['cases'][::2], summary['cases'][1::2])),
        'retain_e_commits_and_applies_all_specified_cases': all(c['complete'] for c in summary['cases'] if c['policy'] == POLICIES[1]),
        'retire_both_waits_for_shared_voters_and_completes_other_cases': all(c['complete'] == (c['maintenance_member'] in ('F', 'G')) for c in summary['cases'] if c['policy'] == POLICIES[0]),
        'incomplete_cases_reach_declared_limit': all(c['final_logical_tick'] == args.ticks for c in summary['cases'] if c['waiting_at_limit']),
        'authorized_completion_has_committed_and_applied_index_four': all(any(n['committed_index'] >= 4 and n['configuration_applied_index'] == 4 and n['outgoing_voters'] == '' for n in c['nodes']) for c in summary['cases'] if c['complete']),
        'invalid_authorization_never_reaches_raft_proposal': all(c['rejected_before_proposal'] for c in summary['negative_controls']),
        'early_shared_voter_maintenance_cannot_commit_joint_entry': all(
            all(n['configuration_applied_index'] == 1 and n['committed_index'] == 2 and n['incoming_voters'] == 'ABCDE' and n['outgoing_voters'] == '' for n in c['nodes'])
            for c in summary['cases'] if c['policy'] == POLICIES[0] and c['maintenance_member'] in ('A','B','C')),
        'successful_nodes_apply_joint_then_final_configuration': all(
            [e['index'] for e in json.loads((destination / c['trace']).read_text())['delivery_and_application_trace']
             if e['kind'] == 'apply_configuration' and e['node'] == n['node']] == [3,4]
            for c in summary['cases'] if c['complete'] for n in c['nodes'] if n['configuration_applied_index'] == 4),
    }
    if not all(summary['checks'].values()):
        raise ValueError(f'pilot semantic control failed: {summary["checks"]}')
    return summary


def run(args):
    planned = plan_cases(args)
    destination = args.output_dir.resolve()
    if destination.is_relative_to(ROOT / 'methodology'):
        raise ValueError('write pilot outputs outside the checked-in methodology tree')
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        binary = Path(temporary) / 'council-pilot'
        subprocess.run(['go', 'build', '-mod=readonly', '-o', str(binary), '.'], cwd=PILOT, check=True)
        for seed, case, policy in planned:
            run_case(binary, seed, case, policy, args.ticks, destination)
    summary = summarize(args, destination)
    reference = PILOT / f'reference-{args.case}.json'
    if args.record_reference:
        if args.profile != 'reference':
            raise ValueError('only the declared reference can become a regression fixture')
        dump(reference, summary)
    elif args.profile == 'reference':
        if not reference.exists() or json.loads(reference.read_text()) != summary:
            raise ValueError(f'fixed-trace regression differs from {reference}; inspect traces before updating it')
    dump(destination / 'summary.json', summary)
    inputs = [*PILOT.rglob('*'), PILOT.parent / 'result.json', Path(__file__).resolve()]
    inputs = {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in inputs if p.is_file() and '__pycache__' not in p.parts}
    receipt = {'source_commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT, text=True).strip(),
               'workflow_sha': os.environ.get('GITHUB_WORKFLOW_SHA'), 'run_id': os.environ.get('GITHUB_RUN_ID'),
               'attempt': os.environ.get('GITHUB_RUN_ATTEMPT'), 'python': platform.python_version(),
               'go': subprocess.check_output(['go', 'env', 'GOVERSION'], cwd=PILOT, text=True).strip(),
               'platform': platform.platform(), 'machine': platform.machine(),
               'runner_image': {'os': os.environ.get('ImageOS'), 'version': os.environ.get('ImageVersion')},
               'inputs': inputs, 'summary_sha256': hashlib.sha256((destination / 'summary.json').read_bytes()).hexdigest(),
               'profile': args.profile, 'case': args.case, 'seed_start': args.seed_start, 'seeds': args.seeds, 'ticks': args.ticks,
               'replay': f'python3 scripts/run_council_pilot.py --profile {args.profile} --case {args.case} --seed-start {args.seed_start} --seeds {args.seeds} --ticks {args.ticks}'}
    dump(destination / 'receipt.json', receipt)
    print(f"Council pilot: {len(summary['cases'])} policy cases, {len(summary['negative_controls'])} authorization controls; all semantic checks pass")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', choices=('reference', 'explore'), default='reference')
    parser.add_argument('--case', choices=('all', *CASES), default='all')
    parser.add_argument('--seed-start', type=int, default=0)
    parser.add_argument('--seeds', type=int, default=1)
    parser.add_argument('--ticks', type=int, default=12)
    parser.add_argument('--output-dir', type=Path, default=ROOT / '_experiment-results/pilot')
    parser.add_argument('--record-reference', action='store_true', help='reviewed development operation; CI never sets this')
    args = parser.parse_args()
    try:
        run(args)
    except ValueError as error:
        parser.error(str(error))

if __name__ == '__main__':
    main()
