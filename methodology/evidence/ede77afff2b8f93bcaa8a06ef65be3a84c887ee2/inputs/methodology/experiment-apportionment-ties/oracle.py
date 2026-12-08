"""Independent generate-and-test oracle for experiment-apportionment-ties (protocol v1).

Pure standard library. It imports nothing from experiment.py or from the parent
study. Quotas q_i = w_i h / W are compared as cross-multiplied integers, which is
exact rational comparison, and remainders are never sorted.

Hamilton (largest remainder): every subset U of groups is tried as the set rounded
up from the lower quota; an allocation is kept when it sums to h and no group
outside U has a larger fractional part than a group inside U.

Jefferson (D'Hondt): every allocation with a_i >= floor(q_i) that sums to h is tried
(D'Hondt never gives a group less than its lower quota, so the search is complete);
it is kept when max_i w_i / (a_i + 1) <= min over a_i > 0 of w_i / a_i, checked
pairwise as w_i * a_j <= w_j * (a_i + 1).

A rule with priority order (p_1, ..., p_n) selects, among the members of a tie set,
the one whose seats read in priority order are lexicographically largest: equal
values go to the group earlier in the order. The oracle builds each rule's priority
order itself from the protocol's definitions: each group's place is the number of groups
that the rule's pairwise relation puts before it, and the order lists the groups by place.
"""
from itertools import combinations


def hamilton_set(weights, house):
    total = sum(weights)
    n = len(weights)
    lower = [w * house // total for w in weights]
    # The fractional part of q_i is (w_i h mod W) / W; a common denominator W makes
    # comparing the numerators an exact comparison of the fractional parts.
    fraction = [w * house - total * f for w, f in zip(weights, lower)]
    members = []
    for size in range(n + 1):
        for up in combinations(range(n), size):
            if sum(lower) + size != house:
                continue
            chosen = set(up)
            if any(fraction[i] > fraction[j] for i in range(n) if i not in chosen for j in chosen):
                continue
            members.append(tuple(f + (i in chosen) for i, f in enumerate(lower)))
    return sorted(members)


def _extras(seats, groups):
    """Every way to hand `seats` extra seats to `groups` groups."""
    if groups == 1:
        yield (seats,)
        return
    for first in range(seats + 1):
        for rest in _extras(seats - first, groups - 1):
            yield (first,) + rest


def jefferson_set(weights, house):
    total = sum(weights)
    n = len(weights)
    lower = [w * house // total for w in weights]
    members = []
    for extra in _extras(house - sum(lower), n):
        a = [f + e for f, e in zip(lower, extra)]
        # max_i w_i/(a_i+1) <= min_{a_j>0} w_j/a_j, i.e. w_i a_j <= w_j (a_i + 1) for all i and all j with a_j > 0
        if all(weights[i] * a[j] <= weights[j] * (a[i] + 1) for i in range(n) for j in range(n) if a[j] > 0):
            members.append(tuple(a))
    return sorted(members)


def priority(rule, weights):
    """A rule's priority order, from its definition: group i precedes group j when it ranks higher."""
    n = len(weights)
    before = {
        "index": lambda i, j: i < j,
        "high_index": lambda i, j: i > j,
        "larger_weight": lambda i, j: weights[i] > weights[j] or (weights[i] == weights[j] and i < j),
        "smaller_weight": lambda i, j: weights[i] < weights[j] or (weights[i] == weights[j] and i < j),
    }[rule]
    # Place of group i = how many groups precede it; the relation is a strict total order on the groups.
    place = {i: sum(before(j, i) for j in range(n) if j != i) for i in range(n)}
    return tuple(sorted(range(n), key=place.__getitem__))


def select(members, priority):
    """The member a rule with this priority order picks: lexicographic maximum in priority order."""
    return max(members, key=lambda a: tuple(a[i] for i in priority))


TIE_SETS = {"hamilton": hamilton_set, "jefferson": jefferson_set}
