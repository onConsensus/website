import json
from pathlib import Path
import subprocess
import sys
import unittest

import apportionment


class ApportionmentTests(unittest.TestCase):
    def test_archived_house_monotonicity_witness(self):
        report = apportionment.compare([2, 6, 22], 7)
        self.assertEqual(report["before"]["hamilton"]["allocation"], [1, 1, 5])
        self.assertEqual(report["after"]["hamilton"]["allocation"], [0, 2, 6])
        self.assertFalse(report["before"]["hamilton"]["cutoff_tie"])
        self.assertFalse(report["after"]["hamilton"]["cutoff_tie"])
        self.assertEqual(report["seat_losses"]["hamilton"], [{"group_index": 0, "before": 1, "after": 0}])
        self.assertEqual(report["seat_losses"]["jefferson"], [])

    def test_archived_jefferson_quota_witness(self):
        after = apportionment.compare([1, 1, 28], 14)["after"]
        self.assertEqual(after["jefferson"]["allocation"], [0, 0, 15])
        self.assertEqual(after["jefferson"]["quota_violations"],
                         [{"group_index": 2, "seats": 15, "lower_quota": 14, "upper_quota": 14}])
        self.assertEqual(after["quota_bounds"], [{"lower": 0, "upper": 1}, {"lower": 0, "upper": 1},
                                                 {"lower": 14, "upper": 14}])
        self.assertEqual(after["hamilton"]["quota_violations"], [])

    def test_input_order_controls_ties(self):
        report = apportionment.compare([1, 1, 1], 1)
        for endpoint, expected in (("before", [1, 0, 0]), ("after", [1, 1, 0])):
            self.assertTrue(report[endpoint]["hamilton"]["cutoff_tie"])
            for rule in ("hamilton", "jefferson"):
                self.assertEqual(report[endpoint][rule]["allocation"], expected)

    def test_conservation_for_different_numbers_of_groups(self):
        for weights in ([1], [1, 3], [4, 1, 2, 7], [1, 1, 1, 1, 1]):
            for seats in range(8):
                report = apportionment.compare(weights, seats)
                for snapshot in (report["before"], report["after"]):
                    for rule in ("hamilton", "jefferson"):
                        self.assertEqual(sum(snapshot[rule]["allocation"]), snapshot["seats"])
                        self.assertEqual(len(snapshot[rule]["allocation"]), len(weights))

    def test_bad_input_and_cli(self):
        for weights, seats in (([], 2), ([1, 0], 2), ([-1], 2), ([1.5], 2), ([2], -1)):
            with self.subTest(weights=weights, seats=seats):
                with self.assertRaises(ValueError):
                    apportionment.compare(weights, seats)
        cli = [sys.executable, str(Path(apportionment.__file__)), "--seats", "7", "--weights"]
        bad = subprocess.run(cli + ["1,"], capture_output=True, text=True)
        self.assertNotEqual(bad.returncode, 0)
        self.assertEqual(bad.stdout, "")
        run = subprocess.run(cli + ["2,6,22"], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(run.stdout), apportionment.compare([2, 6, 22], 7))


if __name__ == "__main__":
    unittest.main()
