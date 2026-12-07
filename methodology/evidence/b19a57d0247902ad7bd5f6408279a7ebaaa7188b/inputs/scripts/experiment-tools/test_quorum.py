import itertools
import json
from fractions import Fraction as F
from pathlib import Path
import subprocess
import sys
import unittest

import quorum


class QuorumTests(unittest.TestCase):
    def test_published_flexible_quorum_and_outage(self):
        result = quorum.evaluate([2, 2, 1], [F(9, 10)], 4, 2)
        self.assertEqual(result["minimum_cross_phase_intersection"], 1)
        self.assertEqual(result["shared_domains"], {
            "phase1_reachable": "81/100", "phase2_reachable": "99/100",
            "both_reachable": "81/100", "phase1_only": "0", "phase2_only": "9/50"})
        self.assertEqual(result["independent_acceptors"]["phase2_only"], "81/1000")
        self.assertEqual([outage["phase1_reachable"] for outage in result["one_domain_down_all_others_up"]],
                         [False, False, True])
        self.assertTrue(all(outage["phase2_reachable"] for outage in result["one_domain_down_all_others_up"]))

    def test_nonuniform_model_matches_independent_state_enumeration(self):
        sizes, probs = [2, 1, 2], [F(4, 5), F(1, 2), F(2, 3)]
        result = quorum.evaluate(sizes, probs, 2, 4)
        for model, units, ups in [
            ("shared_domains", sizes, probs),
            ("independent_acceptors", [1] * 5, [p for size, p in zip(sizes, probs) for _ in range(size)]),
        ]:
            expected = F(0)
            for states in itertools.product([False, True], repeat=len(units)):
                live = sum(size for size, up in zip(units, states) if up)
                if 2 <= live < 4:
                    probability = F(1)
                    for up, p in zip(states, ups):
                        probability *= p if up else 1 - p
                    expected += probability
            self.assertEqual(F(result[model]["phase1_only"]), expected)
            self.assertEqual(F(result[model]["phase2_only"]), 0)

    def test_endpoint_probabilities_and_equal_thresholds(self):
        result = quorum.evaluate([1, 2], [F(0), F(1)], 2, 2)
        self.assertEqual(result["shared_domains"]["both_reachable"], "1")
        self.assertEqual(result["shared_domains"]["phase2_only"], "0")
        self.assertEqual(result["shared_domains"], result["independent_acceptors"])

    def test_invalid_layouts_and_thresholds(self):
        for sizes, probs, q1, q2 in [
            ([], [F(1)], 1, 1), ([0, 2], [F(1)], 2, 1),
            ([2, 1, 1], [F(1), F(0)], 3, 2), ([2, 1], [F(11, 10)], 2, 2),
            ([2, 1], [F(1)], 0, 2), ([2, 1], [F(1)], 4, 2),
            ([2, 2, 1], [F(1)], 3, 2),
        ]:
            with self.subTest(sizes=sizes, probs=probs, q1=q1, q2=q2):
                with self.assertRaises(ValueError):
                    quorum.evaluate(sizes, probs, q1, q2)

    def test_cli(self):
        cli = [sys.executable, str(Path(quorum.__file__)), "--domains", "2,2,1", "--phase1", "4", "--phase2", "2", "--domain-up"]
        valid = subprocess.run(cli + ["0.9,4/5,1"], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(valid.stdout)["shared_domains"]["phase1_reachable"], "18/25")
        invalid = subprocess.run(cli + ["1/0"], capture_output=True, text=True)
        self.assertNotEqual(invalid.returncode, 0)
        self.assertEqual(invalid.stdout, "")


if __name__ == "__main__":
    unittest.main()
