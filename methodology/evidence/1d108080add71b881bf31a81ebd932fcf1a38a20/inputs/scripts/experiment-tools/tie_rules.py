"""Show how the tie rule changes a one-seat enlargement under Hamilton and Jefferson (#131).

For given group weights and a starting council size h, this prints both methods'
allocations at h and h + 1 seats under the chosen tie rule, the complete tie set
at each size, the transition's stratum (S0 no tie, S1 ties only among equal
weights, S2 other ties), and whether some group loses a seat under each named
rule and under every, some or no priority order.

Rules: index (label order, earliest group first; also called low-index),
high-index, larger-weight (larger weights first, then label order) and
smaller-weight (smaller weights first, then label order). Group indices start at
zero. The method is the published one in
methodology/experiment-apportionment-ties/experiment.py, loaded by path.

Example:
  python3 scripts/experiment-tools/tie_rules.py --weights 1,4,25 --seats 10 --rule smaller-weight
  python3 scripts/experiment-tools/tie_rules.py --write-vectors scripts/experiment-tools/tie-vectors.json
"""
import argparse
import importlib.util
from math import factorial
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("apportionment_ties_method",
                                               ROOT / "methodology/experiment-apportionment-ties/experiment.py")
METHOD = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(METHOD)

MAX_GROUPS = 8   # the order count enumerates the induced orders of the tied groups: 8! = 40,320 at most
NAMES = {"index": "index", "low-index": "index", "high-index": "high_index",
         "larger-weight": "larger_weight", "smaller-weight": "smaller_weight"}
VECTOR_CASES = (((1, 4, 25), 10), ((6, 6, 2), 10), ((2, 6, 22), 7), ((1, 1, 28), 14), ((1, 1, 1), 1),
                ((3, 3, 1, 1), 5), ((5, 5, 10, 11), 9), ((7, 11, 13), 12))


def parse_weights(text):
    parts = text.split(",")
    if not text or any(not part.strip().isdigit() for part in parts):
        raise ValueError("Supply comma-separated positive integer weights, e.g. 1,4,25.")
    weights = tuple(int(part) for part in parts)
    if len(weights) < 2 or min(weights) < 1:
        raise ValueError("Supply at least two groups, each with a positive weight.")
    return weights


def report(weights, seats, rule="index"):
    weights = tuple(weights)
    if len(weights) < 2 or any(type(w) is not int or w < 1 for w in weights):
        raise ValueError("Supply at least two groups, each with a positive integer weight.")
    if len(weights) > MAX_GROUPS:
        raise ValueError(f"Supply at most {MAX_GROUPS} groups: counting the priority orders that lose a seat "
                         f"enumerates the orders of the tied groups, which grows as n!.")
    if type(seats) is not int or seats < 0:
        raise ValueError("The starting council size must be a non-negative integer.")
    if rule not in NAMES:
        raise ValueError(f"Unknown rule {rule!r}; choose one of {', '.join(sorted(NAMES))}.")
    chosen = NAMES[rule]
    order = METHOD.priority(chosen, weights)
    out = {"schema_version": 1, "weights": list(weights), "seats": seats, "rule": rule,
           "priority_order": list(order), "group_indices": "zero-based, in the input order", "methods": {}}
    for method in METHOD.METHODS:
        before = METHOD.normalise(METHOD.TIES[method](weights, seats))
        after = METHOD.normalise(METHOD.TIES[method](weights, seats + 1))
        allocate = METHOD.ALLOCATE[method]
        at = lambda size, o: list(allocate(weights, size, o))
        losses = {}
        for name in ("index", "high_index", "larger_weight", "smaller_weight"):
            o = METHOD.priority(name, weights)
            losses[name] = METHOD.loss(allocate(weights, seats, o), allocate(weights, seats + 1, o))
        count = METHOD.orders_losing(before, after, len(weights))
        out["methods"][method] = {
            "before": {"allocation": at(seats, order), "tie_set": [list(m) for m in METHOD.members(before)],
                       "tied_groups": list(before[1])},
            "after": {"allocation": at(seats + 1, order), "tie_set": [list(m) for m in METHOD.members(after)],
                      "tied_groups": list(after[1])},
            "stratum": METHOD.stratum(weights, before, after),
            "loses_a_seat": losses[chosen],
            "loses_a_seat_by_rule": losses,
            "priority_orders_losing": {"count": count, "of": factorial(len(weights))},
            "some_tie_resolution_loses": METHOD.inconsistent(before, after),
        }
    return out


def vectors():
    return {"schema_version": 1,
            "source": "methodology/experiment-apportionment-ties/experiment.py (scripts/experiment-tools/tie_rules.py --write-vectors)",
            "cases": [report(weights, seats, rule) for weights, seats in VECTOR_CASES
                      for rule in ("index", "larger-weight", "smaller-weight")]}


def vectors_text():
    """One case per line, so a changed case shows as one changed line."""
    data = vectors()
    lines = ",\n".join("    " + json.dumps(case, sort_keys=True, separators=(",", ":")) for case in data.pop("cases"))
    head = json.dumps(data, indent=2, sort_keys=True)[:-2]
    return f'{head},\n  "cases": [\n{lines}\n  ]\n}}\n'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weights", help="positive integer weights in label order, e.g. 1,4,25")
    parser.add_argument("--seats", type=int, help="starting council size h; h + 1 is computed too")
    parser.add_argument("--rule", default="index", help="index, low-index, high-index, larger-weight or smaller-weight")
    parser.add_argument("--write-vectors", type=Path, help="write the cross-language test vectors to this file")
    args = parser.parse_args(argv)
    if args.write_vectors:
        args.write_vectors.write_text(vectors_text(), encoding="utf-8")
        return 0
    if args.weights is None or args.seats is None:
        parser.error("--weights and --seats are required")
    try:
        result = report(parse_weights(args.weights), args.seats, args.rule)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
