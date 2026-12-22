"""Enumerate house-size changes and quota compliance in a three-group council."""

import argparse
import json
from fractions import Fraction
from math import comb
from pathlib import Path

TOTAL = 30
MIN_SEATS, MAX_SEATS = 3, 15


def hamilton(weights, house):
    whole, remainders = zip(*(divmod(w * house, sum(weights)) for w in weights))
    allocation = list(whole)
    remaining = house - sum(whole)
    order = sorted(range(len(weights)), key=lambda i: (-remainders[i], i))
    for group in order[:remaining]:
        allocation[group] += 1
    cutoff_tie = bool(remaining and remainders[order[remaining - 1]] == remainders[order[remaining]])
    return allocation, cutoff_tie


def jefferson(weights, house):
    allocation = [0] * len(weights)
    for _ in range(house):
        winner = max(range(len(weights)), key=lambda i: Fraction(weights[i], allocation[i] + 1))
        allocation[winner] += 1
    return allocation


def observe():
    changes = []
    quota_violations = []
    strict_transitions = 0
    jefferson_losses = 0
    profiles = 0
    for a in range(1, TOTAL - 1):
        for b in range(1, TOTAL - a):
            weights = [a, b, TOTAL - a - b]
            profiles += 1
            previous = None
            for house in range(MIN_SEATS, MAX_SEATS + 1):
                ham, tie = hamilton(weights, house)
                jeff = jefferson(weights, house)
                bounds = [divmod(w * house, TOTAL) for w in weights]
                if sum(ham) != house or sum(jeff) != house:
                    raise ValueError("Allocation does not conserve seats")
                if any(not (lo <= n <= lo + bool(rem)) for n, (lo, rem) in zip(ham, bounds)):
                    raise ValueError("Hamilton quota control failed")
                if any(not (lo <= n <= lo + bool(rem)) for n, (lo, rem) in zip(jeff, bounds)):
                    quota_violations.append({"weights": weights, "house": house, "allocation": jeff})
                if previous is not None:
                    old_ham, old_jeff, old_tie = previous
                    strict = not (tie or old_tie)
                    strict_transitions += int(strict)
                    if any(new < old for new, old in zip(ham, old_ham)):
                        changes.append({"weights": weights, "house_before": house - 1,
                                        "before": old_ham, "after": ham, "strict_cutoffs": strict})
                    jefferson_losses += int(any(new < old for new, old in zip(jeff, old_jeff)))
                previous = ham, jeff, tie

    checks = {
        "enumeration_count": profiles == comb(TOTAL - 1, 2),
        "equal_groups_at_six": hamilton([10, 10, 10], 6)[0] == jefferson([10, 10, 10], 6) == [2, 2, 2],
        "house_monotone_jefferson": jefferson_losses == 0,
        "exhibits_hamilton_loss_without_cutoff_ties": any(row["strict_cutoffs"] for row in changes),
        "exhibits_jefferson_quota_violation": bool(quota_violations),
    }
    if not all(checks.values()):
        raise ValueError(checks)
    return {"study": "apportionment", "total_weight": TOTAL, "seats": [MIN_SEATS, MAX_SEATS],
            "tie_rule": "lower group index wins", "profiles": profiles,
            "transitions": profiles * (MAX_SEATS - MIN_SEATS),
            "allocations_per_rule": profiles * (MAX_SEATS - MIN_SEATS + 1),
            "strict_hamilton_transitions": strict_transitions,
            "hamilton_loss_count": len(changes),
            "strict_hamilton_loss_count": sum(row["strict_cutoffs"] for row in changes),
            "jefferson_loss_count": jefferson_losses, "hamilton_quota_violations": 0,
            "jefferson_quota_violation_count": len(quota_violations), "checks": checks,
            "hamilton_losses": changes, "jefferson_quota_violations": quota_violations}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    result = observe()
    # One line per witness keeps the full enumeration readable in a Git diff.
    witnesses = {key: result.pop(key) for key in ("hamilton_losses", "jefferson_quota_violations")}
    document = json.dumps(result, sort_keys=True, indent=2)[:-2]
    for key, rows in witnesses.items():
        encoded = ",\n".join("    " + json.dumps(row, sort_keys=True) for row in rows)
        document += f',\n  "{key}": [\n{encoded}\n  ]'
    output.write_text(document + "\n}\n", encoding="utf-8")

# rehearsal line
