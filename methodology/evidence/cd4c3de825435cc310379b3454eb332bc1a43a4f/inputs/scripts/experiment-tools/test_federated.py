from decimal import Decimal
from fractions import Fraction
import json
import unittest

from federated import STUDY, STUDY_PATH, compare


class TrainingBudgetTests(unittest.TestCase):
    def test_archived_endpoints(self):
        archive = json.loads(STUDY_PATH.with_name("result.json").read_text())
        for profile in STUDY["CURVATURES"]:
            report = compare(profile, Fraction(0), 40, 1920)
            published = {(r["local_steps"], r["mu"]): r for r in archive["rows"]
                         if r["curvature_profile"] == profile}
            for row in report["schedules"]:
                with self.subTest(profile=profile, row=row):
                    reference = published[row["local_steps"], row["mu"]]
                    self.assertEqual(row["rounds"], 40)
                    self.assertEqual(float(row["excess_pooled_loss"]), reference["excess_pooled_loss"])
                    self.assertEqual(row["client_gradient_evaluations"], 40 * 3 * row["local_steps"])

    def test_first_crossing_and_budget_against_direct_local_updates(self):
        target = Fraction(1, 20)
        report = compare("unequal", target, 40, 120)
        for row in report["schedules"]:
            x = STUDY["START"]
            steps = row["local_steps"]
            count = 0
            while x * x > target and count < min(40, 120 // (3 * steps)):
                x = STUDY["communication_round"](x, STUDY["CURVATURES"]["unequal"], steps, row["mu"])
                count += 1
            self.assertEqual(row["rounds"], count)
            self.assertEqual(row["client_gradient_evaluations"], 3 * steps * count)
            self.assertEqual(row["met_target"], x * x <= target)

    def test_zero_rounds_and_zero_budget(self):
        rows = compare("shared", Fraction(4), 0, 0)["schedules"]
        self.assertTrue(all(r["met_target"] and r["rounds"] == 0 for r in rows))
        self.assertFalse(any(r["met_target"] for r in compare("unequal", Fraction(0), 10, 2)["schedules"]))

    def test_small_positive_loss_survives_json_encoding(self):
        rows = compare("shared", Fraction(0), 120, 5760)["schedules"]
        row = next(r for r in rows if r["local_steps"] == 16 and r["mu"] == 0)
        self.assertFalse(row["met_target"])
        self.assertGreater(Decimal(row["excess_pooled_loss"]), 0)

    def test_negative_budget(self):
        with self.assertRaises(ValueError):
            compare("unequal", Fraction(1), 10, -1)
