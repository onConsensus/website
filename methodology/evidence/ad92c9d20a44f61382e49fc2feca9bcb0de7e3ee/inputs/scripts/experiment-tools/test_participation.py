"""Tests for the participation study (#133) and its sizing tool.

Data exposure: every simulation here uses the development seed families below and
reduced trials. None runs under the registered seed commit, which the study's
experiment.py uses only when it writes result.json.
"""

from fractions import Fraction as F
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
