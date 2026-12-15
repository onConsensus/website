"""Fault injection for experiment-apportionment-ties (#131): each registered control must catch its fault."""
import importlib.util
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
FOLDER = ROOT / "methodology/experiment-apportionment-ties"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


experiment = load("ties_experiment_under_test", FOLDER / "experiment.py")
oracle = load("ties_oracle_under_test", FOLDER / "oracle.py")


class OracleTests(unittest.TestCase):
    def test_a_tie_seat_outside_the_tie_set_is_rejected(self):
        # [2, 2, 26] at 8 seats: 26 x 8 / 30 rounds up first; groups 0 and 1 tie for the last seat.
        tied = oracle.hamilton_set((2, 2, 26), 8)
        self.assertEqual(tied, [(0, 1, 7), (1, 0, 7)])
        self.assertNotIn((0, 0, 8), tied)

    def test_a_member_that_is_not_the_rules_choice_is_rejected(self):
        tied = oracle.hamilton_set((2, 2, 26), 8)
        self.assertEqual(oracle.select(tied, (0, 1, 2)), (1, 0, 7))
        self.assertEqual(oracle.select(tied, (1, 0, 2)), (0, 1, 7))
        self.assertNotEqual(oracle.select(tied, (0, 1, 2)), (0, 1, 7))

    def test_a_quota_respecting_allocation_against_remainder_order_is_rejected(self):
        # [1, 4, 25] at 11: remainders 11/30 and 14/30; rounding up group 0 instead of group 1 keeps quota but breaks order.
        self.assertEqual(oracle.hamilton_set((1, 4, 25), 11), [(0, 2, 9)])
        self.assertTrue(experiment.within_quota((1, 4, 25), 11, (1, 1, 9)))

    def test_jefferson_divisor_condition(self):
        self.assertEqual(oracle.jefferson_set((1, 1, 28), 15), [(0, 0, 15)])
        self.assertEqual(oracle.jefferson_set((1, 1, 1), 2), [(0, 1, 1), (1, 0, 1), (1, 1, 0)])

    def test_the_oracle_builds_each_rule_order_itself(self):
        weights = (5, 2, 5, 9)
        self.assertEqual(oracle.priority("index", weights), (0, 1, 2, 3))
        self.assertEqual(oracle.priority("high_index", weights), (3, 2, 1, 0))
        self.assertEqual(oracle.priority("larger_weight", weights), (3, 0, 2, 1))
        self.assertEqual(oracle.priority("smaller_weight", weights), (1, 0, 2, 3))
        self.assertIsNot(oracle.priority, experiment.priority)

    def test_a_wrong_rule_order_in_the_method_fails_the_oracle_control(self):
        real = experiment.priority
        swapped = lambda rule, weights: real("smaller_weight" if rule == "larger_weight" else rule, weights)
        with mock.patch.object(experiment, "priority", swapped):
            self.assertFalse(experiment.compute_block(30, 3, 10, oracle)["checks"]["oracle_tie_sets_and_rule_choice"])

    def test_block_control_fails_when_the_method_picks_a_wrong_member(self):
        real = experiment.choose
        wrong = lambda structure, order: real(structure, tuple(reversed(order)))
        with mock.patch.object(experiment, "choose", wrong):
            self.assertFalse(experiment.compute_block(30, 3, 10, oracle)["checks"]["oracle_tie_sets_and_rule_choice"])


class ControlTests(unittest.TestCase):
    def test_parent_double_that_changes_one_allocation_fails_the_regression(self):
        module, published = experiment.pinned_parent()
        real = module.hamilton

        def changed(weights, house):
            allocation, tie = real(weights, house)
            if (weights, house) == ([1, 4, 25], 12):
                allocation = allocation[::-1]
            return allocation, tie

        tables = [experiment.compute_block(*block, oracle) for block in experiment.cases.subgrid()]
        self.assertTrue(experiment.parent_regression(tables)[0])
        with mock.patch.object(module, "hamilton", changed), \
                mock.patch.object(experiment, "pinned_parent", return_value=(module, published)):
            self.assertFalse(experiment.parent_regression(tables)[0])

    def test_a_changed_parent_input_is_refused(self):
        protocol = json.loads(experiment.PROTOCOL.read_text())
        protocol["inputs"][0]["sha256"] = "0" * 64
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "v1.json"
            path.write_text(json.dumps(protocol))
            with mock.patch.object(experiment, "PROTOCOL", path), self.assertRaisesRegex(ValueError, "not the registered"):
                experiment.pinned_parent()

    def test_broken_periodicity_fails_its_control(self):
        real = experiment.hamilton
        broken = lambda weights, house, order: real(weights, house, order if house < sum(weights) else tuple(reversed(order)))
        with mock.patch.object(experiment, "hamilton", broken):
            self.assertFalse(experiment.compute_block(30, 3, 10, oracle)["checks"]["hamilton_period"])

    def test_broken_house_monotonicity_fails_its_control(self):
        # Jefferson's tie structure replaced by Hamilton's: block w30-n3-h07 holds the [2, 6, 22] seat loss.
        with mock.patch.dict(experiment.TIES, {"jefferson": experiment.hamilton_ties}):
            checks = experiment.compute_block(30, 3, 7, oracle)["checks"]
        self.assertFalse(checks["jefferson_house_monotone"])
        self.assertFalse(checks["oracle_tie_sets_and_rule_choice"])

    def test_label_symmetry_catches_a_grid_missing_one_ordering(self):
        real = experiment.profiles
        missing = lambda total, groups: (p for p in real(total, groups) if p != (25, 4, 1))
        with mock.patch.object(experiment, "profiles", missing):
            self.assertFalse(experiment.compute_block(30, 3, 7, oracle)["checks"]["label_symmetry"])

    def test_misplaced_strata_fail_their_controls(self):
        # w31-n3-h02 is a suite sample block: tests compute no block outside the suite. Unpatched, it holds
        # transitions and passes the prime-total control; with every transition in S2 it fails.
        self.assertIn((31, 3, 2), experiment.cases.sample())
        clean = experiment.compute_block(31, 3, 2, oracle)
        self.assertTrue(clean["checks"]["prime_total_hamilton"])
        self.assertGreater(clean["hamilton"]["strata"]["S0"]["transitions"] + clean["hamilton"]["strata"]["S1"]["transitions"], 0)
        with mock.patch.object(experiment, "stratum", lambda weights, before, after: "S2"):
            self.assertFalse(experiment.compute_block(31, 3, 2, oracle)["checks"]["prime_total_hamilton"])
        with mock.patch.object(experiment, "stratum", lambda weights, before, after: "S0"):
            self.assertFalse(experiment.compute_block(30, 3, 9, oracle)["checks"]["order_sensitivity_needs_s2"])

    def test_a_loss_from_zero_seats_fails_its_control(self):
        real = experiment.loss
        with mock.patch.object(experiment, "loss", lambda before, after: True if sum(before) == 0 else real(before, after)):
            self.assertFalse(experiment.compute_block(30, 3, 0, oracle)["checks"]["from_zero_no_loss"])
        self.assertTrue(experiment.compute_block(30, 3, 0, oracle)["checks"]["from_zero_no_loss"])

    def test_the_zero_seat_line_is_reported_on_its_own(self):
        line = json.loads((FOLDER / "result.json").read_text())["reported"]["subgrid"]["from_zero"]
        self.assertEqual((line["blocks"], line["transitions"]), (1, 406))
        self.assertEqual(line["hamilton"]["losses"], {r: 0 for r in experiment.RULES})

    def test_grid_counts_match_the_protocol(self):
        grid = experiment.grid_report()
        self.assertEqual((grid["profiles"], grid["transitions"], grid["allocations"], grid["classes"], grid["class_transitions"]),
                         (8555, 261145, 269700, 586, 17885))
        self.assertEqual(len(experiment.cases.blocks()), 122)
        self.assertEqual([experiment.cases.case_id(*b) for b in experiment.cases.sample()],
                         ["w30-n4-h00", "w30-n4-h16", "w31-n3-h02", "w31-n3-h18", "w31-n4-h03", "w31-n4-h19"])


class SweepRecordTests(unittest.TestCase):
    blocks = [(30, 3, 0), (30, 3, 1), (30, 3, 2)]

    def record(self, folder, tamper=None, drop=None):
        rows, outcomes = [], []
        for block in self.blocks:
            table = experiment.compute_block(*block, oracle)
            case = table["case_id"]
            raw = experiment.canonical(table)
            if case == drop:
                continue
            rows.append({"case_id": case, "status": "completed", "run_id": "1", "attempt": 1,
                         "output_sha256": experiment.sha256(raw)})
            if case == tamper:
                table["hamilton"]["strata"]["S0"]["transitions"] += 1
            outcomes.append({"case_id": case, "status": "completed", "trace_sha256": experiment.sha256(raw), "table": table})
        folder.mkdir()
        (folder / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        (folder / "outcomes.jsonl").write_text("".join(json.dumps(o) + "\n" for o in outcomes))
        return folder

    def read(self, **faults):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(experiment.cases, "blocks", return_value=self.blocks):
            return experiment.read_sweep(self.record(Path(tmp) / "4242", **faults))

    def test_a_complete_bound_record(self):
        record = self.read()
        self.assertTrue(record["complete"] and record["bound"])
        self.assertEqual(record["run_id"], "4242")

    def test_a_changed_table_is_not_bound_to_its_digest(self):
        self.assertFalse(self.read(tamper="w30-n3-h01")["bound"])

    def test_a_missing_block_makes_the_ledger_incomplete(self):
        self.assertFalse(self.read(drop="w30-n3-h02")["complete"])

    def test_suite_blocks_that_differ_from_the_sweep_fail_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "4242"
            folder.mkdir()
            committed = json.loads((FOLDER / "result.json").read_text())["reported"]["suite_blocks"]
            rows, outcomes = [], []
            for case in committed:
                table = experiment.compute_block(*experiment.cases.parse(case), oracle)
                if case == "w30-n3-h09":
                    table["jefferson"]["quota_violations"]["index"] += 1
                digest = experiment.sha256(experiment.canonical(table))
                rows.append({"case_id": case, "status": "completed", "run_id": "4242", "attempt": 1, "output_sha256": digest})
                outcomes.append({"case_id": case, "status": "completed", "trace_sha256": digest, "table": table})
            (folder / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            (folder / "outcomes.jsonl").write_text("".join(json.dumps(o) + "\n" for o in outcomes))
            with mock.patch.object(experiment, "sweep_folders", return_value=[folder]), \
                    self.assertRaisesRegex(ValueError, "'subgrid_matches_sweep': False") as caught:
                experiment.observe()
            self.assertIn("'ledger_complete': False", str(caught.exception))


class ReportedRecomputedTests(unittest.TestCase):
    """A fault in any derived total must fail reported_recomputed, which recounts from the block tables with
    code it does not share with summarise. One end-to-end run, then the comparison itself on the suite's tables."""

    @classmethod
    def setUpClass(cls):
        cls.blocks = sorted(experiment.cases.subgrid() + experiment.cases.sample())
        cls.tables = [experiment.compute_block(*b, oracle) for b in cls.blocks]
        cls.sub = [t for t in cls.tables if (t["total"], t["groups"]) == (30, 3)]

    @staticmethod
    def bumped(field, rule=None):
        real = experiment.side_totals

        def changed(side):
            out = json.loads(json.dumps(real(side)))
            if rule:
                out[field][rule] += 1
            else:
                out[field] += 1
            return out
        return changed

    def test_the_run_fails_on_a_changed_primary_total(self):
        with mock.patch.object(experiment, "side_totals", self.bumped("losses", "index")), \
                self.assertRaisesRegex(ValueError, "'reported_recomputed': False"):
            experiment.observe()

    def test_derived_totals(self):
        self.assertEqual(experiment.recount(self.sub), experiment.summarise(self.sub))
        for field, rule in (("losses", "index"), ("losses", "larger_weight"), ("losses", "smaller_weight"),
                            ("loss_under_every_order", None), ("loss_under_some_order", None),
                            ("inconsistent_resolution", None)):
            with self.subTest(field=field, rule=rule), mock.patch.object(experiment, "side_totals", self.bumped(field, rule)):
                self.assertNotEqual(experiment.recount(self.sub), experiment.summarise(self.sub))

    def test_cell_rule_classes_equal_and_zero_line(self):
        out = experiment.summarise(self.tables)
        for cell in out["cells"].values():
            cell["rule_classes_equal"] = not cell["rule_classes_equal"]
        self.assertNotEqual(experiment.recount(self.tables), out)
        real_zero = experiment.from_zero
        with mock.patch.object(experiment, "from_zero", lambda tables: {**real_zero(tables), "transitions": 0}):
            self.assertNotEqual(experiment.recount(self.tables), experiment.summarise(self.tables))

    def reported_sweep(self, tables):
        summary = experiment.summarise(tables)
        rest = [t for t in tables if not (t["total"] == 30 and t["groups"] == 3 and 3 <= t["house_before"] < 15)]
        return {"status": "verified", "run_id": "4242", **summary, "without_parent_overlap": experiment.summarise(rest),
                "hypothesis": experiment.hypothesis(summary, tables),
                "smallest_loss_under_every_order": experiment.smallest_witness(tables, "hamilton_loss_under_every_order")}

    def test_sweep_totals_hypothesis_witnesses_and_overlap(self):
        # A stand-in sweep of the suite's own 36 blocks, never the full grid.
        good = self.reported_sweep(self.tables)
        self.assertTrue(experiment.sweep_recomputed(self.tables, good))
        faults = {
            "H1 verdict": lambda r: r["hypothesis"].update(holds=not r["hypothesis"]["holds"]),
            "cells differing": lambda r: r["hypothesis"].update(cells_differing=[]),
            "smallest witness": lambda r: r["hypothesis"].update(smallest_witness=None),
            "every-order witness": lambda r: r.update(smallest_loss_under_every_order=None),
            "without parent overlap": lambda r: r["without_parent_overlap"]["hamilton"]["losses"].update(index=0),
            "primary total": lambda r: r["hamilton"]["losses"].update(smaller_weight=0),
            "zero line": lambda r: r["from_zero"].update(blocks=0),
        }
        for name, fault in faults.items():
            with self.subTest(fault=name):
                changed = json.loads(json.dumps(good))
                fault(changed)
                self.assertFalse(experiment.sweep_recomputed(self.tables, changed))

    def test_a_loss_on_the_sweep_zero_line_fails_from_zero_no_loss(self):
        # Hand-made: the w30-n3-h00 table gets a loss while its own block flag stays true, and stands in for a
        # sweep record of the suite's blocks. Only the reported-line clause can catch it.
        tables = json.loads(json.dumps(self.tables))
        zero = next(t for t in tables if t["case_id"] == "w30-n3-h00")
        zero["hamilton"]["strata"]["S2"]["losses"]["index"] += 1
        self.assertTrue(zero["checks"]["from_zero_no_loss"])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "4242"
            folder.mkdir()
            rows, outcomes = [], []
            for table in tables:
                digest = experiment.sha256(experiment.canonical(table))
                rows.append({"case_id": table["case_id"], "status": "completed", "run_id": "4242", "attempt": 1,
                             "output_sha256": digest})
                outcomes.append({"case_id": table["case_id"], "status": "completed", "trace_sha256": digest, "table": table})
            (folder / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            (folder / "outcomes.jsonl").write_text("".join(json.dumps(o) + "\n" for o in outcomes))
            with mock.patch.object(experiment.cases, "blocks", return_value=self.blocks), \
                    mock.patch.object(experiment, "sweep_folders", return_value=[folder]), \
                    self.assertRaises(ValueError) as caught:
                experiment.observe()
        self.assertIn("'from_zero_no_loss': False", str(caught.exception))

    def test_grid_counts_reads_the_sweep_ledger(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "4242"
            folder.mkdir()
            rows, outcomes = [], []
            for table in self.tables[:2] + self.tables[:1]:   # a duplicated ledger row
                digest = experiment.sha256(experiment.canonical(table))
                rows.append({"case_id": table["case_id"], "status": "completed", "run_id": "4242", "attempt": 1,
                             "output_sha256": digest})
                outcomes.append({"case_id": table["case_id"], "status": "completed", "trace_sha256": digest, "table": table})
            (folder / "ledger.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            (folder / "outcomes.jsonl").write_text("".join(json.dumps(o) + "\n" for o in outcomes))
            record = experiment.read_sweep(folder)
            self.assertEqual((record["ledger_rows"], record["ledger_blocks"]), (3, 2))
            with mock.patch.object(experiment, "sweep_folders", return_value=[folder]), \
                    self.assertRaisesRegex(ValueError, "'grid_counts': False"):
                experiment.observe()


class ReproductionTests(unittest.TestCase):
    def test_a_changed_count_in_result_json_fails_the_runner(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import run_experiments
        with tempfile.TemporaryDirectory() as tmp:
            methods = Path(tmp) / "methodology"
            for name in ("experiment-apportionment-ties", "experiment-apportionment"):
                shutil.copytree(ROOT / "methodology" / name, methods / name, ignore=shutil.ignore_patterns("__pycache__"))
            result = methods / "experiment-apportionment-ties/result.json"
            data = json.loads(result.read_text())
            data["reported"]["subgrid"]["hamilton"]["losses"]["index"] += 1
            result.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
            out = Path(tmp) / "out"
            out.mkdir()
            with mock.patch.object(run_experiments, "METHODS", methods), \
                    self.assertRaisesRegex(ValueError, "recomputed SHA-256 .* differs"):
                run_experiments.reproduce("experiment-apportionment-ties", out)


if __name__ == "__main__":
    unittest.main()
