import importlib.util
from itertools import permutations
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
        document = json.loads((HERE / "tie-vectors.json").read_text(encoding="utf-8"))
        self.assertEqual(set(document), {"schema_version", "source", "cases"})
        cases = document["cases"]
        self.assertEqual(len(cases), 3 * len(tie_rules.VECTOR_CASES))
        for case in cases:
            weights, seats = tuple(case["weights"]), case["seats"]
            with self.subTest(weights=weights, seats=seats, rule=case["rule"], fields="case"):
                self.assertEqual(set(case), {"schema_version", "weights", "seats", "rule", "priority_order",
                                             "group_indices", "methods"})
                self.assertEqual(set(case["methods"]), set(oracle.TIE_SETS))
                self.assertEqual(case["schema_version"], document["schema_version"])
                self.assertEqual(case["schema_version"], 1)
                # Indices in tie sets, tied groups and priority orders are positions in the weights as given.
                self.assertEqual(case["group_indices"], "zero-based, in the input order")
                self.assertIn(case["rule"], RULE)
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
                        self.assertEqual(side["tied_groups"], self.tied(expected))
                with self.subTest(weights=weights, seats=seats, rule=case["rule"], method=method, fields="transition"):
                    entry = case["methods"][method]
                    expected = self.transition(weights, tie_set(weights, seats), tie_set(weights, seats + 1), RULE[case["rule"]])
                    self.assertEqual(set(entry), {"before", "after", *expected})
                    for key in ("before", "after"):
                        self.assertEqual(set(entry[key]), {"allocation", "tie_set", "tied_groups"})
                    self.assertEqual({k: entry[k] for k in expected}, expected)

    @staticmethod
    def tied(members):
        """Groups whose seats differ between members of the tie set."""
        return [i for i in range(len(members[0])) if len({m[i] for m in members}) > 1]

    def transition(self, weights, before, after, chosen):
        """Every per-transition field of a vector, from oracle.py alone."""
        lost = lambda a, b: any(y < x for x, y in zip(a, b))
        by_rule = {}
        for rule in ("index", "high_index", "larger_weight", "smaller_weight"):
            order = oracle.priority(rule, weights)
            by_rule[rule] = lost(oracle.select(before, order), oracle.select(after, order))
        ties = [t for t in (self.tied(before), self.tied(after)) if t]
        stratum = "S0" if not ties else "S1" if all(len({weights[i] for i in t}) == 1 for t in ties) else "S2"
        orders = list(permutations(range(len(weights))))
        losing = sum(lost(oracle.select(before, o), oracle.select(after, o)) for o in orders)
        return {"stratum": stratum, "loses_a_seat": by_rule[chosen], "loses_a_seat_by_rule": by_rule,
                "priority_orders_losing": {"count": losing, "of": len(orders)},
                "some_tie_resolution_loses": any(lost(a, b) for a in before for b in after)}

    def test_too_many_groups_is_refused_quickly(self):
        for groups in (9, 12):
            with self.subTest(groups=groups), self.assertRaisesRegex(ValueError, "at most 8 groups"):
                tie_rules.report((1,) * groups, 6)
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
