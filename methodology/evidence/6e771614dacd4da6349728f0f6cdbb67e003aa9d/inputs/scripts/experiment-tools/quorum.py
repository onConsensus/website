"""Compare threshold quorum reachability for a proposed acceptor placement."""

import argparse
from fractions import Fraction
import json


def live_count_distribution(domains):
    """Convolve independent up/down domains using exact integer weights."""
    counts = {0: 1}
    denominator = 1
    for size, up in domains:
        up_weight = up.numerator
        down_weight = up.denominator - up_weight
        updated = {}
        for live, weight in counts.items():
            if down_weight:
                updated[live] = updated.get(live, 0) + weight * down_weight
            if up_weight:
                updated[live + size] = updated.get(live + size, 0) + weight * up_weight
        counts = updated
        denominator *= up.denominator
    return {live: Fraction(weight, denominator) for live, weight in counts.items()}


def summarize(mass, phase1, phase2):
    def reaches(threshold):
        return sum((p for live, p in mass.items() if live >= threshold), Fraction(0))

    first = reaches(phase1)
    second = reaches(phase2)
    both = min(first, second)
    return {
        "phase1_reachable": str(first),
        "phase2_reachable": str(second),
        "both_reachable": str(both),
        "phase1_only": str(first - both),
        "phase2_only": str(second - both),
    }


def evaluate(sizes, probabilities, phase1, phase2):
    if not sizes or any(size < 1 for size in sizes):
        raise ValueError("Each domain must contain at least one acceptor.")
    if len(probabilities) == 1:
        probabilities = probabilities * len(sizes)
    if len(probabilities) != len(sizes) or any(p < 0 or p > 1 for p in probabilities):
        raise ValueError("Supply one up probability for all domains or one per domain, each in [0, 1].")
    total = sum(sizes)
    if not 1 <= phase1 <= total or not 1 <= phase2 <= total:
        raise ValueError(f"Each phase threshold must be between 1 and {total}.")
    if phase1 + phase2 <= total:
        raise ValueError("Some phase-1 and phase-2 quorums would be disjoint. Their sizes must sum to more than the acceptor count.")

    domains = list(zip(sizes, probabilities))
    shared = live_count_distribution(domains)
    independent = live_count_distribution((1, p) for size, p in domains for _ in range(size))
    outages = []
    for index, size in enumerate(sizes, start=1):
        remaining = total - size
        outages.append({"domain": index, "reachable_acceptors": remaining,
                        "phase1_reachable": remaining >= phase1, "phase2_reachable": remaining >= phase2})

    return {
        "schema_version": 1,
        "model": "Threshold quorums in one reachability snapshot. Each domain is independently up or down as a unit.",
        "probability_format": "exact rational string",
        "domains": [{"acceptors": size, "up_probability": str(p)} for size, p in domains],
        "phase1_size": phase1,
        "phase2_size": phase2,
        "minimum_cross_phase_intersection": phase1 + phase2 - total,
        "shared_domains": summarize(shared, phase1, phase2),
        "independent_acceptors": summarize(independent, phase1, phase2),
        "one_domain_down_all_others_up": outages,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domains", required=True, help="Acceptors per domain, e.g. 2,2,1")
    parser.add_argument("--domain-up", required=True, help="Common or comma-separated snapshot probabilities, e.g. 0.9 or 0.9,4/5,1")
    parser.add_argument("--phase1", required=True, type=int, help="Acceptors required to complete phase 1")
    parser.add_argument("--phase2", required=True, type=int, help="Acceptors required to complete phase 2")
    args = parser.parse_args()
    try:
        sizes = [int(value.strip()) for value in args.domains.split(",")]
        probabilities = [Fraction(value.strip()) for value in args.domain_up.split(",")]
        report = evaluate(sizes, probabilities, args.phase1, args.phase2)
    except (ValueError, ZeroDivisionError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
