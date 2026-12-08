"""Size a fixed cohort for one binary randomized-response aggregate (Python 3.11+)."""

import argparse
import json
import math
from decimal import Decimal, ROUND_CEILING, localcontext
from fractions import Fraction


def decimal_value(ratio):
    return Decimal(ratio.numerator) / Decimal(ratio.denominator)


def fraction_argument(value):
    try:
        return Fraction(value)
    except (ValueError, ZeroDivisionError) as exc:
        raise argparse.ArgumentTypeError("supply a finite decimal or a fraction with nonzero denominator") from exc


def plan(flip, margin_pp, confidence):
    """Inputs are exact fractions. Confidence applies to the independent flips."""
    if not 0 < flip < Fraction(1, 2):
        raise ValueError("--flip must be strictly between 0 and 0.5")
    if not 0 < margin_pp <= 100:
        raise ValueError("--margin-pp must be greater than 0 and at most 100")
    if not 0 < confidence < 1:
        raise ValueError("--confidence must be strictly between 0 and 1")

    # An error of margin_pp in the unbiased estimate corresponds to this error
    # in the observed fraction of reports. The latter is a mean of 0/1 values.
    reported_margin = (1 - 2 * flip) * margin_pp / 100
    rate = 2 * reported_margin**2
    odds = (1 - flip) / flip
    log_argument = 2 / (1 - confidence)
    with localcontext() as ctx:
        # Keep integer precision even for cohorts above the binary64 exact range.
        ctx.prec = 32 + max(len(str(x.denominator)) for x in (rate, flip, confidence))
        sufficient = decimal_value(log_argument).ln() / decimal_value(rate)
        sufficient_reports = int(sufficient.to_integral_value(rounding=ROUND_CEILING))
        epsilon = float(decimal_value(odds).ln())

    return {
        "schema_version": 1,
        "flip_probability": str(flip),
        "margin_percentage_points": str(margin_pp),
        "confidence": str(confidence),
        "epsilon_per_report": epsilon,
        "hoeffding_sufficient_reports": sufficient_reports,
        "rmse_target_reports": math.ceil(flip * (1 - flip) / reported_margin**2),
        "assumptions": "Fixed binary cohort, one independently flipped report per member, known common flip probability, one unclipped aggregate.",
        "hoeffding_interpretation": "For any fixed cohort composition, this many reports suffice for the requested absolute error and confidence over independent flips. The bound can be conservative.",
        "rmse_interpretation": "This many reports attain the requested root mean squared error over flips. This criterion measures average squared error.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flip", type=fraction_argument, required=True, help="probability that a report reverses its true bit")
    parser.add_argument("--margin-pp", type=fraction_argument, required=True, help="absolute margin in percentage points, e.g. 2")
    parser.add_argument("--confidence", type=fraction_argument, required=True, help="coverage probability, e.g. 0.95")
    args = parser.parse_args()
    try:
        result = plan(args.flip, args.margin_pp, args.confidence)
        print(json.dumps(result, indent=2, allow_nan=False))
    except (ValueError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
