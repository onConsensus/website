#!/usr/bin/env python3
"""Recount methodology/experiment-checkpoint-cadence/result.json without the study's code (#132).

Proof lengths come from SUBPROOF in RFC 9162 section 2.1.4.1 and V, the verifier's hash invocations, from the steps
of section 2.1.4.2. An AI session wrote this. It is a second computation, not a review by a person.

Run from the repository root: python3 -I .github/research-desk/owner-reviews/recount_checkpoint_cadence.py
"""
import functools
import json
from pathlib import Path


@functools.lru_cache(None)
def proof_length(m, n, known=True):
    if m == n:
        return 0 if known else 1
    k = 1
    while k * 2 < n:
        k *= 2
    return (proof_length(m, k, known) if m <= k else proof_length(m - k, n - k, False)) + 1


@functools.lru_cache(None)
def invocations(m, n):
    received = proof_length(m, n)
    nodes = received + (m & (m - 1) == 0)  # step 2: a power-of-two old size puts the old root in front
    fn, sn, count = m - 1, n - 1, 0
    while fn & 1:                          # step 4
        fn >>= 1
        sn >>= 1
    for _ in range(nodes - 1):             # step 6
        assert sn, 'step 6a: more nodes than the path needs'
        if fn & 1 or fn == sn:
            count += 2
            while fn and not fn & 1:
                fn >>= 1
                sn >>= 1
        else:
            count += 1
        fn >>= 1
        sn >>= 1
    assert sn == 0, 'step 7'
    assert received - 1 <= count <= 2 * received, 'the protocol bound p - 1 <= V <= 2p'
    return count


SIZES = sorted({2 ** j + d for j in range(1, 11) for d in (-1, 0, 1)})
PERIODS = [k for k in SIZES if k <= 513]
TRACES = [(a, b) for a in SIZES for b in SIZES if a < b]


def hops(a, b, period):
    """The proofs on one route; period 0 is the direct proof."""
    stops = [a, *(range((a // period + 1) * period, b, period) if period else ()), b]
    return list(zip(stops, stops[1:]))


def main():
    reported = json.loads(Path('methodology/experiment-checkpoint-cadence/result.json').read_text())['reported']
    routes = {(a, b, k): hops(a, b, k) for a, b in TRACES for k in [0, *PERIODS]}
    hashes = {key: sum(proof_length(*hop) for hop in route) for key, route in routes.items()}

    def h1(traces):
        pairs = [(hashes[a, b, k], hashes[a, b, 0]) for a, b in traces for k in PERIODS if len(routes[a, b, k]) > 1]
        return {'informative_routes': len(pairs), 'cheaper_than_direct': sum(x < y for x, y in pairs),
                'equal_to_direct': sum(x == y for x, y in pairs), 'more_than_direct': sum(x > y for x, y in pairs)}

    def h2(traces, periods):
        kept = [t for t in traces if all(len(routes[(*t, k)]) > 1 for k in periods)]
        sums = [sum(hashes[(*t, k)] for t in kept) for k in periods]
        return {'traces': len(kept), 'hashes': sums, 'holds': sums[1] < sums[0] and sums[1] < sums[2]}

    late = [t for t in TRACES if t[1] > 128]
    expected = dict(reported['h1'])
    assert h1(late) == expected.pop('without_retrospective') and h1(TRACES) == expected
    print('H1:', h1(TRACES))
    for j in range(1, 10):
        periods, block = [2 ** j - 1, 2 ** j, 2 ** j + 1], reported['h2'][f'j{j}']
        for traces, given in ((TRACES, block), (late, block['without_retrospective'])):
            assert h2(traces, periods) == {name: given[name] for name in ('traces', 'hashes', 'holds')}, j
        print(f'H2 j={j}:', h2(TRACES, periods))
    for k in [0, *PERIODS]:
        chosen = [routes[a, b, k] for a, b in TRACES]
        totals = {'hashes': sum(hashes[a, b, k] for a, b in TRACES), 'checkpoints': sum(map(len, chosen)),
                  'verifier_hashes': sum(invocations(*hop) for route in chosen for hop in route)}
        for name, value in totals.items():
            given = reported['totals'][name][f'periodic-{k}' if k else 'direct']
            assert value == (given if isinstance(given, int) else next(iter(given.values()))), (k, name)
    print(f'{len(TRACES)} traces, {len(routes)} routes, {len({hop for route in routes.values() for hop in route})} '
          f'distinct proofs; hash, checkpoint and V totals equal for all {len(PERIODS) + 1} policies')
    print('V for 3->7, 4->7, 6->7:', [invocations(m, 7) for m in (3, 4, 6)])


if __name__ == '__main__':
    main()
