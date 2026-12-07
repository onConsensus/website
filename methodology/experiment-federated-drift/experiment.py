"""Compare deterministic full-participation FedAvg and FedProx on scalar quadratics."""

import argparse
import json
from fractions import Fraction
from pathlib import Path


COUNTS = (60, 30, 10)
SLOPES_AT_ZERO = (-1, 1, 3)
CURVATURES = {"shared": (2, 2, 2), "unequal": (1, 3, 5)}
STEP_SIZE = Fraction(1, 8)
START = Fraction(2)
ROUNDS = 40


def mean(values):
    return sum(n * value for n, value in zip(COUNTS, values)) / Fraction(sum(COUNTS))


def pooled_loss(x, curvatures):
    # F_i(x) = h_i/2 * (x + g_i/h_i)^2. Its slope is h_i*x + g_i.
    return mean(
        Fraction((h * x + g) ** 2, 2 * h)
        for h, g in zip(curvatures, SLOPES_AT_ZERO)
    )


def communication_round(anchor, curvatures, steps, mu):
    local_results = []
    for h, g in zip(curvatures, SLOPES_AT_ZERO):
        x = anchor
        for _ in range(steps):
            gradient = h * x + g + mu * (x - anchor)
            x -= STEP_SIZE * gradient
        local_results.append(x)
    return mean(local_results)


def affine_map(curvatures, steps, mu):
    """Derive A, B in next_w = A*w + B using a finite geometric sum per site."""
    response = [
        (1 - (1 - STEP_SIZE * (h + mu)) ** steps) / (h + mu)
        for h in curvatures
    ]
    slope = 1 - mean(h * r for h, r in zip(curvatures, response))
    intercept = -mean(g * r for g, r in zip(SLOPES_AT_ZERO, response))
    return slope, intercept


def run():
    rows = []
    exact_loss = {}
    checks = {
        "same_pooled_minimizer_and_curvature": True,
        "all_round_maps_are_contractions": True,
        "all_iterated_endpoints_match_closed_form_exactly": True,
        "one_step_matches_pooled_gradient_descent": True,
        "shared_curvature_has_zero_fixed_point_error": True,
    }
    for profile, curvatures in CURVATURES.items():
        curvature = mean(curvatures)
        optimum = -mean(SLOPES_AT_ZERO) / curvature
        checks["same_pooled_minimizer_and_curvature"] &= optimum == 0 and curvature == 2
        for steps in (1, 4, 16):
            for mu in (0, 2):
                x = START
                for _ in range(ROUNDS):
                    x = communication_round(x, curvatures, steps, mu)
                slope, intercept = affine_map(curvatures, steps, mu)
                fixed_point = intercept / (1 - slope)
                predicted = fixed_point + slope**ROUNDS * (START - fixed_point)
                checks["all_round_maps_are_contractions"] &= abs(slope) < 1
                checks["all_iterated_endpoints_match_closed_form_exactly"] &= x == predicted
                if steps == 1:
                    central = optimum + (1 - STEP_SIZE * curvature) ** ROUNDS * (START - optimum)
                    checks["one_step_matches_pooled_gradient_descent"] &= x == central
                if profile == "shared":
                    checks["shared_curvature_has_zero_fixed_point_error"] &= fixed_point == optimum
                exact_loss[profile, steps, mu] = pooled_loss(x, curvatures) - pooled_loss(optimum, curvatures)
                rows.append({
                    "curvature_profile": profile,
                    "method": "FedAvg" if mu == 0 else "FedProx",
                    "local_steps": steps,
                    "mu": mu,
                    "model_after_40_rounds": float(x),
                    "fixed_point": float(fixed_point),
                    "round_contraction": float(slope),
                    "excess_pooled_loss": float(pooled_loss(x, curvatures) - pooled_loss(optimum, curvatures)),
                })
    # Numbers the article quotes, stored so its claims can bind them.
    avg, prox = exact_loss["unequal", 16, 0], exact_loss["unequal", 16, 2]
    reported = {
        "unequal_16_step_excess_loss_reduction": {"numerator": float(avg - prox), "denominator": float(avg)},
        "local_gradient_evaluations": {str(steps): steps * len(COUNTS) * ROUNDS for steps in (1, 4, 16)},
    }
    by_key = {(r["curvature_profile"], r["local_steps"], r["mu"]): r["excess_pooled_loss"] for r in rows}
    checks["reported_values_match_rows"] = (
        reported["unequal_16_step_excess_loss_reduction"]["denominator"] == by_key["unequal", 16, 0]
        and 0 < avg - prox < avg
        and abs(reported["unequal_16_step_excess_loss_reduction"]["numerator"]
                - (by_key["unequal", 16, 0] - by_key["unequal", 16, 2])) < 1e-15
        and all(reported["local_gradient_evaluations"][str(steps)] == steps * len(CURVATURES["unequal"]) * ROUNDS
                for steps in (1, 4, 16)))
    if not all(checks.values()):
        raise ValueError(f"Failed mathematical checks: {checks}")
    return {
        "experiment": "federated_drift",
        "parameters": {
            "sample_counts": COUNTS, "local_slopes_at_zero": SLOPES_AT_ZERO,
            "curvature_profiles": CURVATURES, "learning_rate": str(STEP_SIZE),
            "initial_model": int(START), "rounds": ROUNDS, "participation": "all clients",
            "local_solver": "fixed-step full-batch gradient descent",
            "local_objective": "h_i / 2 * (x + g_i / h_i)^2 + mu / 2 * (x - round_start)^2",
            "target_objective": "sample-weighted mean of unpenalized local objectives",
            "arithmetic": "exact fractions during simulation and validation; JSON metrics as binary64",
        },
        "checks": checks,
        "reported": reported,
        "rows": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    output = parser.parse_args().output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(run(), indent=2, allow_nan=False) + "\n", encoding="utf-8")
