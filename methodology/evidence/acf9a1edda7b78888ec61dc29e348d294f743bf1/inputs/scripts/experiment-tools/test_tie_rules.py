import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import unittest

import tie_rules

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("tie_rules_oracle_under_test",
                                               HERE.parents[1] / "methodology/experiment-apportionment-ties/oracle.py")
oracle = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(oracle)
RULE = {"index": "index", "larger-weight": "larger_weight", "smaller-weight": "smaller_weight"}


class TieRulesTests(unittest.TestCase):
    def test_three_way_tie_and_the_rule_that_breaks_it(self):
        report = tie_rules.report((1, 4, 25), 10, "smaller-weight")
        hamilton = report["methods"]["hamilton"]
        self.assertEqual(hamilton["before"]["tie_set"], [[0, 1, 9], [0, 2, 8], [1, 1, 8]])
        self.assertEqual(hamilton["before"]["tied_groups"], [0, 1, 2])
        self.assertEqual(hamilton["before"]["allocation"], [1, 1, 8])
        self.assertEqual(tie_rules.report((1, 4, 25), 10, "larger-weight")["methods"]["hamilton"]["before"]["allocation"],
                         [0, 1, 9])
        self.assertEqual(hamilton["stratum"], "S2")

    def test_fixtures_of_the_protocol(self):
        paradox = tie_rules.report((6, 6, 2), 10)["methods"]["hamilton"]
        self.assertEqual((paradox["before"]["allocation"], paradox["after"]["allocation"]), ([4, 4, 2], [5, 5, 1]))
        self.assertTrue(paradox["loses_a_seat"])
        strict = tie_rules.report((2, 6, 22), 7)["methods"]["hamilton"]
        self.assertEqual((strict["before"]["allocation"], strict["after"]["allocation"]), ([1, 1, 5], [0, 2, 6]))
        self.assertEqual(strict["stratum"], "S0")
        self.assertEqual(strict["priority_orders_losing"], {"count": 6, "of": 6})
        jefferson = tie_rules.report((1, 1, 28), 14)["methods"]["jefferson"]
        self.assertEqual(jefferson["after"]["allocation"], [0, 0, 15])
        self.assertFalse(jefferson["loses_a_seat"])

    def test_jefferson_never_loses_under_any_order_on_these_cases(self):
        for weights, seats in tie_rules.VECTOR_CASES:
            with self.subTest(weights=weights, seats=seats):
                self.assertEqual(tie_rules.report(weights, seats)["methods"]["jefferson"]["priority_orders_losing"]["count"], 0)

    def test_aliases_name_the_same_rule(self):
        self.assertEqual(tie_rules.report((1, 1, 1), 1, "index")["methods"], tie_rules.report((1, 1, 1), 1, "low-index")["methods"])

    def test_vectors_file_equals_the_library(self):
        self.assertEqual((HERE / "tie-vectors.json").read_text(encoding="utf-8"), tie_rules.vectors_text())
        self.assertEqual(json.loads(tie_rules.vectors_text()), tie_rules.vectors())

    def test_every_vector_against_the_oracle(self):
        """Not circular: the committed vectors against oracle.py, which shares no code with experiment.py."""
        cases = json.loads((HERE / "tie-vectors.json").read_text(encoding="utf-8"))["cases"]
        self.assertEqual(len(cases), 3 * len(tie_rules.VECTOR_CASES))
        for case in cases:
            weights, seats = tuple(case["weights"]), case["seats"]
            order = oracle.priority(RULE[case["rule"]], weights)
            self.assertEqual(case["priority_order"], list(order))
            for method, tie_set in oracle.TIE_SETS.items():
                for key, size in (("before", seats), ("after", seats + 1)):
                    with self.subTest(weights=weights, seats=size, rule=case["rule"], method=method):
                        expected = tie_set(weights, size)
                        side = case["methods"][method][key]
                        self.assertEqual(side["tie_set"], [list(m) for m in expected])
                        self.assertEqual(side["allocation"], list(oracle.select(expected, order)))
                        self.assertEqual(sum(side["allocation"]), size)

    def test_too_many_groups_is_refused_quickly(self):
        with self.assertRaisesRegex(ValueError, "at most 8 groups"):
            tie_rules.report((1,) * 12, 6)
        self.assertEqual(tie_rules.report((1,) * 8, 4)["methods"]["hamilton"]["priority_orders_losing"]["of"], 40320)

    def test_bad_input_and_cli(self):
        for weights, seats, rule in (((), 2, "index"), ((1, 0), 2, "index"), ((5,), 2, "index"), ((1.5, 2), 2, "index"),
                                     ((1, 2), -1, "index"), ((1, 2), 2, "nearest")):
            with self.subTest(weights=weights, seats=seats, rule=rule), self.assertRaises(ValueError):
                tie_rules.report(weights, seats, rule)
        cli = [sys.executable, "-I", str(HERE / "tie_rules.py"), "--seats", "10"]
        for bad in (["--weights", "1,"], ["--weights", "1,0,3"], ["--weights", "1,4,25", "--rule", "nearest"]):
            with self.subTest(bad=bad):
                run = subprocess.run(cli + bad, capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertEqual(run.stdout, "")
        run = subprocess.run(cli + ["--weights", "1,4,25", "--rule", "smaller-weight"], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(run.stdout), tie_rules.report((1, 4, 25), 10, "smaller-weight"))


if __name__ == "__main__":
    unittest.main()
