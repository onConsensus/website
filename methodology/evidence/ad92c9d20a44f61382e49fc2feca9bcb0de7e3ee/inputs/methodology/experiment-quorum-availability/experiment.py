"""Enumerate reachable quorum sizes in a five-acceptor snapshot model."""

import argparse
from fractions import Fraction
from itertools import combinations, product
import json
from math import comb
from pathlib import Path


ACCEPTORS = 5
UP = Fraction(9, 10)
DOMAINS = {
    "independent_acceptors": (1, 1, 1, 1, 1),
    "shared_racks": (2, 2, 1),
}
POLICIES = {"majority": (3, 3), "flexible": (4, 2)}


def distribution(domain_sizes, up):
    """Each domain is independently up with probability up."""
    mass = [Fraction(0)] * (sum(domain_sizes) + 1)
    for live in product((False, True), repeat=len(domain_sizes)):
        live_domains = sum(live)
        live_acceptors = sum(size for size, alive in zip(domain_sizes, live) if alive)
        mass[live_acceptors] += up**live_domains * (1 - up)**(len(live) - live_domains)
    return mass


def intersection_check(q1, q2):
    """Count all minimum-size pairs, including disjoint pairs."""
    first = list(combinations(range(ACCEPTORS), q1))
    second = list(combinations(range(ACCEPTORS), q2))
    disjoint = sum(set(a).isdisjoint(b) for a, b in product(first, second))
    return {"phase1_size": q1, "phase2_size": q2, "pairs": len(first) * len(second),
            "disjoint_pairs": disjoint}


def run():
    rows = []
    checks = {}
    for name, sizes in DOMAINS.items():
        mass = distribution(sizes, UP)
        checks[name + "_total_probability_one"] = sum(mass) == 1
        checks[name + "_expected_live_acceptors"] = sum(k * p for k, p in enumerate(mass)) == ACCEPTORS * UP
        checks[name + "_all_up_and_all_down"] = (
            distribution(sizes, Fraction(1))[-1] == 1
            and distribution(sizes, Fraction(0))[0] == 1
        )
        reaches = {k: sum(mass[k:]) for k in (2, 3, 4)}
        if name == "independent_acceptors":
            binomial = [comb(ACCEPTORS, k) * UP**k * (1 - UP)**(ACCEPTORS - k)
                        for k in range(ACCEPTORS + 1)]
            checks["independent_binomial"] = mass == binomial
        if name == "shared_racks":
            # At least two need either large rack. Four need both.
            # Three need both large racks, or one large rack plus the singleton.
            checks["rack_closed_forms"] = reaches == {
                2: 1 - (1 - UP)**2, 3: UP**2 + 2 * UP**2 * (1 - UP), 4: UP**2,
            }
        for policy, (q1, q2) in POLICIES.items():
            rows.append({
                "failure_model": name, "policy": policy,
                "phase1_size": q1, "phase2_size": q2,
                "phase1_reachable": str(reaches[q1]),
                "phase2_reachable": str(reaches[q2]),
                "phase2_only": str(reaches[q2] - reaches[q1]),
            })
    intersection = {name: intersection_check(*sizes) for name, sizes in POLICIES.items()}
    intersection["negative_control"] = intersection_check(3, 2)
    checks["majority_and_flexible_intersect"] = all(
        intersection[name]["disjoint_pairs"] == 0 for name in POLICIES
    )
    checks["detect_disjoint_negative_control"] = intersection["negative_control"]["disjoint_pairs"] == 10
    if not all(checks.values()):
        raise ValueError(f"Failed controls: {[name for name, ok in checks.items() if not ok]}")
    return {
        "experiment": "quorum_availability", "method": "exact_enumeration",
        "probability_format": "exact rational string",
        "unit_up_probability": str(UP),
        "failure_domains": {name: {"acceptors_per_domain": list(sizes),
                                   "states_enumerated": 2**len(sizes)}
                            for name, sizes in DOMAINS.items()},
        "cross_phase_intersection": intersection, "rows": rows, "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(run(), indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
