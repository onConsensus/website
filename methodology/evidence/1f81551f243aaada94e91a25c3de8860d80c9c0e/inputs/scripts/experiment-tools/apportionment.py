"""Check the effect of adding one council seat with fixed group weights."""

import argparse
import json
from pathlib import Path
import runpy


ROOT = Path(__file__).resolve().parents[2]
METHOD = runpy.run_path(str(ROOT / "methodology/experiment-apportionment/experiment.py"))


def allocation_summary(allocation, bounds):
    violations = []
    for group, (actual, (lower, upper)) in enumerate(zip(allocation, bounds)):
        if not lower <= actual <= upper:
            violations.append({"group_index": group, "seats": actual, "lower_quota": lower, "upper_quota": upper})
    return {"allocation": allocation, "quota_violations": violations}


def compare(weights, seats):
    if not weights or any(type(weight) is not int or weight < 1 for weight in weights):
        raise ValueError("Supply a positive integer weight for each group.")
    if type(seats) is not int or seats < 0:
        raise ValueError("The starting seat count must be a nonnegative integer.")

    total = sum(weights)
    snapshots = []
    for size in (seats, seats + 1):
        bounds = []
        for weight in weights:
            whole, remainder = divmod(weight * size, total)
            bounds.append((whole, whole + bool(remainder)))
        hamilton, tied = METHOD["hamilton"](weights, size)
        jefferson = METHOD["jefferson"](weights, size)
        snapshots.append({
            "seats": size,
            "quota_bounds": [{"lower": lo, "upper": hi} for lo, hi in bounds],
            "hamilton": {**allocation_summary(hamilton, bounds), "cutoff_tie": tied},
            "jefferson": allocation_summary(jefferson, bounds),
        })

    before, after = snapshots
    losses = {}
    for rule in ("hamilton", "jefferson"):
        losses[rule] = [
            {"group_index": group, "before": old, "after": new}
            for group, (old, new) in enumerate(zip(before[rule]["allocation"], after[rule]["allocation"]))
            if new < old
        ]

    return {
        "schema_version": 1,
        "weights": list(weights),
        "group_indices": "zero-based, in the input order",
        "tie_rule": "lowest group index wins",
        "minimum_guaranteed_seats": 0,
        "before": before,
        "after": after,
        "seat_losses": losses,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", required=True, help="Positive integer group weights in tie-break order, e.g. 2,6,22")
    parser.add_argument("--seats", required=True, type=int, help="Starting council size; also computes one additional seat")
    args = parser.parse_args()
    try:
        weights = [int(value.strip()) for value in args.weights.split(",")]
        report = compare(weights, args.seats)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
