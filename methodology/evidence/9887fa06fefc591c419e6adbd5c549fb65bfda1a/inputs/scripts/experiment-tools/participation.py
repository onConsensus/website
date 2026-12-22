"""Size a randomized-response cohort when groups answer at different rates (Python 3.11+).

Companion to privacy.py for the participation study (#133). For a fixed cohort of
groups with known sizes and true rates, each member of group g responding
independently with probability p_g, it prints the expected estimate's bias
against the whole cohort's rate (the floor no number of reports removes) and the
expected number of responses a 2-point-style RMSE target needs, or "unreachable"
when the bias alone exceeds the target.

The bias comes from methodology/experiment-randomized-response-participation/
analytic.py. The variance uses privacy.py's convention, f(1 - f)/((1 - 2f)^2 m),
so complete participation gives privacy.plan()'s rmse_target_reports.
"""

import argparse
from decimal import Decimal
from fractions import Fraction
import importlib.util
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1] / "methodology" / "experiment-randomized-response-participation"
EXACT_LIMIT = 256   # cohorts up to this size are summed exactly in Fractions; larger ones use the decimal fallback


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ANALYTIC = _load("participation_analytic", STUDY / "analytic.py")


def fraction_argument(value):
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise argparse.ArgumentTypeError("supply a finite decimal or a fraction with nonzero denominator") from exc


def groups_argument(text):
    groups = []
    for item in text.split(","):
        size, sep, rate = item.partition(":")
        if not sep:
            raise argparse.ArgumentTypeError("each group is SIZE:RATE, e.g. 2048:0.25")
        try:
            groups.append((int(size), Fraction(rate)))
        except (ValueError, ZeroDivisionError) as exc:
            raise argparse.ArgumentTypeError(f"bad group {item!r}") from exc
    return groups


def responses_argument(text):
    return [fraction_argument(value) for value in text.split(",")]


def _fraction(value):
    return value if isinstance(value, Fraction) else Fraction(value)


def plan(flip, groups, response, target_rmse_pp):
    """groups: [(size, true rate)], response: [p_g]; all inputs exact. Two groups, as in the study."""
    if not 0 < flip < Fraction(1, 2):
        raise ValueError("--flip must be strictly between 0 and 0.5")
    if len(groups) != len(response):
        raise ValueError("--groups and --response must list the same number of groups")
    if len(groups) != 2:
        raise ValueError("the analytic model covers exactly two groups")
    for p in response:
        if not 0 < p <= 1:
            raise ValueError("response probabilities must lie in (0, 1]")
    if not 0 < target_rmse_pp <= 100:
        raise ValueError("--target-rmse-pp must be greater than 0 and at most 100")
    sizes, positives = [], []
    for size, rate in groups:
        if size < 1:
            raise ValueError("group sizes must be positive")
        if not 0 <= rate <= 1 or (rate * size).denominator != 1:
            raise ValueError("each group's rate times its size must be a whole number of positives in [0, size]")
        sizes.append(size)
        positives.append(int(rate * size))
    exact = sum(sizes) <= EXACT_LIMIT
    bias, tail = ANALYTIC.bias(tuple(sizes), tuple(positives), tuple(response), exact=exact)
    bias = _fraction(bias)
    target = target_rmse_pp / 100
    variance_per_response = flip * (1 - flip) / (1 - 2 * flip) ** 2
    if bias * bias >= target * target:
        needed = "unreachable"
    else:
        needed = math.ceil(variance_per_response / (target * target - bias * bias))
    expected = sum(n * p for n, p in zip(sizes, response))
    return {
        "schema_version": 1,
        "flip_probability": str(flip),
        "groups": [{"size": n, "positives": t, "response_probability": str(p)}
                   for n, t, p in zip(sizes, positives, response)],
        "cohort_rate": str(Fraction(sum(positives), sum(sizes))),
        "expected_responses": float(expected),
        "analytic_bias_pp": float(bias * 100),
        "analytic_bias": str(Decimal(bias.numerator) / Decimal(bias.denominator)),
        "analytic_method": "exact" if exact else "decimal fallback (50 digits, +/-12 sd window)",
        "analytic_tail": float(tail),
        "bias_floor_pp": float(abs(bias) * 100),
        "target_rmse_pp": str(target_rmse_pp),
        "responses_needed": needed,
        "cohort_meets_target": needed != "unreachable" and expected >= needed,
        "assumptions": "Two groups of fixed size and composition; members respond independently with their group's "
                       "probability; one independently flipped report per respondent; the estimate is "
                       "(Y/m - f)/(1 - 2f) against the whole cohort's rate, conditional on m >= 1.",
        "variance_convention": "f(1 - f)/((1 - 2f)^2 m) per expected response, as privacy.py's rmse_target_reports; "
                               "the respondents' changing composition is not added",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--flip", type=fraction_argument, required=True, help="probability a report reverses its bit")
    parser.add_argument("--groups", type=groups_argument, required=True,
                        help="SIZE:RATE per group, comma-separated, e.g. 2048:0.25,2048:0.0625")
    parser.add_argument("--response", type=responses_argument, required=True,
                        help="response probability per group, in (0, 1], e.g. 0.875,0.125")
    parser.add_argument("--target-rmse-pp", type=fraction_argument, required=True,
                        help="root mean squared error target in percentage points, e.g. 2")
    args = parser.parse_args()
    try:
        result = plan(args.flip, args.groups, args.response, args.target_rmse_pp)
    except (ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
