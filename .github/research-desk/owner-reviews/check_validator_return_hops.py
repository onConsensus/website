#!/usr/bin/env python3
"""Check the hop-by-hop explanation of the validator-return thresholds (#130).

Re-creates every run of the canonical grid with a shared voter (A, B or C) in maintenance, from the committed harness,
and compares each trace's SHA-256 with result.json. In every run where E returned after the leader's first append to
it was dropped (return tick r greater than the delay d), it then looks for the same six deliveries after E's return,
the leader's application at r + 5d and the first applied tick at r + 6d. Deliveries after tick 24 cannot be seen.

It runs no case that is not already in the grid. An AI session wrote it; it is not a review by a person. Needs Go.
Run from the repository root: python3 -I .github/research-desk/owner-reviews/check_validator_return_hops.py
"""
import hashlib
import json
import re
import subprocess
from pathlib import Path

STUDY = Path('methodology/experiment-validator-return')
LIMIT = 24


def main():
    grid = json.loads((STUDY / 'result.json').read_text())['grid']
    rows = [dict(zip(grid['columns'], row)) for row in grid['runs'] if re.match(r'g-[ABC]-r', row[0])]
    cases = []
    for row in rows:
        member, back, delay, policy = re.fullmatch(r'g-(\w)-r(\d\d|nv|na)-d(\d)-(ret|keep)', row['case_id']).groups()
        cases.append({'maintenance': member, 'policy': policy, 'return_tick': int(back) if back.isdigit() else None,
                      'delay': int(delay), 'order': 'canonical', 'ticks': LIMIT, 'invalid_authorization': False})
    batch = ''.join(json.dumps(case) + '\n' for case in cases)
    traces = subprocess.run(['go', 'run', '-mod=readonly', '.', '--batch'], cwd=STUDY, input=batch, text=True,
                            stdout=subprocess.PIPE, check=True).stdout.splitlines(keepends=True)
    assert len(traces) == len(rows)
    checked = in_time = 0
    for row, case, line in zip(rows, cases, traces):
        name, r, d = row['case_id'], case['return_tick'], case['delay']
        assert hashlib.sha256(line.encode()).hexdigest() == row['trace_sha256'], name
        if case['policy'] == 'keep' or r is None or r <= d:
            continue
        trace = json.loads(line)
        leader = trace['leader']
        delivered = [e for e in trace['events'] if e['kind'] == 'message' and e['delivered']]

        def seen(tick, source, target, kind, **fields):
            return tick > LIMIT or any(
                (e['tick'], e['sent'], e['from'], e['to'], e['type']) == (tick, tick - d, source, target, kind)
                and all(e[key] == value for key, value in fields.items()) for e in delivered)

        assert seen(r, leader, 'E', 'MsgHeartbeat'), name
        assert seen(r + d, 'E', leader, 'MsgHeartbeatResp'), name
        assert seen(r + 2 * d, leader, 'E', 'MsgApp', entries=[], index=4), name
        assert seen(r + 3 * d, 'E', leader, 'MsgAppResp', index=4), name
        assert seen(r + 4 * d, leader, 'E', 'MsgApp', entries=[4], index=3), name
        assert seen(r + 5 * d, 'E', leader, 'MsgAppResp', index=4), name
        assert r + 6 * d > LIMIT or any(e['type'] == 'MsgApp' and e['from'] == leader and e['commit'] == 4
                                        and e['tick'] == r + 6 * d for e in delivered), name
        assert not any(e['to'] == 'E' and e['type'] == 'MsgApp' and e['entries'] == [4]
                       and r <= e['tick'] < r + 4 * d for e in delivered), name
        applied = [e['tick'] for e in trace['events']
                   if e['kind'] == 'apply_configuration' and e['node'] == leader and e['index'] == 4]
        assert applied == ([r + 5 * d] if r + 5 * d <= LIMIT else []), name
        assert row['first_applied_tick'] == (r + 6 * d if r + 6 * d <= LIMIT else None), name
        checked += 1
        in_time += r + 6 * d <= LIMIT
    print(f'{len(rows)} runs re-created, every digest equal; the six deliveries follow in all {checked} late returns, '
          f'{in_time} of them applied by tick {LIMIT}')


if __name__ == '__main__':
    main()
