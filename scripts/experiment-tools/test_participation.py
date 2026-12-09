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

    No two cells are interchangeable, so a value read from the wrong cell or pooled the wrong way changes the
    output: each stratum has its own offset, and within a stratum the uniform, aligned and complete cells have
    distinct block means; every cell has its own respondent sum of squares; and completed trials vary by
    block (completed, completed - 10, completed - 20), so pooled means differ from means of block means.
    """
    shift = {"large-even-p10-06": (0.02, 0.0001), "large-even-p12-04": (0.0, 0.0001),
             "large-even-p14-02": (0.005, 0.002), "large-even-p06-10": (0.0045, 0.00001),
             "large-even-p04-12": (-0.0055, 0.00001)}
    covered = {"large-even-p10-06": 95, "large-even-p06-10": 90}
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
                done = completed - 10 * (b % 3) - (2 if stratum.name == "small" else 0)
                base = 0.001 * (b % 4 - 1.5) + stratum_offset[stratum.name]
                if cell.role == "uneven":
                    offset, scale = shift.get(key, (0.03, 0.0001))
                    mean = base + offset + _noise(b, scale)
                else:
                    mean = base + role_offset[cell.role]
                rows.append({"block": b, "completed": done, "censored": completed - done,
                             "covered": covered.get(key, 80) * done // 100,
                             "sum_error": mean * done, "sum_cohort_sq": (mean * mean + 0.0004 * (1 + b % 2)) * done,
                             "sum_respondent_sq": (0.0003 + 0.00001 * serial) * done})
            table[key] = rows
    return table


def hand_built_analytic():
    """Analytic values in the run's two shapes: exact Fractions (small stratum) and 50-digit Decimals with no
    exact form (large strata), every value and every large-stratum tail nonzero.

    The values do not terminate (sevenths and thirds), so their 20-place decimal depends on the rounding mode
    and on the number of places, and the 50-digit Decimals keep their 1e-45 term."""
    from decimal import Decimal, localcontext
    out = {}
    for stratum in METHOD.STRATA:
        for index, cell in enumerate(stratum.cells):
            key = f"{stratum.name}-{cell.name}"
            exact = F(cell.response[0] - cell.response[1], 448) + F(index + 1, 3 * 10 ** 9)
            if stratum.exact:
                out[key] = {"exact": exact, "value": exact, "tail": F(0)}
            else:
                with localcontext() as ctx:
                    ctx.prec = 50
                    digits = Decimal(exact.numerator) / Decimal(exact.denominator) + Decimal(index + 1).scaleb(-45)
                out[key] = {"exact": None, "value": digits, "tail": F(index + 1, 10 ** 16)}
    return out


def recount(table, analytic, trials, blocks):
    """The whole reported tree, from the protocol's definitions, without summarise() or its helpers.

    Floats are left unrounded; mismatches() rounds them to 8 places. Constants are the protocol's literals.
    """
    out = {"bias": {}, "coverage": {}, "rmse_cohort": {}, "rmse_respondents": {}, "censored": {}}
    means = {key: [r["sum_error"] / r["completed"] for r in rows] for key, rows in table.items()}
    exact = {key: F(value["value"]) for key, value in analytic.items()}      # Decimal and Fraction, exactly
    contrasts, h2 = {}, {}
    for stratum in METHOD.STRATA:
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
                "analytic_decimal": round(exact[key] * 10 ** 20),            # compared as a 20-place number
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
    cells = sum(len(stratum.cells) for stratum in METHOD.STRATA)
    count = lambda items, name: sum(item["verdict"] == name for item in items.values())
    return {"design": {"cells": cells, "trials_per_cell": trials * blocks, "blocks": blocks,
                       "trials_per_block": trials, "cohorts": len(METHOD.STRATA) * trials * blocks,
                       "contrasts": len(contrasts), "cell_trials": cells * trials * blocks},
            "h1": {"contrasts": contrasts, "supported": count(contrasts, "supported"),
                   "refuted": count(contrasts, "refuted"), "inconclusive": count(contrasts, "inconclusive"),
                   "precision_misses": sum(c["precision_miss"] for c in contrasts.values()),
                   "multiplier": 3.286039, "minimum_meaningful_difference": 0.005},
            "h2": {"cells": h2, "supported": count(h2, "supported"), "refuted": count(h2, "refuted"),
                   "threshold": "9/10"},
            "cells": out}


ANALYTIC_FIELDS = {"analytic", "analytic_tail", "analytic_difference"}


def mismatches(reported, counted, path=""):
    """Every difference between summarise() output and the recount, key by key; no field goes unchecked.

    Simulated floats must equal the recount rounded to 8 places (allowing the recount one unit in the last place
    of float arithmetic before rounding). Analytic floats must agree to 1e-12 relative. analytic_decimal must be
    the analytic value rounded half to even at 20 places.
    """
    if isinstance(counted, dict):
        if not isinstance(reported, dict) or set(reported) != set(counted):
            return [f"{path}: keys {sorted(set(reported) ^ set(counted)) if isinstance(reported, dict) else reported}"]
        return [m for key in counted for m in mismatches(reported[key], counted[key], f"{path}.{key}")]
    if isinstance(counted, list):
        if not isinstance(reported, list) or len(reported) != len(counted):
            return [path]
        return [m for i, (a, b) in enumerate(zip(reported, counted)) for m in mismatches(a, b, f"{path}[{i}]")]
    name = path.rsplit(".", 1)[-1]
    if name == "analytic_decimal":
        ok = isinstance(reported, str) and F(reported) * 10 ** 20 == counted
    elif isinstance(counted, bool) or counted is None or isinstance(counted, str):
        ok = type(reported) is type(counted) and reported == counted
    elif isinstance(counted, int):
        ok = type(reported) is int and reported == counted
    elif name in ANALYTIC_FIELDS:
        ok = isinstance(reported, float) and math.isclose(reported, counted, rel_tol=1e-12, abs_tol=0.0)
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
        """The #256 review's mutations, each of which passed the earlier, more symmetric fixture."""
        from decimal import ROUND_DOWN
        import functools
        rows = self.table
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

        output_mutations = {
            "rmse_respondents read from the uniform cell": respondents_from_uniform,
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
        }
        for name, patch in source_mutations.items():
            with self.subTest(name), patch:
                reported = METHOD.summarise(self.table, self.analytic, self.TRIALS, self.BLOCKS)
                self.assertNotEqual(mismatches(reported, self.counted), [])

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
