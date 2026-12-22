"""Tests for the participation study (#133) and its sizing tool.

Data exposure: every simulation here uses the development seed families below and
reduced trials. None runs under the registered seed commit, which the study's
experiment.py uses only when it writes result.json, or under e4119ba, the seed commit
of the D9 fresh-seed replication, which addresses the protocol's limit that the
implementer knew the registered seed family.
"""

from fractions import Fraction as F
import dataclasses
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import participation
from privacy import plan as privacy_plan

HERE = Path(__file__).resolve().parent
STUDY = HERE.parents[1] / "methodology" / "experiment-randomized-response-participation"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


METHOD = _load("participation_experiment", STUDY / "experiment.py")
ANALYTIC = METHOD.ANALYTIC
DEV, OTHER = "0" * 40, "1" * 40
assert METHOD.SEED_COMMIT not in (DEV, OTHER)
TRIALS = 256   # x 16 blocks = 4,096 trials per cell

# The analytic values depend on the stratum only (about 2.5 s for all three), so the tests compute them once.
_ANALYTIC_CACHE = {}
_analytic_values = METHOD.analytic_values


def _cached_analytic_values(stratum):
    if stratum.name not in _ANALYTIC_CACHE:
        _ANALYTIC_CACHE[stratum.name] = _analytic_values(stratum)
    return dict(_ANALYTIC_CACHE[stratum.name])


METHOD.analytic_values = _cached_analytic_values


def dev_run(seed=DEV, trials=TRIALS, **changes):
    """run() under a development seed family; never the registered one."""
    assert seed != METHOD.SEED_COMMIT
    changes.setdefault("replication", True)
    return METHOD.run(METHOD.Settings(seed_commit=seed, trials=trials, **changes))


def digest(result):
    return hashlib.sha256(json.dumps(result, indent=1).encode("utf-8")).hexdigest()


class ParticipationStudyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = dev_run()

    def test_every_control_passes_under_development_seeds(self):
        self.assertEqual(self.baseline["checks"], {name: True for name in self.baseline["checks"]})
        self.assertEqual(len(self.baseline["checks"]), 10)
        design = self.baseline["reported"]["design"]
        self.assertEqual((design["cells"], design["contrasts"], design["trials_per_cell"]), (21, 10, 16 * TRIALS))
        self.assertFalse(self.baseline["registered_seeds"])

    def test_registered_design_counts(self):
        cells = sum(len(stratum.cells) for stratum in METHOD.STRATA)
        self.assertEqual(cells, 21)
        self.assertEqual(METHOD.BLOCKS * METHOD.TRIALS, 32768)
        self.assertEqual(cells * METHOD.BLOCKS * METHOD.TRIALS, 688128)
        self.assertEqual(len(METHOD.STRATA) * METHOD.BLOCKS * METHOD.TRIALS, 98304)

    def test_one_flip_mask_breaks_complete_participation(self):
        checks = dev_run(flip_masks=1)["checks"]
        self.assertFalse(checks["complete_participation"])

    def test_a_dropped_zero_response_trial_breaks_accounting(self):
        # One sixteenth in each group of the small uniform cell censors about 1.6% of trials.
        shift = {"small-p02-02": (-1, -1)}
        kept = dev_run(threshold_shift=shift)
        self.assertGreater(sum(row["censored"] for row in kept["blocks"]["small-p02-02"]), 0)
        self.assertTrue(kept["checks"]["accounting"])
        self.assertFalse(dev_run(threshold_shift=shift, drop_censored=True)["checks"]["accounting"])

    def test_a_changed_seed_commit_changes_the_digest_and_the_constant_check(self):
        other = dev_run(seed=OTHER)
        self.assertNotEqual(digest(other), digest(self.baseline))
        self.assertNotEqual(other["blocks"], self.baseline["blocks"])
        self.assertFalse(dev_run(trials=16, replication=False)["checks"]["seed_commit_constant"])
        self.assertEqual(METHOD.block_seed(DEV, "small", 0), METHOD.block_seed(DEV, "small", 0))
        self.assertNotEqual(METHOD.block_seed(DEV, "small", 0), METHOD.block_seed(OTHER, "small", 0))

    def test_the_same_seed_reproduces_the_digest(self):
        self.assertEqual(digest(dev_run()), digest(self.baseline))

    def test_a_uniform_cell_given_a_nonzero_analytic_bias_fails_the_exact_control(self):
        checks = dev_run(trials=16, analytic_override={"small-p02-02": F(1, 100)})["checks"]
        self.assertFalse(checks["small_stratum_exact"])

    def test_a_threshold_off_by_one_sixteenth_fails_simulation_matches_analytic(self):
        checks = dev_run(threshold_shift={"large-even-p02-14": (1, 0)})["checks"]
        self.assertFalse(checks["simulation_matches_analytic"])

    def test_a_changed_reported_number_is_caught_by_the_recount(self):
        reparsed = json.loads(json.dumps(self.baseline["blocks"]))
        analytic = {}
        for stratum in METHOD.STRATA:
            for name, value in METHOD.analytic_values(stratum).items():
                analytic[f"{stratum.name}-{name}"] = value
        recount = METHOD.summarise(reparsed, analytic, TRIALS, METHOD.BLOCKS)
        self.assertEqual(recount, self.baseline["reported"])
        reparsed["large-even-p14-02"][0]["covered"] += 1
        self.assertNotEqual(METHOD.summarise(reparsed, analytic, TRIALS, METHOD.BLOCKS), self.baseline["reported"])

    def test_the_comparator_matches_integer_comparison(self):
        import random
        rng = random.Random(7)
        everyone = (1 << 64) - 1
        for _ in range(20):
            masks = [rng.getrandbits(64) for _ in range(4)]
            for threshold in range(17):
                expected = sum(1 << i for i in range(64)
                               if sum(((masks[k] >> i) & 1) << k for k in range(4)) < threshold)
                self.assertEqual(METHOD.below(masks, threshold, everyone), expected)

    def test_cli_rejects_a_malformed_seed_commit(self):
        with tempfile.TemporaryDirectory() as scratch:
            bad = subprocess.run([sys.executable, "-I", str(STUDY / "experiment.py"), "--output",
                                  str(Path(scratch) / "r.json"), "--seed-commit", "abc"],
                                 capture_output=True, text=True)
        self.assertEqual(bad.returncode, 2)


class AnalyticTests(unittest.TestCase):
    def test_uniform_and_aligned_small_cells_are_exactly_unbiased(self):
        for response, positives in (((F(2, 16), F(2, 16)), (8, 2)), ((F(3, 16), F(1, 16)), (5, 5))):
            value, tail = ANALYTIC.bias((32, 32), positives, response, exact=True)
            self.assertEqual((value, tail), (0, 0))

    def test_the_analytic_fields_reproduce_the_committed_result(self):
        """analytic, analytic_decimal, analytic_exact and analytic_tail depend on the registered model only, not on the
        seeds, so the committed result.json pins them: a change of DECIMAL_PRECISION, the window or the rounding
        (40 digits turns the registered '-0E-20' into '0E-20') fails here."""
        committed = json.loads((STUDY / "result.json").read_text(encoding="utf-8"))["reported"]["cells"]["bias"]
        self.assertEqual(ANALYTIC.DECIMAL_PRECISION, 50)
        for stratum in METHOD.STRATA:
            values = _cached_analytic_values(stratum)
            for cell in stratum.cells:
                key, value = f"{stratum.name}-{cell.name}", values[cell.name]
                with self.subTest(key):
                    self.assertEqual(METHOD._decimal_text(value["value"]), committed[key]["analytic_decimal"])
                    self.assertEqual(float(value["value"]), committed[key]["analytic"])
                    self.assertEqual(None if value["exact"] is None else str(value["exact"]), committed[key]["analytic_exact"])
                    self.assertEqual(float(value["tail"]), committed[key]["analytic_tail"])

    def test_exact_and_decimal_paths_agree(self):
        for sizes, positives, response in (((64, 64), (16, 4), (F(14, 16), F(2, 16))),
                                           ((96, 160), (40, 8), (F(3, 4), F(1, 5)))):
            exact, _ = ANALYTIC.bias(sizes, positives, response, exact=True)
            decimal, tail = ANALYTIC.bias(sizes, positives, response)
            self.assertLess(abs(F(decimal) - exact), F(1, 10 ** 30) + tail)

    def test_brute_force_respondent_share(self):
        sizes, response = (3, 2), (F(1, 3), F(3, 4))
        total = share = F(0)
        for m1 in range(4):
            for m2 in range(3):
                from math import comb
                p = (comb(3, m1) * response[0] ** m1 * (1 - response[0]) ** (3 - m1)
                     * comb(2, m2) * response[1] ** m2 * (1 - response[1]) ** (2 - m2))
                if m1 + m2:
                    total += p
                    share += p * F(m1, m1 + m2)
        self.assertEqual(ANALYTIC.respondent_share(sizes, response, exact=True), (share / total, 0))

    def test_large_windows_leave_a_negligible_tail(self):
        for stratum in METHOD.STRATA:
            if not stratum.exact:
                for cell in stratum.cells:
                    _, tail = ANALYTIC.respondent_share(stratum.sizes, tuple(F(r, 16) for r in cell.response))
                    self.assertLess(tail, METHOD.TAIL_LIMIT)

    def test_response_outside_the_unit_interval_is_rejected(self):
        for bad in (F(0), F(-1, 4), F(17, 16)):
            with self.assertRaises(ValueError):
                ANALYTIC.respondent_share((4, 4), (bad, F(1, 2)), exact=True)


class SizingToolTests(unittest.TestCase):
    TOOL = HERE / "participation.py"

    def cli(self, *args):
        return subprocess.run([sys.executable, str(self.TOOL), *args], capture_output=True, text=True)

    def test_complete_participation_agrees_with_privacy_plan(self):
        result = participation.plan(F(1, 4), [(2048, F(1, 4)), (2048, F(1, 16))], [F(1), F(1)], F(2))
        self.assertEqual(result["analytic_bias_pp"], 0)
        self.assertEqual(result["responses_needed"], 1875)
        self.assertEqual(result["responses_needed"], privacy_plan(F(1, 4), F(2), F(95, 100))["rmse_target_reports"])
        self.assertTrue(result["cohort_meets_target"])

    def test_a_bias_above_the_target_is_unreachable(self):
        result = participation.plan(F(1, 4), [(32, F(1, 4)), (32, F(1, 16))], [F(3, 16), F(1, 16)], F(1, 100))
        self.assertGreater(result["bias_floor_pp"], F(1, 100))
        self.assertEqual(result["responses_needed"], "unreachable")
        self.assertFalse(result["cohort_meets_target"])

    def test_a_bias_raises_the_responses_needed(self):
        uneven = participation.plan(F(1, 4), [(32, F(1, 4)), (32, F(1, 16))], [F(3, 16), F(1, 16)], F(20))
        uniform = participation.plan(F(1, 4), [(32, F(1, 4)), (32, F(1, 16))], [F(1, 8), F(1, 8)], F(20))
        self.assertEqual(uniform["analytic_bias_pp"], 0)
        self.assertGreater(uneven["responses_needed"], uniform["responses_needed"])

    def test_registered_downstream_example_runs(self):
        out = self.cli("--flip", "0.25", "--groups", "2048:0.25,2048:0.0625", "--response", "0.875,0.125",
                       "--target-rmse-pp", "2")
        self.assertEqual(out.returncode, 0, out.stderr)
        result = json.loads(out.stdout)
        self.assertEqual(result["analytic_method"], "decimal fallback (50 digits, +/-12 sd window)")
        self.assertEqual([g["positives"] for g in result["groups"]], [512, 128])
        self.assertEqual(result["expected_responses"], 2048)

    def test_response_probabilities_outside_the_unit_interval_exit_non_zero(self):
        for response in ("0,1", "1.5,0.5", "-0.25,0.5"):
            out = self.cli("--flip", "0.25", "--groups", "2048:0.25,2048:0.0625", f"--response={response}",
                           "--target-rmse-pp", "2")
            self.assertEqual(out.returncode, 2, response)
            self.assertIn("(0, 1]", out.stderr)

    def test_group_lists_of_unequal_length_exit_non_zero(self):
        out = self.cli("--flip", "0.25", "--groups", "2048:0.25,2048:0.0625", "--response", "0.5",
                       "--target-rmse-pp", "2")
        self.assertEqual(out.returncode, 2)
        self.assertIn("same number of groups", out.stderr)

    def test_other_invalid_inputs_exit_non_zero(self):
        for args in (("--flip", "0.5", "--groups", "4:0.25,4:0.25", "--response", "1,1", "--target-rmse-pp", "2"),
                     ("--flip", "0.25", "--groups", "5:0.25,4:0.25", "--response", "1,1", "--target-rmse-pp", "2"),
                     ("--flip", "0.25", "--groups", "4-0.25,4:0.25", "--response", "1,1", "--target-rmse-pp", "2")):
            self.assertEqual(self.cli(*args).returncode, 2, args)


# ---- Independent recount and decision rules (review of #248, items 3 and 4) ----

PROTOCOL_TEXT = (STUDY / "protocol" / "v1.json").read_text(encoding="utf-8")


def _noise(block, scale):
    """A fixed, non-constant pattern over the 16 blocks with mean 0."""
    return scale * ((block * 7) % 5 - 2)


def hand_built_table(blocks=16, completed=100):
    """A per-block table for all 21 cells with chosen block means, written without the simulator.

    large-even contrasts: p10-06 supported (+2 points, tight); p12-04 refuted (0, tight); p14-02 inconclusive
    (+0.5 points, wide) and a precision miss; p06-10 refuted just inside +0.5 points (+0.45) and p04-12
    supported just outside -0.5 points (-0.55), so a minimum difference of 0.4 or 0.6 points changes a verdict.
    Coverage: p10-06 95 of 100 (H2 refuted), p06-10 exactly 90 of 100 (refuted at the boundary), every other
    cell 80 (supported). Small cells carry 2 more censored trials per block.

    Every cell has its own data: each stratum and each role has its own offset, each uneven cell its own
    offset (in sevenths, so contrast means do not terminate) and its own noise scale and phase, and every cell
    its own spread pattern, coverage percentage (61 to 81, except the two H2 cells above and small-p16-16 at
    0, an integral rate), censored trials (its serial number in block 0, except p06-10, which must stay a
    multiple of 10 for its exact 90%) and respondent sum of squares, which also varies by block apart from the
    completed count. Completed trials also vary by block (completed, completed - 10, completed - 20), so pooled
    means differ from means of block means. A test checks that every field summarise() derives per cell takes
    a different value in each cell (21, or 10 for the contrasts and H2).
    """
    shift = {"large-even-p10-06": (0.02, 0.0001), "large-even-p12-04": (0.0, 0.0001),
             "large-even-p14-02": (0.005, 0.002), "large-even-p06-10": (0.0045, 0.00001),
             "large-even-p04-12": (-0.0055, 0.00001)}
    covered = {"large-even-p10-06": 95, "large-even-p06-10": 90, "small-p16-16": 0}
    stratum_offset = {"large-even": 0.0, "large-skewed": 0.0013, "small": -0.0009}
    role_offset = {"uniform": 0.0, "aligned": 0.0007, "complete": -0.0011}
    table = {}
    serial = 0
    for stratum in METHOD.STRATA:
        for cell in stratum.cells:
            key = f"{stratum.name}-{cell.name}"
            serial += 1
            rows = []
            for b in range(blocks):
                trim = serial if b == 0 and key != "large-even-p06-10" else 0
                done = completed - 10 * (b % 3) - (2 if stratum.name == "small" else 0) - trim
                spread = 2e-6 * serial * ((b * (serial % 5 + 1)) % 3 - 1)
                base = 0.001 * (b % 4 - 1.5) + stratum_offset[stratum.name] + spread
                if cell.role == "uneven":
                    offset, scale = shift.get(key, (0.03 + serial / 7000, 0.0001 * (1 + serial / 10)))
                    mean = base + offset + 1e-6 / 7 * serial + _noise(b + serial, scale)
                else:
                    mean = base + role_offset[cell.role]
                rows.append({"block": b, "completed": done, "censored": completed - done,
                             "covered": covered.get(key, 60 + serial) * done // 100,
                             "sum_error": mean * done, "sum_cohort_sq": (mean * mean + 0.0004 * (1 + b % 2)) * done,
                             "sum_respondent_sq": (0.0003 + 0.00001 * serial) * (1 + (b % 4) / 7) * done})
            table[key] = rows
    return table


def hand_built_analytic():
    """Analytic values in the run's two shapes: exact Fractions (small stratum) and 50-digit Decimals with no
    exact form (large strata), every large-stratum tail nonzero.

    Most values do not terminate (sevenths and thirds), so their 20-place decimal depends on the rounding mode
    and on the number of places. Below 1e-6 the decimal text is in exponent form. Five cells test the decimal
    text at its edges:
      large-skewed-p08-08  a negative zero Decimal, '-0E-20';
      small-p02-02         a positive Fraction below 5e-21 (1e-25), '0E-20', unlike its float;
      small-p16-16         an exact tie at 20 places with an even last digit (half to even rounds down,
                           half up rounds up);
      small-aligned-p03-01 a Fraction just above a tie only past the 40th digit, so dividing at 28 or 40
                           digits instead of 50 makes it a tie and rounds it down;
      large-even-p16-16    a Decimal tie plus 1e-45, so it rounds up only if the 1e-45 term is kept.
    """
    from decimal import Decimal, localcontext
    out = {}
    serial = 0
    for stratum in METHOD.STRATA:
        for index, cell in enumerate(stratum.cells):
            serial += 1
            key = f"{stratum.name}-{cell.name}"
            exact = F(cell.response[0] - cell.response[1], 448) + F(serial, 3 * 10 ** 9)
            if stratum.exact:
                out[key] = {"exact": exact, "value": exact, "tail": F(0)}
            else:
                with localcontext() as ctx:
                    ctx.prec = 50
                    digits = Decimal(exact.numerator) / Decimal(exact.denominator) + Decimal(serial).scaleb(-45)
                out[key] = {"exact": None, "value": digits, "tail": F(serial, 10 ** 16)}
    tie = F(2234567890123456786, 10 ** 20) + F(5, 10 ** 21)
    out["small-p02-02"].update(exact=F(1, 10 ** 25), value=F(1, 10 ** 25))
    out["small-p16-16"].update(exact=tie, value=tie)
    near = F(-4742551366548127108, 10 ** 20) - F(5, 10 ** 21) - F(1, 3 * 10 ** 46)
    out["small-aligned-p03-01"].update(exact=near, value=near)
    out["large-skewed-p08-08"]["value"] = Decimal("-0")
    with localcontext() as ctx:
        ctx.prec = 50
        out["large-even-p16-16"]["value"] = Decimal("0.01234567890123456788") + Decimal("5E-21") + Decimal("1E-45")
    return out


def decimal_text(value, places=20):
    """The 20-place text summarise() must report, from the decimal module's documented rules and the exact value:
    round half to even at 20 places, then to-scientific-string (plain unless the adjusted exponent is below -6;
    a zero keeps its sign and prints as 0E-20)."""
    from decimal import Decimal
    negative = value.is_signed() if isinstance(value, Decimal) else value < 0
    coefficient = str(abs(round(F(value) * 10 ** places)))     # round() on a Fraction is half to even, exactly
    adjusted = len(coefficient) - 1 - places
    if adjusted >= -6:
        whole = len(coefficient) - places
        text = (coefficient[:whole] + "." + coefficient[whole:] if whole > 0
                else "0." + "0" * -whole + coefficient)
    else:
        text = coefficient[0] + ("." + coefficient[1:] if len(coefficient) > 1 else "") + f"E{adjusted}"
    return ("-" if negative else "") + text


def recount(table, analytic, trials, blocks):
    """The whole reported tree, from the protocol's definitions, without summarise() or its helpers.

    Floats are left unrounded; mismatches() rounds them to 8 places. Constants are the protocol's literals.
    Strata are taken in the registered result's order, not METHOD.STRATA's.
    """
    strata = [next(s for s in METHOD.STRATA if s.name == name) for name in STRATUM_ORDER]
    out = {"bias": {}, "coverage": {}, "rmse_cohort": {}, "rmse_respondents": {}, "censored": {}}
    means = {key: [r["sum_error"] / r["completed"] for r in rows] for key, rows in table.items()}
    exact = {key: F(value["value"]) for key, value in analytic.items()}      # Decimal and Fraction, exactly
    contrasts, h2 = {}, {}
    for stratum in strata:
        for cell in stratum.cells:
            key = f"{stratum.name}-{cell.name}"
            rows = table[key]
            completed = sum(r["completed"] for r in rows)
            covered = sum(r["covered"] for r in rows)
            value = analytic[key]
            out["bias"][key] = {
                "simulated": float(sum(F(r["sum_error"]) for r in rows)) / completed,
                "standard_error": statistics.stdev(means[key]) / math.sqrt(blocks),
                "analytic": float(exact[key]),
                "analytic_decimal": decimal_text(value["value"]),
                "analytic_exact": None if value["exact"] is None else str(F(value["exact"])),
                "analytic_tail": float(F(value["tail"])),
                "response_sixteenths": list(cell.response), "positives": list(cell.positives), "role": cell.role}
            out["coverage"][key] = {"covered": covered, "completed": completed, "rate": covered / completed}
            out["rmse_cohort"][key] = math.sqrt(float(sum(F(r["sum_cohort_sq"]) for r in rows)) / completed)
            out["rmse_respondents"][key] = math.sqrt(float(sum(F(r["sum_respondent_sq"]) for r in rows)) / completed)
            out["censored"][key] = {"censored": sum(r["censored"] for r in rows), "completed": completed,
                                    "trials": trials * blocks}
            if stratum.name == "small" or cell.role != "uneven":
                continue
            uniform = f"{stratum.name}-p08-08"
            d = [a - b for a, b in zip(means[key], means[uniform])]
            mean = statistics.fmean(d)
            half = 3.286039 * statistics.stdev(d) / math.sqrt(blocks)   # protocol: t(15), Bonferroni over 10
            low, high = mean - half, mean + half
            if low > 0.005 or high < -0.005:                              # wholly outside [-0.5, +0.5] points
                verdict = "supported"
            elif low >= -0.005 and high <= 0.005:                         # wholly inside
                verdict = "refuted"
            else:
                verdict = "inconclusive"
            contrasts[key] = {"against": uniform, "difference": mean, "half_width": half, "interval": [low, high],
                              "analytic_difference": float(exact[key] - exact[uniform]), "verdict": verdict,
                              "precision_miss": half > 0.001}
            h2[key] = {"coverage": covered / completed, "covered": covered, "completed": completed,
                       "verdict": "supported" if covered * 10 < 9 * completed else "refuted"}  # fewer than 90%
    cells = sum(len(stratum.cells) for stratum in strata)
    count = lambda items, name: sum(item["verdict"] == name for item in items.values())
    return {"design": {"cells": cells, "trials_per_cell": trials * blocks, "blocks": blocks,
                       "trials_per_block": trials, "cohorts": len(strata) * trials * blocks,
                       "contrasts": len(contrasts), "cell_trials": cells * trials * blocks},
            "h1": {"contrasts": contrasts, "supported": count(contrasts, "supported"),
                   "refuted": count(contrasts, "refuted"), "inconclusive": count(contrasts, "inconclusive"),
                   "precision_misses": sum(c["precision_miss"] for c in contrasts.values()),
                   "multiplier": 3.286039, "minimum_meaningful_difference": 0.005},
            "h2": {"cells": h2, "supported": count(h2, "supported"), "refuted": count(h2, "refuted"),
                   "threshold": "9/10"},
            "cells": out}


STRATUM_ORDER = ("large-even", "large-skewed", "small")     # the order of every per-cell map in result.json
ANALYTIC_FIELDS = {"analytic", "analytic_tail", "analytic_difference"}


def mismatches(reported, counted, path=""):
    """Every difference between summarise() output and the recount, key by key; no field goes unchecked.

    Maps must have the same keys in the same order (result.json is written in that order). Simulated floats
    must equal the recount rounded to 8 places (allowing the recount one unit in the last place of float
    arithmetic before rounding). Analytic floats must agree to 1e-12 relative. analytic_decimal must be the
    exact text decimal_text() gives. Integers, strings, booleans and None must match in type and value.
    """
    if isinstance(counted, dict):
        if not isinstance(reported, dict) or list(reported) != list(counted):
            return [f"{path}: keys {list(reported) if isinstance(reported, dict) else reported}"]
        return [m for key in counted for m in mismatches(reported[key], counted[key], f"{path}.{key}")]
    if isinstance(counted, list):
        if not isinstance(reported, list) or len(reported) != len(counted):
            return [path]
        return [m for i, (a, b) in enumerate(zip(reported, counted)) for m in mismatches(a, b, f"{path}[{i}]")]
    name = path.rsplit(".", 1)[-1]
    if isinstance(counted, bool) or counted is None or isinstance(counted, str):
        ok = type(reported) is type(counted) and reported == counted
    elif isinstance(counted, int):
        ok = type(reported) is int and reported == counted
    elif name in ANALYTIC_FIELDS:
        ok = type(reported) is float and math.isclose(reported, counted, rel_tol=1e-12, abs_tol=0.0)
    else:
        nearby = (math.nextafter(counted, -math.inf), counted, math.nextafter(counted, math.inf))
        ok = type(reported) is float and reported in {round(value, 8) for value in nearby}
    return [] if ok else [path]


def summarise_mutations():
    """The eight changes to summarise()'s output that the #250 review found unchecked, applied to a copy."""
    def h(reported, f):
        reported = json.loads(json.dumps(reported))
        f(reported)
        return reported
    cells = lambda r: r["cells"]
    first_contrast = lambda r: r["h1"]["contrasts"]["large-even-p10-06"]
    return {
        "analytic_difference sign": lambda r: h(r, lambda x: first_contrast(x).update(
            analytic_difference=-first_contrast(x)["analytic_difference"])),
        "analytic negated": lambda r: h(r, lambda x: [v.update(analytic=-v["analytic"])
                                                      for v in cells(x)["bias"].values()]),
        "analytic_tail zero": lambda r: h(r, lambda x: [v.update(analytic_tail=0.0)
                                                        for v in cells(x)["bias"].values()]),
        "interval reversed": lambda r: h(r, lambda x: first_contrast(x).update(
            interval=first_contrast(x)["interval"][::-1])),
        "precision_misses zero": lambda r: h(r, lambda x: x["h1"].update(precision_misses=0)),
        "h2 coverage 1 - rate": lambda r: h(r, lambda x: [v.update(coverage=1 - v["coverage"])
                                                          for v in x["h2"]["cells"].values()]),
        "h2 covered + 1": lambda r: h(r, lambda x: [v.update(covered=v["covered"] + 1)
                                                    for v in x["h2"]["cells"].values()]),
        "coverage covered + 1": lambda r: h(r, lambda x: [v.update(covered=v["covered"] + 1)
                                                          for v in cells(x)["coverage"].values()]),
    }


class RecountAndDecisionRuleTests(unittest.TestCase):
    TRIALS, BLOCKS = 100, 16

    def setUp(self):
        self.table = hand_built_table(self.BLOCKS, self.TRIALS)
        self.analytic = hand_built_analytic()
        self.reported = METHOD.summarise(self.table, self.analytic, self.TRIALS, self.BLOCKS)
        self.counted = recount(self.table, self.analytic, self.TRIALS, self.BLOCKS)

    def test_summarise_agrees_with_the_independent_recount(self):
        self.assertEqual(mismatches(self.reported, self.counted), [])

    def test_all_three_h1_verdicts_and_both_h2_verdicts_are_reached(self):
        contrasts = self.reported["h1"]["contrasts"]
        self.assertEqual(contrasts["large-even-p10-06"]["verdict"], "supported")
        self.assertEqual(contrasts["large-even-p12-04"]["verdict"], "refuted")
        self.assertEqual(contrasts["large-even-p14-02"]["verdict"], "inconclusive")
        self.assertTrue(contrasts["large-even-p14-02"]["precision_miss"])
        self.assertFalse(contrasts["large-even-p10-06"]["precision_miss"])
        h2 = self.reported["h2"]["cells"]
        self.assertEqual(h2["large-even-p10-06"]["verdict"], "refuted")
        self.assertEqual(h2["large-even-p06-10"]["verdict"], "refuted")   # exactly 90%: "90% or more" refutes
        self.assertEqual(h2["large-even-p02-14"]["verdict"], "supported")
        self.assertEqual(contrasts["large-even-p06-10"]["verdict"], "refuted")      # +0.45 points, inside
        self.assertEqual(contrasts["large-even-p04-12"]["verdict"], "supported")    # -0.55 points, outside
        self.assertEqual((self.reported["h1"]["supported"], self.reported["h1"]["refuted"],
                          self.reported["h1"]["inconclusive"], self.reported["h1"]["precision_misses"]),
                         (7, 2, 1, 1))

    def test_the_recount_catches_changed_reported_numbers(self):
        for change in ("bias", "coverage", "h2"):
            with self.subTest(change):
                reported = json.loads(json.dumps(self.reported))
                if change == "bias":
                    for value in reported["cells"]["bias"].values():
                        value["simulated"] += 0.5
                elif change == "coverage":
                    for value in reported["cells"]["coverage"].values():
                        value["rate"] = 1 - value["rate"]
                else:
                    cell = reported["h2"]["cells"]["large-even-p10-06"]
                    cell["verdict"] = "supported" if cell["verdict"] == "refuted" else "refuted"
                self.assertNotEqual(mismatches(reported, self.counted), [])

    def test_every_field_summarise_reports_is_recounted(self):
        def leaves(tree, path=""):
            if isinstance(tree, dict):
                return {leaf for key, value in tree.items() for leaf in leaves(value, f"{path}.{key}")}
            return {path}
        self.assertEqual(leaves(self.reported), leaves(self.counted))

    def test_the_review_mutations_of_summarise_output_are_caught(self):
        for name, mutate in summarise_mutations().items():
            with self.subTest(name):
                self.assertNotEqual(mismatches(mutate(self.reported), self.counted), [])

    def test_the_recount_review_mutations_of_summarise_are_caught(self):
        """The #256 and #267 reviews' mutations, each of which passed an earlier fixture or comparator."""
        from decimal import ROUND_DOWN, ROUND_HALF_UP, Context, Decimal
        import functools
        rows = self.table
        text = METHOD._decimal_text
        uniform = {s.name: f"{s.name}-{next(c.name for c in s.cells if c.role == 'uniform')}" for s in METHOD.STRATA}
        aligned = {s.name: f"{s.name}-{next(c.name for c in s.cells if c.role == 'aligned')}" for s in METHOD.STRATA}

        def edited(f):
            reported = json.loads(json.dumps(self.reported))
            f(reported)
            return reported

        def stratum_of(key):
            return next(s.name for s in METHOD.STRATA if key.startswith(s.name + "-") and
                        key[len(s.name) + 1:] in {c.name for c in s.cells})

        def respondents_from_uniform(r):
            for key in r["cells"]["rmse_respondents"]:
                r["cells"]["rmse_respondents"][key] = self.reported["cells"]["rmse_respondents"][uniform[stratum_of(key)]]

        def block_mean_bias(r):
            for key, value in r["cells"]["bias"].items():
                value["simulated"] = round(statistics.fmean(METHOD.block_means(rows[key])), METHOD.ROUND)

        def block_mean_rmse(r):
            for key in r["cells"]["rmse_cohort"]:
                r["cells"]["rmse_cohort"][key] = round(math.sqrt(statistics.fmean(
                    row["sum_cohort_sq"] / row["completed"] for row in rows[key])), METHOD.ROUND)

        def rebased(base_of):
            def f(r):
                for key, contrast in r["h1"]["contrasts"].items():
                    base = base_of(stratum_of(key))
                    d = [a - b for a, b in zip(METHOD.block_means(rows[key]), METHOD.block_means(rows[base]))]
                    mean, se = METHOD.mean_and_se(d)
                    half = METHOD.T_MULTIPLIER * se
                    contrast.update(difference=round(mean, METHOD.ROUND), half_width=round(half, METHOD.ROUND),
                                    interval=[round(mean - half, METHOD.ROUND), round(mean + half, METHOD.ROUND)])
            return f

        def copied(fields, source_of):
            def f(r):
                for field in fields:
                    entries = r["cells"][field]
                    for key in list(entries):
                        source = source_of(key)
                        if source:
                            entries[key] = self.reported["cells"][field][source]
            return f

        def first_uneven(key):
            stratum = next(s for s in METHOD.STRATA if s.name == stratum_of(key))
            cell = next(c for c in stratum.cells if f"{stratum.name}-{c.name}" == key)
            return f"{stratum.name}-{next(c.name for c in stratum.cells if c.role == 'uneven')}" \
                if cell.role == "uneven" else None

        def skewed_contrasts_from_first(r):
            first = self.reported["h1"]["contrasts"]["large-skewed-p14-06"]
            for key, contrast in r["h1"]["contrasts"].items():
                if key.startswith("large-skewed-"):
                    contrast.update({k: v for k, v in first.items() if k != "against"})

        def respondents(pool):
            def f(r):
                for key in r["cells"]["rmse_respondents"]:
                    r["cells"]["rmse_respondents"][key] = round(pool(rows[key]), METHOD.ROUND)
            return f

        def contrast_rounding(f):
            def g(r):
                for key, contrast in r["h1"]["contrasts"].items():
                    base = contrast["against"]
                    d = [a - b for a, b in zip(METHOD.block_means(rows[key]), METHOD.block_means(rows[base]))]
                    mean, se = METHOD.mean_and_se(d)
                    f(contrast, mean, METHOD.T_MULTIPLIER * se)
            return g

        def double_rounded(contrast, mean, half):
            mean, half = round(mean, METHOD.ROUND), round(half, METHOD.ROUND)
            contrast["interval"] = [round(mean - half, METHOD.ROUND), round(mean + half, METHOD.ROUND)]

        def one_field(group, field, source_of):
            def f(r):
                entries = r["cells"][group] if group in r["cells"] else r["h1"]["contrasts"]
                original = self.reported["cells"][group] if group in self.reported["cells"] else self.reported["h1"]["contrasts"]
                for key in entries:
                    source = source_of(key)
                    if source:
                        entries[key][field] = original[source][field]
            return f

        mirror = {"small-p03-01": "small-p01-03", "small-p01-03": "small-p03-01"}
        per_cell = ("bias", "coverage", "rmse_cohort", "rmse_respondents")
        output_mutations = {
            "large-skewed contrasts read from the first uneven cell": skewed_contrasts_from_first,
            "small cells read from their mirror": copied(per_cell, mirror.get),
            "every uneven cell read from its stratum's first uneven cell": copied(per_cell, first_uneven),
            "rmse_respondents as the root of the mean block MSE": respondents(lambda rs: math.sqrt(statistics.fmean(
                row["sum_respondent_sq"] / row["completed"] for row in rs))),
            "rmse_respondents as the mean of block RMSEs": respondents(lambda rs: statistics.fmean(
                math.sqrt(row["sum_respondent_sq"] / row["completed"]) for row in rs)),
            "difference rounded to 9 places": contrast_rounding(
                lambda c, mean, half: c.update(difference=round(mean, 9))),
            "interval from the rounded mean and half-width": contrast_rounding(double_rounded),
            "per-cell maps in reverse stratum order": lambda r: [
                r["cells"].update({field: dict(reversed(list(r["cells"][field].items())))})
                for field in r["cells"]],
            "rmse_respondents read from the uniform cell": respondents_from_uniform,
            "small standard_error from the mirror cell": one_field("bias", "standard_error", mirror.get),
            "large-skewed-p02-10 standard_error from large-even-p10-06": one_field(
                "bias", "standard_error", {"large-skewed-p02-10": "large-even-p10-06"}.get),
            "small coverage from the mirror cell": one_field("coverage", "rate", mirror.get),
            "censored from the next cell": one_field("censored", "censored", {"small-p03-01": "small-p01-03"}.get),
            "completed from the stratum's complete cell": one_field(
                "coverage", "completed", lambda k: f"{stratum_of(k)}-p16-16"),
            "p11-07 half_width from p05-09": one_field(
                "contrasts", "half_width", {"large-skewed-p11-07": "large-skewed-p05-09"}.get),
            "large-skewed analytic_tail from the large-even cell at the same position": one_field(
                "bias", "analytic_tail", {"large-skewed-p14-06": "large-even-p10-06",
                                          "large-skewed-p02-10": "large-even-p12-04"}.get),
            "bias as the mean of block means": block_mean_bias,
            "rmse_cohort from block means": block_mean_rmse,
            "contrast base: the complete cell": rebased(lambda s: f"{s}-p16-16"),
            "contrast base: the aligned cell": rebased(lambda s: aligned[s]),
            "contrast base: the large-even uniform cell": rebased(lambda s: uniform["large-even"]),
        }
        for name, mutate in output_mutations.items():
            with self.subTest(name):
                self.assertNotEqual(mismatches(edited(mutate), self.counted), [])

        source_mutations = {
            "ROUND = 9": mock.patch.object(METHOD, "ROUND", 9),
            "no rounding": mock.patch.object(METHOD, "round", lambda value, places=None: value, create=True),
            "analytic_decimal at 19 places": mock.patch.object(
                METHOD, "_decimal_text", functools.partial(METHOD._decimal_text, places=19)),
            "analytic_decimal rounded down": mock.patch.object(METHOD, "ROUND_HALF_EVEN", ROUND_DOWN),
            "analytic_decimal rounded half up": mock.patch.object(METHOD, "ROUND_HALF_EVEN", ROUND_HALF_UP),
            "analytic_decimal divided at 28 digits": mock.patch.object(ANALYTIC, "DECIMAL_PRECISION", 28),
            "analytic_decimal divided at 40 digits": mock.patch.object(ANALYTIC, "DECIMAL_PRECISION", 40),
            "analytic_decimal from a 40-digit copy": mock.patch.object(
                METHOD, "_decimal_text", lambda value, places=20: text(
                    +value if not isinstance(value, Decimal) else Decimal(value).fma(1, 0, Context(prec=40)), places)),
            "analytic_decimal normalized": mock.patch.object(
                METHOD, "_decimal_text", lambda value, places=20: str(Decimal(text(value, places)).normalize())),
            "analytic_decimal zero unsigned": mock.patch.object(
                METHOD, "_decimal_text", lambda value, places=20: text(abs(value) if value == 0 else value, places)),
            "strata summarised in reverse order": mock.patch.object(METHOD, "STRATA", METHOD.STRATA[::-1]),
        }
        for name, patch in source_mutations.items():
            with self.subTest(name), patch:
                reported = METHOD.summarise(self.table, self.analytic, self.TRIALS, self.BLOCKS)
                self.assertNotEqual(mismatches(reported, self.counted), [])

    def test_no_two_cells_share_their_data(self):
        """The fixture property the cell mutations rely on: every cell's block means, sums of squares and
        analytic value differ from every other cell's."""
        views = {"block means": lambda rows, _: tuple(r["sum_error"] / r["completed"] for r in rows),
                 "cohort sums": lambda rows, _: tuple(r["sum_cohort_sq"] for r in rows),
                 "respondent sums": lambda rows, _: tuple(r["sum_respondent_sq"] for r in rows),
                 "analytic decimal": lambda _, key: self.reported["cells"]["bias"][key]["analytic_decimal"],
                 "analytic value": lambda _, key: F(self.analytic[key]["value"]) or str(self.analytic[key]["value"])}
        for name, view in views.items():
            with self.subTest(name):
                seen = [view(rows, key) for key, rows in self.table.items()]
                self.assertEqual(len(set(seen)), len(self.table))

    def test_every_derived_field_differs_between_cells(self):
        """Each field summarise() derives per cell takes 21 different values (10 per contrast and H2 field; the
        tail 16, since every small-stratum tail is exactly 0), so a value read from any other cell changes it."""
        def per_field(entries, skip=()):
            fields = {}
            for key, entry in entries.items():
                for field, value in (entry.items() if isinstance(entry, dict) else [("value", entry)]):
                    if field not in skip and not (field == "analytic_tail" and key.startswith("small-")):
                        fields.setdefault(field, []).append(json.dumps(value))
            return fields
        r, cells = self.reported, self.reported["cells"]
        groups = {"bias": per_field(cells["bias"], skip={"analytic_exact", "response_sixteenths", "positives", "role"}),
                  "coverage": per_field(cells["coverage"]), "censored": per_field(cells["censored"], skip={"trials"}),
                  "rmse_cohort": per_field(cells["rmse_cohort"]), "rmse_respondents": per_field(cells["rmse_respondents"]),
                  "contrasts": per_field(r["h1"]["contrasts"], skip={"against", "verdict", "precision_miss"}),
                  "h2": per_field(r["h2"]["cells"], skip={"verdict"})}
        for group, fields in groups.items():
            for field, values in fields.items():
                with self.subTest(f"{group}.{field}"):
                    self.assertEqual(len(set(values)), len(values))

    def test_a_value_read_from_any_other_cell_is_caught(self):
        """Every per-cell field, read by every cell from the next cell in the map: each is a separate mutation."""
        maps = {"cells.bias": lambda r: r["cells"]["bias"], "cells.coverage": lambda r: r["cells"]["coverage"],
                "cells.censored": lambda r: r["cells"]["censored"], "h1.contrasts": lambda r: r["h1"]["contrasts"],
                "h2.cells": lambda r: r["h2"]["cells"]}
        fixed = {"response_sixteenths", "positives", "role", "against", "verdict", "precision_miss", "trials",
                 "analytic_exact"}
        for name, get in maps.items():
            keys = list(get(self.reported))
            for field in get(self.reported)[keys[0]]:
                if field in fixed:
                    continue
                with self.subTest(f"{name}.{field}"):
                    reported = json.loads(json.dumps(self.reported))
                    entries = get(reported)
                    for key, source in zip(keys, keys[1:] + keys[:1]):
                        entries[key][field] = get(self.reported)[source][field]
                    self.assertNotEqual(mismatches(reported, self.counted), [])
        for name in ("rmse_cohort", "rmse_respondents"):
            with self.subTest(name):
                reported = json.loads(json.dumps(self.reported))
                keys = list(reported["cells"][name])
                reported["cells"][name] = {k: self.reported["cells"][name][s] for k, s in zip(keys, keys[1:] + keys[:1])}
                self.assertNotEqual(mismatches(reported, self.counted), [])

    def test_each_verdict_follows_its_own_cell(self):
        """Verdicts and precision misses take two or three values, so they cannot differ in every cell, and the two
        tests above skip them. Instead, each one's own inputs are moved until the recount's value changes, and no
        other cell's: an H1 contrast's block means are shifted (its spread is kept) or its block differences are
        flattened or spread, and an H2 cell's coverage goes to all or none. summarise() must then agree with the
        recount everywhere, so a verdict or precision miss computed from any other cell's inputs is caught,
        whichever cell it reads."""
        def verdicts(reported):
            return ({k: (c["verdict"], c["precision_miss"]) for k, c in reported["h1"]["contrasts"].items()},
                    {k: c["verdict"] for k, c in reported["h2"]["cells"].items()})

        def moved(key, change):
            table = json.loads(json.dumps(self.table))
            for row in table[key]:
                change(row)
            return table

        def shift_by(amount):
            def change(row):
                row["sum_error"] += amount * row["completed"]
            return change

        before = verdicts(self.counted)
        cases = []
        for key, contrast in self.counted["h1"]["contrasts"].items():
            d = contrast["difference"]
            # Supported becomes inconclusive (the interval then straddles +0.5 points); anything else becomes
            # supported (5 points away from the uniform cell).
            target = 0.005 if contrast["verdict"] == "supported" else math.copysign(0.05, d)
            cases.append((f"h1 verdict {key}", 0, key, moved(key, shift_by(target - d))))
            if contrast["precision_miss"]:
                # Every block difference set to d: no spread, a zero half-width.
                base = {row["block"]: row["sum_error"] / row["completed"] for row in self.table[contrast["against"]]}
                flat = lambda row, base=base, d=d: row.update(sum_error=(base[row["block"]] + d) * row["completed"])
                cases.append((f"h1 precision {key}", 0, key, moved(key, flat)))
            else:
                # +-1 point on alternate blocks: the mean is kept and the half-width is near 0.8 points.
                spread = lambda row: row.update(sum_error=row["sum_error"]
                                                + (0.01 if row["block"] % 2 else -0.01) * row["completed"])
                cases.append((f"h1 precision {key}", 0, key, moved(key, spread)))
        for key, cell in self.counted["h2"]["cells"].items():
            cover = (lambda row: row.update(covered=row["completed"])) if cell["verdict"] == "supported" \
                else (lambda row: row.update(covered=0))
            cases.append((f"h2 {key}", 1, key, moved(key, cover)))
        self.assertEqual(len(cases), 30)
        for name, hypothesis, key, table in cases:
            with self.subTest(name):
                counted = recount(table, self.analytic, self.TRIALS, self.BLOCKS)
                after = verdicts(counted)
                changed = after[hypothesis][key] != before[hypothesis][key]
                if name.startswith("h1 precision"):
                    changed = after[0][key][1] != before[0][key][1]
                self.assertTrue(changed)
                self.assertEqual({k: v for k, v in after[hypothesis].items() if k != key},
                                 {k: v for k, v in before[hypothesis].items() if k != key})
                self.assertEqual(after[1 - hypothesis], before[1 - hypothesis])
                reported = METHOD.summarise(table, self.analytic, self.TRIALS, self.BLOCKS)
                self.assertEqual(mismatches(reported, counted), [])

    def test_the_decimal_text_covers_its_edges(self):
        bias = self.reported["cells"]["bias"]
        expected = {"large-skewed-p08-08": "-0E-20", "small-p02-02": "0E-20",
                    "large-even-p08-08": "3.3333333333E-10",
                    "small-p16-16": "0.02234567890123456786", "large-even-p16-16": "0.01234567890123456789",
                    "small-aligned-p03-01": "-0.04742551366548127109"}
        self.assertEqual({key: bias[key]["analytic_decimal"] for key in expected}, expected)

    def test_the_comparator_flags_each_kind_of_difference(self):
        """mismatches() itself: each change is reported at its own path and nowhere else."""
        contrast = ".h1.contrasts.large-even-p10-06"
        changes = {
            ".cells.bias.large-even-p10-06.standard_error": lambda v: v + 1e-8,
            ".cells.bias.large-even-p10-06.simulated": lambda v: v - 1e-8,
            contrast + ".difference": lambda v: v + 1e-8,
            contrast + ".half_width": lambda v: v + 1e-8,
            contrast + ".interval[1]": lambda v: v + 1e-8,
            ".cells.rmse_cohort.small-p03-01": lambda v: v + 1e-8,
            ".design.cells": lambda v: v + 1,
            ".design.blocks": lambda v: float(v),
            ".cells.censored.small-p03-01.censored": lambda v: v + 1,
            ".cells.coverage.small-p03-01.covered": lambda v: float(v),
            ".h1.supported": lambda v: True if v == 1 else float(v),
            ".cells.bias.small-p02-02.analytic": lambda v: int(v),
            ".cells.bias.large-even-p14-02.analytic": lambda v: v * (1 + 1e-9),
            contrast + ".analytic_difference": lambda v: v * (1 - 1e-9),
            ".cells.bias.large-even-p14-02.analytic_tail": lambda v: v * (1 + 1e-9),
            ".cells.bias.small-p02-02.analytic_decimal": lambda v: "0",
            ".cells.bias.small-p03-01.analytic_exact": lambda v: v + " ",
            contrast + ".precision_miss": lambda v: int(v),
            contrast + ".verdict": lambda v: v.upper(),
            ".cells.coverage.small-p16-16.rate": lambda v: int(v),          # 0.0 -> 0: same value, wrong type
            ".cells.bias.small-p03-01.response_sixteenths": lambda v: v[:1],  # a shorter list
        }

        def edit(tree, path, f):
            parts = path.strip(".").replace("[", ".[").split(".")
            for part in parts[:-1]:
                tree = tree[int(part[1:-1])] if part.startswith("[") else tree[part]
            last = parts[-1]
            if last.startswith("["):
                tree[int(last[1:-1])] = f(tree[int(last[1:-1])])
            else:
                tree[last] = f(tree[last])

        for path, f in changes.items():
            with self.subTest(path):
                reported = json.loads(json.dumps(self.reported))
                edit(reported, path, f)
                self.assertEqual(mismatches(reported, self.counted), [path])
        reported = json.loads(json.dumps(self.reported))
        reported["cells"]["bias"] = dict(reversed(list(reported["cells"]["bias"].items())))
        self.assertEqual([m.split(":")[0] for m in mismatches(reported, self.counted)], [".cells.bias"])

    def test_the_analytic_fields_take_both_shapes(self):
        bias = self.reported["cells"]["bias"]
        self.assertIsNone(bias["large-even-p14-02"]["analytic_exact"])
        self.assertGreater(bias["large-even-p14-02"]["analytic_tail"], 0)
        self.assertIsNotNone(bias["small-p03-01"]["analytic_exact"])
        self.assertEqual(bias["small-p03-01"]["analytic_tail"], 0)

    def test_control_tolerances_are_caught_by_a_table_near_the_limits(self):
        """One cell 5.5 standard errors from its analytic value; complete cells' MSE 8.5% above 3/(4N)."""
        table = hand_built_table(self.BLOCKS, self.TRIALS)
        for stratum in METHOD.STRATA:
            for row in table[f"{stratum.name}-p16-16"]:
                # Centre the complete cells on zero bias, so only their MSE is near its limit.
                row["sum_error"] = 0.001 * (row["block"] % 4 - 1.5) * row["completed"]
        analytic = {}
        for key, rows in table.items():
            completed = sum(r["completed"] for r in rows)
            bias = float(sum(F(r["sum_error"]) for r in rows)) / completed
            se = statistics.stdev([r["sum_error"] / r["completed"] for r in rows]) / math.sqrt(self.BLOCKS)
            target = bias - (5.5 * se if key == "large-even-p10-06" else 0.0)
            analytic[key] = {"exact": F(target), "value": F(target), "tail": F(0)}
        for stratum in METHOD.STRATA:
            expected = F(3, 4 * sum(stratum.sizes))
            for row in table[f"{stratum.name}-p16-16"]:
                row["sum_cohort_sq"] = float(expected * F(1085, 1000)) * row["completed"]
        reported = METHOD.summarise(table, analytic, self.TRIALS, self.BLOCKS)
        settings = METHOD.Settings(seed_commit=DEV, blocks=self.BLOCKS, trials=self.TRIALS, replication=True)
        checks = lambda: METHOD.controls(table, analytic, reported, True, settings)
        self.assertFalse(checks()["simulation_matches_analytic"])
        self.assertFalse(checks()["complete_participation"])
        with mock.patch.object(METHOD, "TOLERANCE_SE", 6):
            self.assertTrue(checks()["simulation_matches_analytic"])
        with mock.patch.object(METHOD, "MSE_TOLERANCE", F(9, 100)):
            self.assertTrue(checks()["complete_participation"])

    def test_changed_decision_constants_are_caught_by_the_recount(self):
        for name, value in (("T_MULTIPLIER", 2.131450), ("MINIMUM_DIFFERENCE", 0.004),
                            ("MINIMUM_DIFFERENCE", 0.006), ("MINIMUM_DIFFERENCE", 0.008),
                            ("TARGET_HALF_WIDTH", 0.003), ("COVERAGE_THRESHOLD", F(19, 20))):
            with self.subTest(name), mock.patch.object(METHOD, name, value):
                reported = METHOD.summarise(self.table, self.analytic, self.TRIALS, self.BLOCKS)
                self.assertNotEqual(mismatches(reported, self.counted), [])

    def test_the_in_run_recount_control_guards_determinism_only(self):
        # reported_recomputed reruns summarise() itself, so a wrong summarise() still passes it.
        reparsed = json.loads(json.dumps(self.table))
        with mock.patch.object(METHOD, "T_MULTIPLIER", 2.131450):
            wrong = METHOD.summarise(self.table, self.analytic, self.TRIALS, self.BLOCKS)
            self.assertEqual(METHOD.summarise(reparsed, self.analytic, self.TRIALS, self.BLOCKS), wrong)
        self.assertNotEqual(mismatches(wrong, self.counted), [])

    def test_registered_constants_match_the_protocol_text(self):
        pins = (("1.959964", METHOD.Z95, 1.959964), ("3.286039", METHOD.T_MULTIPLIER, 3.286039),
                ("at least 0.5 percentage points", METHOD.MINIMUM_DIFFERENCE, 0.005),
                ("a half-width above 0.1 is reported as a precision miss", METHOD.TARGET_HALF_WIDTH, 0.001),
                ("coverage is 90% or more", METHOD.COVERAGE_THRESHOLD, F(9, 10)),
                ("within 5 standard errors", METHOD.TOLERANCE_SE, 5),
                ("within 8% of 3/(4N)", METHOD.MSE_TOLERANCE, F(8, 100)),
                ("below 1e-12", METHOD.TAIL_LIMIT, F(1, 10 ** 12)),
                ("+/-12 standard deviations", ANALYTIC.WINDOW_SDS, 12),
                ("16 blocks x 2,048", METHOD.BLOCKS * METHOD.TRIALS, 16 * 2048),
                ("flip probability 1/4", F(1, 2 ** METHOD.FLIP_MASKS), F(1, 4)))
        for text, constant, value in pins:
            with self.subTest(text):
                self.assertIn(text, PROTOCOL_TEXT)
                self.assertEqual(constant, value)
        self.assertEqual(METHOD.DRAW_MASKS, 4)


# ---- Simulator formulas, seeds and controls 6 to 8 (review items 4, 6 and 7) ----

def reference_simulation(stratum, seed_commit, blocks, trials):
    """Member-by-member simulation from the protocol's text, sharing no code with simulate()."""
    n1, n2 = stratum.sizes
    size = n1 + n2
    out = {cell.name: [] for cell in stratum.cells}
    for block in range(blocks):
        seed = int.from_bytes(hashlib.sha256(f"{seed_commit}/{stratum.name}/{block}".encode()).digest()[:8], "big")
        rng = random.Random(seed)
        acc = {cell.name: {"completed": 0, "censored": 0, "covered": 0, "e": [], "c": [], "r": []}
               for cell in stratum.cells}
        for _ in range(trials):
            masks = [rng.getrandbits(size) for _ in range(4)]
            flips = rng.getrandbits(size) & rng.getrandbits(size)
            draws = [sum(((masks[k] >> i) & 1) << k for k in range(4)) for i in range(size)]
            for cell in stratum.cells:
                m = yes = held = 0
                for i in range(size):
                    group = 0 if i < n1 else 1
                    if draws[i] >= cell.response[group]:
                        continue
                    true = (i < cell.positives[0]) if group == 0 else (i - n1 < cell.positives[1])
                    m += 1
                    held += true
                    yes += true ^ ((flips >> i) & 1)
                a = acc[cell.name]
                if m == 0:
                    a["censored"] += 1
                    continue
                estimate = (F(yes, m) - F(1, 4)) / F(1, 2)
                error = float(estimate - F(sum(cell.positives), size))
                p = yes / m
                a["completed"] += 1
                a["covered"] += abs(error) <= 1.959964 * math.sqrt(p * (1 - p) / m) / 0.5
                a["e"].append(error)
                a["c"].append(error * error)
                respondent = float(estimate - F(held, m))
                a["r"].append(respondent * respondent)
        for cell in stratum.cells:
            a = acc[cell.name]
            exact_sum = lambda values: float(sum(map(F, values), F(0)))
            out[cell.name].append({"block": block, "completed": a["completed"], "censored": a["censored"],
                                   "covered": a["covered"], "sum_error": exact_sum(a["e"]),
                                   "sum_cohort_sq": exact_sum(a["c"]), "sum_respondent_sq": exact_sum(a["r"])})
    return out


TINY = METHOD.Stratum("tiny", (5, 3), 4, True, (
    METHOD.Cell("p08-08", (8, 8), (2, 1), "uniform"),
    METHOD.Cell("p12-04", (12, 4), (2, 1), "uneven"),
    METHOD.Cell("p03-01", (3, 1), (4, 0), "uneven"),
    METHOD.Cell("p16-16", (16, 16), (2, 1), "complete")))


class SimulatorAndControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.run16 = dev_run(trials=16)

    def test_simulate_matches_a_member_by_member_reference(self):
        settings = METHOD.Settings(seed_commit=DEV, blocks=2, trials=300, replication=True)
        table, nested = METHOD.simulate(TINY, settings)
        self.assertTrue(nested)
        self.assertEqual(table, reference_simulation(TINY, DEV, 2, 300))
        self.assertGreater(sum(r["censored"] for r in table["p03-01"]), 0)

    def test_block_seed_follows_the_protocol_text(self):
        for stratum, block in (("small", 0), ("large-even", 15)):
            text = f"{DEV}/{stratum}/{block}".encode("utf-8")
            self.assertEqual(METHOD.block_seed(DEV, stratum, block),
                             int.from_bytes(hashlib.sha256(text).digest()[:8], "big"))
        self.assertIn("int.from_bytes(SHA-256(UTF-8 of '<registering commit>/<stratum>/<block>')[:8], 'big')",
                      PROTOCOL_TEXT)

    def _controls_with(self, strata=None, analytic=None):
        r = self.run16
        values = dict(analytic or {})
        base = {}
        for stratum in METHOD.STRATA:
            for name, value in METHOD.analytic_values(stratum).items():
                base[f"{stratum.name}-{name}"] = value
        base.update(values)
        settings = METHOD.Settings(seed_commit=DEV, trials=16, replication=True)
        with mock.patch.object(METHOD, "STRATA", strata or METHOD.STRATA):
            return METHOD.controls(r["blocks"], base, r["reported"], True, settings)

    def test_a_changed_cell_or_aligned_cohort_fails_equal_expected_count(self):
        self.assertTrue(self._controls_with()["equal_expected_count"])
        large_even = METHOD.STRATA[0]

        def changed(name, **fields):
            cells = tuple(dataclasses.replace(c, **fields) if c.name == name else c for c in large_even.cells)
            return (dataclasses.replace(large_even, cells=cells),) + METHOD.STRATA[1:]

        self.assertFalse(self._controls_with(changed("p10-06", response=(10, 7)))["equal_expected_count"])
        self.assertFalse(self._controls_with(changed("aligned-p14-02", positives=(320, 321)))["equal_expected_count"])

    def test_a_reversed_comparator_fails_nested_respondents(self):
        original = METHOD.below
        reversed_ = lambda masks, threshold, everyone: everyone & ~original(masks, threshold, everyone)
        settings = METHOD.Settings(seed_commit=DEV, blocks=1, trials=8, replication=True)
        self.assertTrue(METHOD.simulate(METHOD.STRATA[2], settings)[1])
        with mock.patch.object(METHOD, "below", reversed_):
            self.assertFalse(METHOD.simulate(METHOD.STRATA[2], settings)[1])

    def test_a_narrow_window_fails_the_tail_bound(self):
        with mock.patch.object(ANALYTIC, "WINDOW_SDS", 6):
            narrow = _analytic_values(METHOD.STRATA[0])
        self.assertTrue(any(v["tail"] >= METHOD.TAIL_LIMIT for v in narrow.values()))
        analytic = {f"large-even-{name}": value for name, value in narrow.items()}
        self.assertTrue(self._controls_with()["analytic_tail_bound"])
        self.assertFalse(self._controls_with(analytic=analytic)["analytic_tail_bound"])


# ---- The sizing tool against the study (review items 5 and 8) ----

class SizingToolAgainstStudyTests(unittest.TestCase):
    def test_the_tool_reproduces_every_registered_cell(self):
        for stratum in METHOD.STRATA:
            values = METHOD.analytic_values(stratum)
            (n1, n2) = stratum.sizes
            for cell in stratum.cells:
                with self.subTest(f"{stratum.name}-{cell.name}"):
                    t1, t2 = cell.positives
                    result = participation.plan(F(1, 4), [(n1, F(t1, n1)), (n2, F(t2, n2))],
                                                [F(cell.response[0], 16), F(cell.response[1], 16)], F(2))
                    study = F(values[cell.name]["value"])
                    self.assertLess(abs(F(result["analytic_bias"]) - study), F(1, 10 ** 26))
                    self.assertAlmostEqual(result["analytic_bias_pp"], float(study) * 100, places=12)
                    self.assertEqual(result["analytic_method"] == "exact", stratum.exact)

    def test_the_tool_checks_response_probabilities_itself(self):
        lenient = lambda response: tuple(F(value) for value in response)
        with mock.patch.object(participation.ANALYTIC, "_check", lenient):
            for bad in (F(0), F(17, 16)):
                with self.assertRaisesRegex(ValueError, r"\(0, 1\]"):
                    participation.plan(F(1, 4), [(4, F(1, 4)), (4, F(1, 4))], [bad, F(1, 2)], F(2))

    def test_responses_needed_rounds_up(self):
        groups = [(2048, F(1, 4)), (2048, F(1, 16))]
        variance = F(3, 16) / F(1, 2) ** 2                    # f(1 - f)/(1 - 2f)^2 = 3/4 at f = 1/4
        self.assertEqual(participation.plan(F(1, 4), groups, [F(1), F(1)], F(2))["responses_needed"], 1875)
        self.assertEqual(variance / F(2, 100) ** 2, 1875)    # whole: ceil and floor agree here
        needed = participation.plan(F(1, 4), groups, [F(1), F(1)], F(3))["responses_needed"]
        self.assertEqual(needed, 834)                         # 3/4 / (3/100)^2 = 833.3..., rounded up
        self.assertLessEqual(variance / needed, F(3, 100) ** 2)
        self.assertGreater(variance / (needed - 1), F(3, 100) ** 2)

if __name__ == "__main__":
    unittest.main()
