"""Randomized response under group-dependent participation (#133), as registered in protocol/v1.json.

A fixed synthetic cohort of two groups with different true rates answers a binary
question by randomized response with flip probability 1/4. Each member of group g
responds with probability r_g/16. Within a stratum every participation pattern has
the same expected number of responses, and every cell uses the same random draws.
The study measures the bias of the usual estimate against the full cohort's true
rate, the coverage of the interval a practitioner would compute, and two RMSEs,
over 16 seed blocks of 2,048 trials per cell. analytic.py gives the expected
estimate for every cell.

Seeds: one random.Random per (stratum, block), seeded with the first 8 bytes of
SHA-256('<seed commit>/<stratum>/<block>'). The seed commit is SEED_COMMIT, the
commit that registered protocol v1 on main, unless --seed-commit names another
(the fresh-seed replication).
"""

import argparse
from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
import hashlib
import importlib.util
import json
from math import fsum, sqrt
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
PROTOCOL = HERE / "protocol" / "v1.json"

# The full SHA of the commit that adds protocol/v1.json to main (#218). Reviewers check it with
#   git log --diff-filter=A --format=%H -- methodology/experiment-randomized-response-participation/protocol/v1.json
SEED_COMMIT = "bbf1629dda0f99d9720488989edaeedd325bc278"

BLOCKS = 16
TRIALS = 2048
FLIP_MASKS = 2          # two AND-ed getrandbits masks: flip probability 1/4
DRAW_MASKS = 4          # four getrandbits masks: one 4-bit uniform draw per member
Z95 = 1.959964          # practitioner's interval
T_MULTIPLIER = 3.286039  # t(15) at 0.9975: simultaneous 95% over 10 contrasts (Bonferroni)
TOLERANCE_SE = 5
MSE_TOLERANCE = Fraction(8, 100)
MINIMUM_DIFFERENCE = 0.005
TARGET_HALF_WIDTH = 0.001
COVERAGE_THRESHOLD = Fraction(9, 10)
TAIL_LIMIT = Fraction(1, 10 ** 12)
ROUND = 8


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ANALYTIC = _load("participation_analytic", HERE / "analytic.py")


@dataclass(frozen=True)
class Cell:
    name: str
    response: tuple          # (r1, r2) in sixteenths
    positives: tuple         # (P1, P2)
    role: str                # uniform, uneven, complete or aligned


@dataclass(frozen=True)
class Stratum:
    name: str
    sizes: tuple
    expected: int            # expected responses in every participation and aligned cell
    exact: bool              # analytic value summed in full in Fractions (small) or by the decimal fallback
    cells: tuple = field(default=())


def _cells(positives, uniform, uneven, aligned_response, aligned_positives):
    out = [Cell(f"p{uniform[0]:02d}-{uniform[1]:02d}", uniform, positives, "uniform")]
    out += [Cell(f"p{r1:02d}-{r2:02d}", (r1, r2), positives, "uneven") for r1, r2 in uneven]
    out.append(Cell("p16-16", (16, 16), positives, "complete"))
    out.append(Cell(f"aligned-p{aligned_response[0]:02d}-{aligned_response[1]:02d}", aligned_response,
                    aligned_positives, "aligned"))
    return tuple(out)


STRATA = (
    Stratum("large-even", (2048, 2048), 2048, False,
            _cells((512, 128), (8, 8), ((10, 6), (12, 4), (14, 2), (6, 10), (4, 12), (2, 14)), (14, 2), (320, 320))),
    Stratum("large-skewed", (1024, 3072), 2048, False,
            _cells((256, 192), (8, 8), ((14, 6), (2, 10), (5, 9), (11, 7)), (14, 6), (112, 336))),
    Stratum("small", (32, 32), 8, True,
            _cells((8, 2), (2, 2), ((3, 1), (1, 3)), (3, 1), (5, 5))),
)


def block_seed(seed_commit, stratum, block):
    digest = hashlib.sha256(f"{seed_commit}/{stratum}/{block}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def below(masks, threshold, everyone):
    """Members whose 4-bit draw (bit k of the draw is bit i of masks[k]) is below threshold."""
    if threshold >= 16:
        return everyone
    result, equal = 0, everyone
    for k in range(DRAW_MASKS - 1, -1, -1):
        if threshold >> k & 1:
            result |= equal & ~masks[k]
            equal &= masks[k]
        else:
            equal &= ~masks[k]
    return result & everyone


@dataclass
class Settings:
    """The registered settings, and the test doubles the unit tests swap in."""
    seed_commit: str = SEED_COMMIT
    blocks: int = BLOCKS
    trials: int = TRIALS
    flip_masks: int = FLIP_MASKS
    threshold_shift: dict = field(default_factory=dict)    # cell id -> (d1, d2) added to the simulator's thresholds
    drop_censored: bool = False                            # test double: forget zero-response trials
    analytic_override: dict = field(default_factory=dict)  # cell id -> analytic bias
    replication: bool = False                              # True only when --seed-commit names another family


def simulate(stratum, settings):
    """Per cell and block: completed, censored, covered, and float sums of the three errors."""
    n1, n2 = stratum.sizes
    size = n1 + n2
    everyone = (1 << size) - 1
    group1 = (1 << n1) - 1
    group2 = everyone ^ group1
    truth = {cell.name: ((1 << cell.positives[0]) - 1) | (((1 << cell.positives[1]) - 1) << n1)
             for cell in stratum.cells}
    thresholds = {}
    for cell in stratum.cells:
        d1, d2 = settings.threshold_shift.get(f"{stratum.name}-{cell.name}", (0, 0))
        thresholds[cell.name] = (cell.response[0] + d1, cell.response[1] + d2)
    levels = sorted({t for pair in thresholds.values() for t in pair})
    table = {cell.name: [] for cell in stratum.cells}
    nested = True
    for block in range(settings.blocks):
        rng = random.Random(block_seed(settings.seed_commit, stratum.name, block))
        acc = {cell.name: {"errors": [], "cohort_sq": [], "respondent_sq": [], "covered": 0, "censored": 0}
               for cell in stratum.cells}
        for _ in range(settings.trials):
            masks = [rng.getrandbits(size) for _ in range(DRAW_MASKS)]
            flips = rng.getrandbits(size)
            for _ in range(settings.flip_masks - 1):
                flips &= rng.getrandbits(size)
            below_level = {t: below(masks, t, everyone) for t in levels}
            for low, high in zip(levels, levels[1:]):
                nested &= below_level[low] & ~below_level[high] == 0
            for cell in stratum.cells:
                t1, t2 = thresholds[cell.name]
                respondents = (below_level[t1] & group1) | (below_level[t2] & group2)
                m = respondents.bit_count()
                a = acc[cell.name]
                if m == 0:
                    if not settings.drop_censored:
                        a["censored"] += 1
                    continue
                true = truth[cell.name]
                yes = (respondents & (true ^ flips)).bit_count()
                held = (respondents & true).bit_count()
                positives = sum(cell.positives)
                # estimate - cohort rate = (4Y - m)/(2m) - P/N, as one correctly rounded division
                error = (size * (4 * yes - m) - 2 * m * positives) / (2 * m * size)
                respondent_error = (4 * yes - m - 2 * held) / (2 * m)
                half_width = Z95 * sqrt(yes * (m - yes) / m ** 3) / 0.5
                a["errors"].append(error)
                a["cohort_sq"].append(error * error)
                a["respondent_sq"].append(respondent_error * respondent_error)
                a["covered"] += abs(error) <= half_width
        for cell in stratum.cells:
            a = acc[cell.name]
            table[cell.name].append({"block": block, "completed": len(a["errors"]), "censored": a["censored"],
                                     "covered": a["covered"], "sum_error": fsum(a["errors"]),
                                     "sum_cohort_sq": fsum(a["cohort_sq"]),
                                     "sum_respondent_sq": fsum(a["respondent_sq"])})
    return table, nested


def analytic_values(stratum):
    """Exact (small) or decimal-fallback (large) analytic bias per cell, reusing R per response pattern."""
    shares = {}
    values = {}
    for cell in stratum.cells:
        response = tuple(Fraction(r, 16) for r in cell.response)
        if response not in shares:
            shares[response] = ANALYTIC.respondent_share(stratum.sizes, response, stratum.exact)
        share, tail = shares[response]
        (n1, n2), (t1, t2) = stratum.sizes, cell.positives
        pi1, pi2, rate = Fraction(t1, n1), Fraction(t2, n2), Fraction(t1 + t2, n1 + n2)
        if stratum.exact:
            exact = pi2 + (pi1 - pi2) * share - rate
            values[cell.name] = {"exact": exact, "value": exact, "tail": tail}
        else:
            with localcontext() as ctx:
                ctx.prec = ANALYTIC.DECIMAL_PRECISION
                ctx.rounding = ROUND_HALF_EVEN
                dec = lambda x: Decimal(x.numerator) / Decimal(x.denominator)
                value = dec(pi2 - rate) + dec(pi1 - pi2) * share
            values[cell.name] = {"exact": None, "value": value, "tail": tail}
    return values


def _decimal_text(value, places=20):
    with localcontext() as ctx:
        ctx.prec = ANALYTIC.DECIMAL_PRECISION
        ctx.rounding = ROUND_HALF_EVEN
        if isinstance(value, Fraction):
            value = Decimal(value.numerator) / Decimal(value.denominator)
        return str(value.quantize(Decimal(1).scaleb(-places)))


def block_means(rows):
    return [row["sum_error"] / row["completed"] for row in rows]


def mean_and_se(values):
    count = len(values)
    mean = fsum(values) / count
    variance = fsum((v - mean) ** 2 for v in values) / (count - 1)
    return mean, sqrt(variance) / sqrt(count)


def summarise(table, analytic, settings_trials, settings_blocks):
    """Every number in reported, from the per-block table and the analytic values alone."""
    cells = {"bias": {}, "coverage": {}, "rmse_cohort": {}, "rmse_respondents": {}, "censored": {}}
    contrasts = {}
    h2 = {}
    for stratum in STRATA:
        uniform = next(cell for cell in stratum.cells if cell.role == "uniform")
        for cell in stratum.cells:
            key = f"{stratum.name}-{cell.name}"
            rows = table[key]
            completed = sum(row["completed"] for row in rows)
            censored = sum(row["censored"] for row in rows)
            covered = sum(row["covered"] for row in rows)
            _, se = mean_and_se(block_means(rows))
            bias = fsum(row["sum_error"] for row in rows) / completed
            exact = analytic[key]
            cells["bias"][key] = {"simulated": round(bias, ROUND), "standard_error": round(se, ROUND),
                                  "analytic": float(exact["value"]), "analytic_decimal": _decimal_text(exact["value"]),
                                  "analytic_exact": None if exact["exact"] is None else str(exact["exact"]),
                                  "analytic_tail": float(exact["tail"]),
                                  "response_sixteenths": list(cell.response), "positives": list(cell.positives),
                                  "role": cell.role}
            cells["coverage"][key] = {"covered": covered, "completed": completed,
                                      "rate": round(covered / completed, ROUND)}
            cells["rmse_cohort"][key] = round(sqrt(fsum(row["sum_cohort_sq"] for row in rows) / completed), ROUND)
            cells["rmse_respondents"][key] = round(
                sqrt(fsum(row["sum_respondent_sq"] for row in rows) / completed), ROUND)
            cells["censored"][key] = {"censored": censored, "completed": completed,
                                      "trials": settings_trials * settings_blocks}
            if stratum.name != "small" and cell.role == "uneven":
                base = table[f"{stratum.name}-{uniform.name}"]
                differences = [a - b for a, b in zip(block_means(rows), block_means(base))]
                mean, se_d = mean_and_se(differences)
                half = T_MULTIPLIER * se_d
                low, high = mean - half, mean + half
                if low > MINIMUM_DIFFERENCE or high < -MINIMUM_DIFFERENCE:
                    verdict = "supported"
                elif low >= -MINIMUM_DIFFERENCE and high <= MINIMUM_DIFFERENCE:
                    verdict = "refuted"
                else:
                    verdict = "inconclusive"
                analytic_difference = float(analytic[key]["value"] - analytic[f"{stratum.name}-{uniform.name}"]["value"])
                contrasts[key] = {"against": f"{stratum.name}-{uniform.name}", "difference": round(mean, ROUND),
                                  "half_width": round(half, ROUND),
                                  "interval": [round(low, ROUND), round(high, ROUND)],
                                  "analytic_difference": analytic_difference, "verdict": verdict,
                                  "precision_miss": half > TARGET_HALF_WIDTH}
                h2[key] = {"coverage": round(covered / completed, ROUND), "covered": covered, "completed": completed,
                           "verdict": "supported" if covered < COVERAGE_THRESHOLD * completed else "refuted"}
    count = sum(len(stratum.cells) for stratum in STRATA)
    return {"design": {"cells": count, "trials_per_cell": settings_trials * settings_blocks,
                       "blocks": settings_blocks, "trials_per_block": settings_trials,
                       "cohorts": len(STRATA) * settings_trials * settings_blocks, "contrasts": len(contrasts),
                       "cell_trials": count * settings_trials * settings_blocks},
            "h1": {"contrasts": contrasts,
                   "supported": sum(c["verdict"] == "supported" for c in contrasts.values()),
                   "refuted": sum(c["verdict"] == "refuted" for c in contrasts.values()),
                   "inconclusive": sum(c["verdict"] == "inconclusive" for c in contrasts.values()),
                   "precision_misses": sum(c["precision_miss"] for c in contrasts.values()),
                   "multiplier": T_MULTIPLIER, "minimum_meaningful_difference": MINIMUM_DIFFERENCE},
            "h2": {"cells": h2, "supported": sum(c["verdict"] == "supported" for c in h2.values()),
                   "refuted": sum(c["verdict"] == "refuted" for c in h2.values()),
                   "threshold": str(COVERAGE_THRESHOLD)},
            "cells": cells}


def controls(table, analytic, reported, nested, settings):
    planned = settings.trials * settings.blocks
    bias = reported["cells"]["bias"]

    def within(key, target):
        rows = table[key]
        simulated = fsum(row["sum_error"] for row in rows) / sum(row["completed"] for row in rows)
        _, se = mean_and_se(block_means(rows))
        return abs(simulated - target) <= TOLERANCE_SE * se

    complete = True
    for stratum in STRATA:
        key = f"{stratum.name}-p16-16"
        rows = table[key]
        completed = sum(row["completed"] for row in rows)
        mse = fsum(row["sum_cohort_sq"] for row in rows) / completed
        expected = Fraction(3, 4 * sum(stratum.sizes))
        complete &= within(key, 0.0) and abs(Fraction(mse) - expected) <= MSE_TOLERANCE * expected
    small_exact = all(analytic[f"small-{name}"]["exact"] == 0
                      for name in ("p02-02", "aligned-p03-01"))
    unbiased = all(within(f"{stratum.name}-{cell.name}", 0.0) for stratum in STRATA if stratum.name != "small"
                   for cell in stratum.cells if cell.role in ("uniform", "aligned"))
    matches = all(within(key, float(analytic[key]["value"])) for key in table)
    accounting = (len(table) == 21 and all(len(rows) == settings.blocks
                                            and [row["block"] for row in rows] == list(range(settings.blocks))
                                            and all(row["completed"] + row["censored"] == settings.trials for row in rows)
                                            for rows in table.values())
                  and reported["design"]["cell_trials"] == 21 * planned
                  and sum(r["completed"] + r["censored"] for rows in table.values() for r in rows) == 21 * planned)
    equal = True
    for stratum in STRATA:
        n1, n2 = stratum.sizes
        counts = {n1 * c.response[0] + n2 * c.response[1] for c in stratum.cells if c.role != "complete"}
        equal &= counts == {16 * stratum.expected}
        for cell in stratum.cells:
            if cell.role == "aligned":
                rate = Fraction(sum(cell.positives), n1 + n2)
                equal &= Fraction(cell.positives[0], n1) == rate == Fraction(cell.positives[1], n2)
    tails = all(value["tail"] < TAIL_LIMIT for value in analytic.values())
    return {"complete_participation": complete, "small_stratum_exact": small_exact,
            "uniform_and_aligned_unbiased": unbiased, "simulation_matches_analytic": matches,
            "accounting": accounting, "equal_expected_count": equal, "nested_respondents": nested,
            "analytic_tail_bound": tails}


def run(settings=None):
    settings = settings or Settings()
    table, nested = {}, True
    analytic = {}
    for stratum in STRATA:
        rows, ok = simulate(stratum, settings)
        nested &= ok
        for name, cell_rows in rows.items():
            table[f"{stratum.name}-{name}"] = cell_rows
        for name, value in analytic_values(stratum).items():
            analytic[f"{stratum.name}-{name}"] = value
    for key, value in settings.analytic_override.items():
        analytic[key] = {"exact": Fraction(value), "value": Fraction(value), "tail": Fraction(0)}
    reported = summarise(table, analytic, settings.trials, settings.blocks)
    checks = controls(table, analytic, reported, nested, settings)
    # The written seed_commit is the one the draws used, and a run without --seed-commit uses the constant.
    # Byte equality with the committed result.json is the runner's digest comparison.
    checks["seed_commit_constant"] = settings.replication or settings.seed_commit == SEED_COMMIT
    # Recount from the serialised table: a JSON round trip, then summarise() again.
    reparsed = json.loads(json.dumps(table))
    checks["reported_recomputed"] = summarise(reparsed, analytic, settings.trials, settings.blocks) == reported
    return {"experiment": "experiment-randomized-response-participation", "schema_version": 1,
            "protocol": {"path": "methodology/experiment-randomized-response-participation/protocol/v1.json",
                         "sha256": hashlib.sha256(PROTOCOL.read_bytes()).hexdigest()},
            "seed_commit": settings.seed_commit, "registered_seed_commit": SEED_COMMIT,
            "registered_seeds": settings.seed_commit == SEED_COMMIT,
            "model": {"flip_probability": "1/4", "estimate": "(Y/m - 1/4)/(1/2), unclipped; m = 0 is censored",
                      "interval": "estimate +/- 1.959964 sqrt(p(1 - p)/m)/(1/2), p = Y/m, unclipped",
                      "generator": "per (stratum, block) random.Random(first 8 bytes of SHA-256('<seed commit>/"
                                   "<stratum>/<block>')); per trial four getrandbits(N) draw masks, then two "
                                   "AND-ed getrandbits(N) flip masks; member i is bit i",
                      "analytic": "small stratum: exact Fractions over every (m1, m2); large strata: the registered "
                                  "decimal fallback at 50 significant digits inside a window of at least +/-12 sd, "
                                  "with the discarded mass exact",
                      "strata": {s.name: {"sizes": list(s.sizes), "expected_responses": s.expected,
                                          "cells": [f"{s.name}-{c.name}" for c in s.cells]} for s in STRATA}},
            "blocks": table, "reported": reported, "checks": checks}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seed-commit", help="rerun the registered analysis under another seed family "
                                              "(the fresh-seed replication); default: the registering commit")
    args = parser.parse_args()
    if args.seed_commit is not None and (len(args.seed_commit) != 40
                                         or any(c not in "0123456789abcdef" for c in args.seed_commit)):
        parser.error("--seed-commit must be a full 40-character lowercase commit SHA")
    settings = Settings(seed_commit=args.seed_commit or SEED_COMMIT, replication=args.seed_commit is not None)
    result = run(settings)
    args.output.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
