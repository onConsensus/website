"""Measure the error of binary randomized response on a fixed synthetic cohort."""

import argparse
import json
import math
import random
from fractions import Fraction
from pathlib import Path

COHORT_SIZES = (256, 4096)
FLIP_BITS = (2, 3, 4)  # Flip probability 1/4, 1/8, or 1/16.
TRIALS = 10_000
BASE_SEED = 196503


def verify_small_case():
    """Sum the probabilities of all 16 report vectors for a four-person cohort."""
    truth = 0b0001
    mean = Fraction(0)
    mean_squared_error = Fraction(0)
    total_probability = Fraction(0)
    for observed in range(16):
        flips = (truth ^ observed).bit_count()
        probability = Fraction(1, 4) ** flips * Fraction(3, 4) ** (4 - flips)
        estimate = (Fraction(observed.bit_count(), 4) - Fraction(1, 4)) * 2
        total_probability += probability
        mean += probability * estimate
        mean_squared_error += probability * (estimate - Fraction(1, 4)) ** 2
    return (total_probability, mean, mean_squared_error) == (1, Fraction(1, 4), Fraction(3, 16))


def run_case(size, flip_bits):
    positives = size // 32
    truth = (1 << positives) - 1
    divisor = 2**flip_bits
    seed = BASE_SEED + size * 100 + flip_bits
    rng = random.Random(seed)
    sum_squared_error = 0
    yes_histogram = {}
    negative_estimates = 0
    missed_target = 0
    denominator = size * (divisor - 2)
    for _ in range(TRIALS):
        flip_mask = rng.getrandbits(size)
        for _ in range(flip_bits - 1):
            flip_mask &= rng.getrandbits(size)
        yes_reports = (truth ^ flip_mask).bit_count()
        yes_histogram[yes_reports] = yes_histogram.get(yes_reports, 0) + 1
        # The unrounded estimate is (Y/n - 1/d)/(1 - 2/d).
        numerator = divisor * yes_reports - size
        error = numerator - positives * (divisor - 2)
        sum_squared_error += error * error
        negative_estimates += numerator < 0
        missed_target += 50 * abs(error) > denominator

    if sum(yes_histogram.values()) != TRIALS:
        raise ValueError("Observed yes-count histogram must include exactly one count per trial")
    first_count = min(yes_histogram)
    frequencies = [yes_histogram.get(count, 0) for count in range(first_count, max(yes_histogram) + 1)]
    empirical_mse = sum_squared_error / (TRIALS * denominator**2)
    exact_mse = (divisor - 1) / (size * (divisor - 2) ** 2)
    if abs(empirical_mse / exact_mse - 1) > 0.08:
        raise ValueError(f"Simulated mean squared error differs by over 8% for {size=}, {divisor=}")
    return {
        "size": size,
        "positive_records": positives,
        "seed": seed,
        "yes_count_histogram": {"first_yes_count": first_count, "frequencies": frequencies},
        "flip_probability": 1 / divisor,
        "epsilon": round(math.log(divisor - 1), 8),
        "likelihood_ratio": divisor - 1,
        "exact_rmse_percentage_points": round(100 * math.sqrt(exact_mse), 6),
        "simulated_rmse_percentage_points": round(100 * math.sqrt(empirical_mse), 6),
        "trials_abs_error_over_two_percentage_points": missed_target,
        "trials_negative_estimate": negative_estimates,
        "direct_count_rmse_percentage_points": 100 * abs(truth.bit_count() - positives) / size,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, required=True)
    output = ap.parse_args().output
    if not verify_small_case():
        raise ValueError("Exact four-record control failed")
    cases = [run_case(size, bits) for size in COHORT_SIZES for bits in FLIP_BITS]
    if any(case["direct_count_rmse_percentage_points"] != 0 for case in cases):
        raise ValueError("Direct-count control failed")
    result = {
        "experiment": "binary-randomized-response",
        "schema_version": 1,
        "design": "Fixed cohort, exactly 1/32 positive. Every record reports once independently per trial. Estimates are unclipped.",
        "generator": "Python random.Random.getrandbits; AND independent masks to generate each flip probability. Public simulation seeds only.",
        "trials_per_case": TRIALS,
        "checks": {
            "exact_four_record_normalization_mean_and_mse": True,
            "all_simulated_mses_within_eight_percent_of_analytic_mse": True,
            "direct_counts_match_truth": True,
            "each_histogram_accounts_for_all_trials": True,
        },
        "cases": cases,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
