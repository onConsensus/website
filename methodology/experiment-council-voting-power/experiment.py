"""Replay the original EEC qualified-majority rules on every coalition and order."""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import combinations, permutations
import json
from math import factorial
from pathlib import Path


# Treaty establishing the EEC (1957), Article 148(2), in treaty order.
WEIGHTS = {"BE": 2, "DE": 4, "FR": 4, "IT": 4, "LU": 1, "NL": 2}
QUOTA = 12
RULES = {"commission_proposal": 0, "other_qualified_majority": 4}
MEMBERS = tuple(WEIGHTS)
SETS_WITHOUT_ONE_MEMBER = 2 ** (len(MEMBERS) - 1)
ORDERS = factorial(len(MEMBERS))


def joined(coalition):
    return [country for country in MEMBERS if country in coalition]


def order_pivot(order, minimum_members):
    weight = 0
    for count, member in enumerate(order, 1):
        weight += WEIGHTS[member]
        if weight >= QUOTA and count >= minimum_members:
            return member
    raise ValueError("The full council did not meet the rule")


def study():
    coalitions = [
        frozenset(members)
        for size in range(len(MEMBERS) + 1)
        for members in combinations(MEMBERS, size)
    ]
    weights = {group: sum(WEIGHTS[m] for m in group) for group in coalitions}
    results = {}
    for name, minimum in RULES.items():
        results[name] = {
            group: weights[group] >= QUOTA and len(group) >= minimum for group in coalitions
        }

    pivots = {name: Counter() for name in RULES}
    transitions = Counter()
    for order in permutations(MEMBERS):
        before = order_pivot(order, RULES["commission_proposal"])
        after = order_pivot(order, RULES["other_qualified_majority"])
        pivots["commission_proposal"][before] += 1
        pivots["other_qualified_majority"][after] += 1
        transitions[before, after] += 1

    checks = {}
    measures = {}
    for name, approved in results.items():
        winning = [group for group in coalitions if approved[group]]
        minimal = [group for group in winning if all(not approved[group - {m}] for m in group)]
        swings = {
            member: [
                group for group in coalitions
                if member not in group and not approved[group] and approved[group | {member}]
            ]
            for member in MEMBERS
        }
        total_swings = sum(map(len, swings.values()))
        by_member = {}
        for member in MEMBERS:
            count = len(swings[member])
            pivot_count = pivots[name][member]
            by_member[member] = {
                "swing_predecessors": [joined(group) for group in swings[member]],
                "swings": count,
                "absolute_banzhaf": str(Fraction(count, SETS_WITHOUT_ONE_MEMBER)),
                "normalized_banzhaf": str(Fraction(count, total_swings)),
                "pivotal_orders": pivot_count,
                "shapley_shubik": str(Fraction(pivot_count, ORDERS)),
            }
        measures[name] = {
            "minimum_affirmative_members": RULES[name],
            "winning_coalitions": len(winning),
            "minimal_winning_coalitions": [joined(group) for group in minimal],
            "total_swings": total_swings,
            "members": by_member,
        }
        # Each order with a given pivotal predecessor set has two freely ordered blocks.
        checks[f"{name}_subset_formula_matches_every_order_count"] = all(
            sum(factorial(len(group)) * factorial(len(MEMBERS) - 1 - len(group))
                for group in swings[member]) == pivots[name][member]
            for member in MEMBERS
        )
        checks[f"{name}_every_order_has_one_pivot"] = sum(pivots[name].values()) == ORDERS

    # Independent published control: Mayer (2018), Table 1. Scaled integers
    # represent its absolute Penrose-Banzhaf and Shapley-Shubik values
    # rounded to five decimal places, in the treaty's member order.
    published = {
        "commission_proposal": ([18750, 31250, 31250, 31250, 0, 18750],
                                [15000, 23333, 23333, 23333, 0, 15000]),
        "other_qualified_majority": ([21875, 28125, 28125, 28125, 3125, 21875],
                                     [16667, 21667, 21667, 21667, 1667, 16667]),
    }
    for name, (banzhaf, shapley) in published.items():
        members = measures[name]["members"]
        checks[f"{name}_matches_both_published_index_columns"] = all(
            [round(Fraction(members[m][field]) * 100000) for m in MEMBERS] == expected
            for field, expected in (("absolute_banzhaf", banzhaf), ("shapley_shubik", shapley))
        )

    changed = [group for group in coalitions
               if results["commission_proposal"][group] != results["other_qualified_majority"][group]]
    shifted = sum(count for (first, second), count in transitions.items() if first != second)
    checks["only_the_three_four_vote_members_change_coalition_verdict"] = (
        changed == [frozenset(("DE", "FR", "IT"))]
    )
    checks["pivot_changes_exactly_when_three_heaviest_are_first"] = all(
        (order_pivot(order, 0) != order_pivot(order, 4))
        == (set(order[:3]) == {"DE", "FR", "IT"})
        for order in permutations(MEMBERS)
    )
    serialized = json.loads(json.dumps([
        {"affirmative_members": joined(group), **{name: approved[group] for name, approved in results.items()}}
        for group in coalitions]))
    reported = {"coalitions_with_changed_verdict": [joined(group) for group in changed]}
    # Recount from the serialized coalition list, the form a reader sees in result.json.
    checks["reported_lists_match_case_list"] = reported["coalitions_with_changed_verdict"] == [
        row["affirmative_members"] for row in serialized if row["commission_proposal"] != row["other_qualified_majority"]]
    if not all(checks.values()):
        raise ValueError(checks)

    return {
        "study": "experiment-council-voting-power",
        "weights": WEIGHTS,
        "quota": QUOTA,
        "total_coalitions": len(coalitions),
        "total_orders": ORDERS,
        "other_member_configurations_per_member": SETS_WITHOUT_ONE_MEMBER,
        "rules": measures,
        "coalitions": [
            {"affirmative_members": joined(group), "weight": weights[group],
             **{name: approved[group] for name, approved in results.items()}}
            for group in coalitions
        ],
        "orders_with_changed_pivot": shifted,
        "paired_order_pivots": [
            {"commission_proposal_pivot": first, "other_qualified_majority_pivot": second,
             "orders": count}
            for (first, second), count in sorted(transitions.items())
        ],
        "reported": reported,
        "checks": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(study(), indent=2) + "\n", encoding="utf-8")
