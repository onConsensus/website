import itertools
import json
import math
import subprocess
import sys
import unittest
from fractions import Fraction as F
from pathlib import Path

from privacy import plan


class PrivacyPlannerTests(unittest.TestCase):
    def test_two_distinct_design_targets(self):
        result = plan(F(1, 4), F(2), F(95, 100))
        n = result["hoeffding_sufficient_reports"]
        self.assertEqual(n, 18445)
        self.assertLessEqual(2 * math.exp(-2 * n * 0.01**2), 0.05)
        self.assertGreater(2 * math.exp(-2 * (n - 1) * 0.01**2), 0.05)
        self.assertEqual(result["rmse_target_reports"], 1875)
        self.assertAlmostEqual(result["epsilon_per_report"], math.log(3))
        # Exact MSE is 3/(4n). Target is (2/100)^2.
        self.assertEqual(F(3, 4 * 1875), F(1, 2500))
        self.assertGreater(F(3, 4 * 1874), F(1, 2500))

    def test_exhaustive_coverage_and_mse(self):
        # This small design can be checked directly, for every possible true count.
        p = F(1, 4)
        confidence = F(1, 2)
        margin = F(3, 5)
        n = plan(p, margin * 100, confidence)["hoeffding_sufficient_reports"]
        self.assertEqual(n, 8)
        for positives in range(n + 1):
            truth = [1] * positives + [0] * (n - positives)
            coverage = mse = F(0)
            for flips in itertools.product((0, 1), repeat=n):
                k = sum(flips)
                probability = p**k * (1 - p)**(n - k)
                yes = sum(a ^ b for a, b in zip(truth, flips))
                estimate = (F(yes, n) - p) / (1 - 2 * p)
                error = estimate - F(positives, n)
                if abs(error) <= margin:
                    coverage += probability
                mse += probability * error**2
            self.assertGreaterEqual(coverage, confidence)
            self.assertEqual(mse, p * (1 - p) / (n * (1 - 2 * p)**2))

    def test_cli_and_invalid_inputs(self):
        cmd = [sys.executable, str(Path(__file__).with_name("privacy.py"))]
        args = ["--flip", "0.25", "--margin-pp", "2", "--confidence", "0.95"]
        result = subprocess.run(cmd + args, check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout)["hoeffding_sufficient_reports"], 18445)
        for position, bad in [(1, "0"), (1, "1/2"), (1, "1/0"), (3, "0"), (5, "1"), (5, "nan")]:
            with self.subTest(input=bad, position=position):
                invalid = args.copy()
                invalid[position] = bad
                result = subprocess.run(cmd + invalid, capture_output=True, text=True)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
