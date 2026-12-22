"""Replay the aggregate arithmetic of Maine's certified 2018 CD2 summary."""
import argparse
from decimal import Decimal
import json
from pathlib import Path


def audit(data):
    candidates = data["candidates"]
    inactive = data["inactive"]
    rounds = ("round_1", "round_2")
    continuing = {r: sum(row[r] for row in candidates.values()) for r in rounds}
    exhausted = {r: sum(row[r] for row in inactive.values()) for r in rounds}
    gained = {name: row["transfer"] for name, row in candidates.items() if row["transfer"] > 0}
    released = -sum(min(0, row["transfer"]) for row in candidates.values())
    newly_inactive = exhausted["round_2"] - exhausted["round_1"]
    finalists = sorted((n for n, row in candidates.items() if row["round_2"] > 0),
                       key=lambda n: candidates[n]["round_2"], reverse=True)
    if len(finalists) != 2 or candidates[finalists[0]]["round_2"] == candidates[finalists[1]]["round_2"]:
        raise ValueError("Expected two finalists with different totals in this case study")
    winner, runner_up = finalists
    winning_count = candidates[winner]["round_2"]
    denominators = {
        "final_round_continuing": continuing["round_2"],
        "first_round_continuing": continuing["round_1"],
        "all_reported_ballots": data["reported_total"]["round_2"],
    }
    checks = {
        "candidate_sums_match_continuing_rows": continuing == data["reported_continuing"],
        "every_row_transfer_matches_its_change": all(
            row["round_1"] + row["transfer"] == row["round_2"]
            for row in [*candidates.values(), *inactive.values()]),
        "total_population_conserved": len(set(data["reported_total"].values())) == 1 and
            all(continuing[r] + exhausted[r] == data["reported_total"][r] for r in rounds),
        "inactive_growth_matches_lost_continuing": newly_inactive == continuing["round_1"] - continuing["round_2"],
        "released_votes_reconcile": released == sum(gained.values()) + newly_inactive,
        "printed_majority_thresholds_match": all(
            continuing[r] // 2 + 1 == data["reported_threshold"][r] for r in rounds),
    }
    failures = [name for name, passed in checks.items() if not passed]
    if failures:
        raise ValueError("Inconsistent tally: " + ", ".join(failures))
    return {
        "checks": checks, "continuing": continuing, "inactive": exhausted,
        "newly_inactive": newly_inactive, "released_votes": released, "gained_votes": gained,
        "winner": winner, "final_margin": winning_count - candidates[runner_up]["round_2"],
        "denominator_comparison": {
            name: {"numerator": winning_count, "denominator": denom,
                   "percent": format(Decimal(100 * winning_count) / Decimal(denom), ".2f")}
            for name, denom in denominators.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, default=Path(__file__).with_name("rounds.json"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(json.loads(args.fixture.read_text(encoding="utf-8")))
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
