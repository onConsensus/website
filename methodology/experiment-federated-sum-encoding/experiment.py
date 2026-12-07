"""Measure clipping, nearest-even quantization and centered modular sums exactly."""

import argparse
from collections import Counter
from fractions import Fraction
from itertools import product
import json
from pathlib import Path


# Store readings in quarter-units so that inputs, errors and totals are integers.
LEVELS = (-6, -3, -1, 0, 1, 3, 6)
LIMIT = 4
CLIENTS = 4
SCALES = (2, 4, 8)
WIDTHS = (4, 5, 6, 7)


def encode(reading, scale):
    clipped = min(LIMIT, max(-LIMIT, reading))
    # At half a tick choose the even neighboring integer, including for negatives.
    lower, remainder = divmod(clipped * scale, 4)
    return lower + int(remainder > 2 or (remainder == 2 and lower % 2 == 1))


def centered(residue, modulus):
    return residue if residue < modulus // 2 else residue - modulus


def trace(readings, scale, bits):
    modulus = 2**bits
    ticks = [encode(x, scale) for x in readings]
    residue = sum(x % modulus for x in ticks) % modulus
    decoded = centered(residue, modulus)
    return {
        "readings_quarter_units": list(readings),
        "client_ticks": ticks,
        "raw_quarter_units": sum(readings),
        "clipped_quarter_units": sum(min(LIMIT, max(-LIMIT, x)) for x in readings),
        "ordinary_tick_sum": sum(ticks),
        "residue": residue,
        "decoded_ticks": decoded,
        "scale": scale,
        "bits": bits,
    }


def count_sums(scale):
    # Independent counting oracle: convolve the one-client histogram four times.
    tick_counts = Counter(encode(x, scale) for x in LEVELS)
    totals = Counter({0: 1})
    for _ in range(CLIENTS):
        expanded = Counter()
        for total, n in totals.items():
            for ticks, frequency in tick_counts.items():
                expanded[total + ticks] += n * frequency
        totals = expanded
    return totals


def study():
    checks = {}
    profiles = []
    for scale in SCALES:
        hist = count_sums(scale)
        allowed_ticks = [encode(x, scale) for x in LEVELS]
        max_tick = max(map(abs, allowed_ticks))
        safe_width = (CLIENTS * max_tick).bit_length() + 1
        checks[f"scale_{scale}_nearest_even_encoding"] = all(
            encode(x, scale) == round(min(LIMIT, max(-LIMIT, x)) * scale / 4)
            for x in LEVELS
        )  # All reference values are exactly representable in binary.
        for bits in WIDTHS:
            modulus = 2**bits
            wraps = rounding_changes = 0
            max_rounding_error = 0
            for row in product(LEVELS, repeat=CLIENTS):
                t = trace(row, scale, bits)
                wraps += t["decoded_ticks"] != t["ordinary_tick_sum"]
                # Eight integer units per physical unit cover every tested scale.
                rounding = abs(t["ordinary_tick_sum"] * (8 // scale)
                               - t["clipped_quarter_units"] * 2)
                rounding_changes += rounding != 0
                max_rounding_error = max(max_rounding_error, rounding)
            predicted = sum(n for s, n in hist.items() if s < -modulus // 2 or s >= modulus // 2)
            checks[f"scale_{scale}_width_{bits}_oracle_and_capacity"] = (
                sum(hist.values()) == len(LEVELS)**CLIENTS
                and wraps == predicted and (wraps == 0) == (bits >= safe_width)
                and max_rounding_error * scale <= 4 * CLIENTS
            )
            profiles.append({
                "scale": scale, "bits": bits, "wrap_cohorts": wraps,
                "rounding_changed_clipped_total_cohorts": rounding_changes,
                "max_abs_rounding_error_eighth_units": max_rounding_error,
                "minimum_safe_signed_bits": safe_width,
            })
    cases = [
        trace((3, 3, 3, 1), 2, 4),
        trace((3, 3, 3, 1), 4, 4),
        trace((3, 3, 3, 1), 4, 6),
        trace((6, 6, 6, 6), 4, 4),
        trace((-6, -6, -6, -6), 4, 5),
        trace((6, -6, 6, -6), 4, 4),
        trace((6, 6, 6, 6), 4, 5),
        trace((6, 6, 6, 6), 4, 6),
    ]
    checks["same_signed_readings_decode_to_three_then_negative_one_and_a_half"] = (
        [c["decoded_ticks"] for c in cases[:3]] == [6, -6, 10])
    checks["positive_and_balanced_totals_share_zero_residue"] = (
        cases[3]["residue"] == cases[5]["residue"] == 0
        and [cases[i]["ordinary_tick_sum"] for i in (3, 5)] == [16, 0])
    checks["five_bit_signed_boundary_is_asymmetric"] = (
        cases[4]["decoded_ticks"] == cases[4]["ordinary_tick_sum"] == -16
        and cases[6]["ordinary_tick_sum"] == 16 and cases[6]["decoded_ticks"] == -16
        and cases[7]["decoded_ticks"] == 16)
    # Article figures with no field of their own: the opening cohort's total and its four-bit reading, in units.
    opening = cases[1]
    reported = {"opening_total_units": str(Fraction(opening["clipped_quarter_units"], 4)),
                "opening_four_bit_decoded_units": str(Fraction(opening["decoded_ticks"], opening["scale"]))}
    checks["reported_values_match_traces"] = (
        Fraction(reported["opening_total_units"]) == Fraction(sum(opening["readings_quarter_units"]), 4)
        and Fraction(reported["opening_four_bit_decoded_units"]) * opening["scale"] == opening["decoded_ticks"]
        and opening["bits"] == 4)
    if not all(checks.values()):
        raise ValueError(checks)
    return {
        "reported": reported,
        "model": {
            "clients": CLIENTS, "input_levels_quarter_units": LEVELS,
            "clip_limit_quarter_units": LIMIT, "ordered_cohorts": len(LEVELS)**CLIENTS,
            "scale_unit": "integer ticks per physical unit",
            "rounding": "nearest integer, ties to even",
            "decoded_range_ticks": "[-2^(bits-1), 2^(bits-1)-1]",
        },
        "profiles": profiles, "example_traces": cases, "checks": checks,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    dest = parser.parse_args().output
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(study(), indent=2) + "\n", encoding="utf-8")
