"""Compare the published federated schedules at a specified loss and compute budget."""

import argparse
from decimal import Decimal
from fractions import Fraction
import json
from pathlib import Path
import runpy

STUDY_PATH = Path(__file__).resolve().parents[2] / "methodology/experiment-federated-drift/experiment.py"
STUDY = runpy.run_path(str(STUDY_PATH))


def compare(profile, target, max_rounds, max_gradients):
    if target < 0 or min(max_rounds, max_gradients) < 0:
        raise ValueError("The target loss and both budgets must be nonnegative.")
    curvatures = STUDY["CURVATURES"][profile]
    clients = len(curvatures)
    curvature = STUDY["mean"](curvatures)
    optimum = -STUDY["mean"](STUDY["SLOPES_AT_ZERO"]) / curvature
    rows = []
    for steps in (1, 4, 16):
        gradients_per_round = clients * steps
        limit = min(max_rounds, max_gradients // gradients_per_round)
        for mu in (0, 2):
            slope, intercept = STUDY["affine_map"](curvatures, steps, mu)
            model = STUDY["START"]
            for round_number in range(limit + 1):
                excess_loss = curvature * (model - optimum) ** 2 / 2
                if excess_loss <= target or round_number == limit:
                    break
                model = slope * model + intercept
            rows.append({
                "method": "FedProx" if mu else "FedAvg", "mu": mu, "local_steps": steps,
                "met_target": excess_loss <= target, "rounds": round_number,
                "client_gradient_evaluations": round_number * gradients_per_round,
                "excess_pooled_loss": str(Decimal(excess_loss.numerator) / Decimal(excess_loss.denominator)),
            })
    return {
        "profile": profile, "target_excess_loss": str(target), "max_rounds": max_rounds,
        "max_client_gradient_evaluations": max_gradients,
        "stopping_rule": "First round at or below the target, otherwise the last affordable round.",
        "model": "Three full-participation scalar quadratic clients; each client step costs one full local gradient evaluation.",
        "schedules": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, choices=STUDY["CURVATURES"])
    parser.add_argument("--target-loss", required=True, help="Maximum excess pooled objective, e.g. 0.05")
    parser.add_argument("--max-rounds", required=True, type=int)
    parser.add_argument("--max-gradients", required=True, type=int, help="Total client gradient evaluations")
    args = parser.parse_args()
    try:
        report = compare(args.profile, Fraction(args.target_loss), args.max_rounds, args.max_gradients)
    except (ValueError, ZeroDivisionError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
