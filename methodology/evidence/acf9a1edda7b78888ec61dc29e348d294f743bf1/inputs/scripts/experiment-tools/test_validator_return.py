"""Oracle, plan, controls and confirmation path of methodology/experiment-validator-return (#130, C7).

The oracle and plan tests need only Python. The harness tests need Go and are
skipped without it; the developer_scenarios job has Go.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "methodology/experiment-validator-return"
CASE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")


def load(name):
    spec = importlib.util.spec_from_file_location(f"validator_return_{name}", STUDY / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


oracle, cases, experiment = load("oracle"), load("cases"), load("experiment")


def committed_rows():
    """Rows of the committed result.json, with the planned fields joined back from the plan."""
    result = json.loads((STUDY / "result.json").read_text())
    columns = result["grid"]["columns"]
    stored = {row[0]: dict(zip(columns, row)) for row in result["grid"]["runs"]}
    rows = []
    for run in cases.plan("g"):
        row = {**{k: run[k] for k in ("case_id", "pair_id", "kind", "maintenance", "arm", "return_tick", "delay")},
               **stored[run["case_id"]]}
        row["applied_by_limit"] = row["first_applied_tick"] is not None
        rows.append(row)
    return result, rows


class OracleTests(unittest.TestCase):
    def test_six_hand_worked_rows(self):
        self.assertEqual(oracle.hand_rows_hold(), {f"R{i}": True for i in range(1, 7)})

    def test_agrees_with_all_128_validator_snapshots(self):
        snapshots = json.loads((ROOT / "methodology/experiment-council-handover/result.json").read_text())["validator_snapshots"]
        self.assertEqual(len(snapshots), 128)
        self.assertTrue(all(oracle.o3(snapshots)))

    def test_safety_turns_red_on_an_impossible_application(self):
        # A in maintenance and E never back: the old roster keeps only B and C, so no application is possible.
        self.assertFalse(oracle.o1_o2("A", "ret", None, 10))
        self.assertTrue(oracle.o1_o2("A", "ret", None, None))
        # Applied before the first joint-majority tick (E back at 7).
        self.assertFalse(oracle.o1_o2("B", "ret", 7, 6))
        self.assertTrue(oracle.o1_o2("B", "ret", 7, 7))

    def test_first_jm_tick(self):
        self.assertEqual(oracle.first_jm_tick("C", "ret", 9), 9)
        self.assertEqual(oracle.first_jm_tick("F", "ret", None), 0)
        self.assertIsNone(oracle.first_jm_tick("A", "ret", None))


class PlanTests(unittest.TestCase):
    def test_block_counts_match_the_protocol(self):
        protocol = json.loads((STUDY / "protocol/v1.json").read_text())
        runs = cases.plan("g")
        kinds = {kind: sum(r["kind"] == kind for r in runs) for kind in ("pair", "keep", "placebo", "control")}
        self.assertEqual(kinds, {"pair": 500, "keep": 20, "placebo": 20, "control": 4})
        self.assertEqual(len(runs), protocol["inclusion"]["holdout"]["cases_per_block"])
        self.assertEqual(len(cases.pairs(runs)), protocol["primary_metric"]["planned_denominator"])
        ids = [r["case_id"] for r in runs]
        self.assertEqual(len(set(ids)), 544)
        self.assertTrue(all(CASE_ID.fullmatch(i) for i in ids))

    def test_held_out_plan_needs_digest_main_and_yields_1088(self):
        digest = hashlib.sha256((STUDY / "protocol/v1.json").read_bytes()).hexdigest()
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            cases.confirm_plan("0" * 64, "refs/heads/main", head)
        with self.assertRaisesRegex(ValueError, "refs/heads/main"):
            cases.confirm_plan(digest, "refs/heads/topic", head)
        with self.assertRaises(ValueError):
            cases.plan("h1")
        # A synthetic freeze commit: the registered held-out orders are derived only by the confirm dispatch.
        with unittest.mock.patch.object(cases, "freeze_commit", lambda source: "a" * 40):
            plan = cases.confirm_plan(digest, "refs/heads/main", head)
        self.assertEqual(plan["freeze_commit"], "a" * 40)
        self.assertEqual(len(plan["runs"]), 1088)
        self.assertEqual(plan["block_seeds"]["h1"], cases.block_seed(plan["freeze_commit"], 1))
        self.assertLess(plan["block_seeds"]["h2"], 2 ** 63)

    def test_seed_rule(self):
        expected = int.from_bytes(hashlib.sha256(b"abc:2").digest()[:8], "big") & (2 ** 63 - 1)
        self.assertEqual(cases.block_seed("abc", 2), expected)


class ControlAndHypothesisTests(unittest.TestCase):
    def test_hypotheses_and_recount_from_the_committed_result(self):
        result, rows = committed_rows()
        # H4 is tested against the committed confirmation folders (C9), none before the confirm run.
        confirmations = result["reported"]["confirmation"]["folders"]
        self.assertEqual(experiment.hypotheses(rows, confirmations), result["reported"]["hypotheses"])
        self.assertEqual(experiment.recount(rows)["ret_applied"], result["reported"]["grid"]["ret_applied"])

    def test_a_refuted_hypothesis_is_a_result_not_a_failed_check(self):
        result, rows = committed_rows()
        flipped = next(r for r in rows if r["case_id"] == "g-F-r03-d1-ret")
        flipped["applied_by_limit"] = False
        verdicts = experiment.hypotheses(rows)
        self.assertFalse(verdicts["H1_incoming_only_maintenance_never_differs"]["holds"])
        self.assertEqual(verdicts["H1_incoming_only_maintenance_never_differs"]["counter_examples"], ["g-F-r03-d1"])
        self.assertTrue(all(result["checks"].values()))
        self.assertNotIn("H1_incoming_only_maintenance_never_differs", result["checks"])

    def test_ledger_names_a_removed_case(self):
        runs = cases.plan("g")
        _, rows = committed_rows()
        self.assertEqual(experiment.ledger_problems(runs, rows), [])
        self.assertEqual(experiment.ledger_problems(runs, rows[1:]), [f"missing {runs[0]['case_id']}"])

    def test_invalid_authorization_that_reaches_a_proposal_fails(self):
        trace = {"exit_proposed": True, "authorization": {"accepted": False, "valid_signatures": 3, "distinct_institutions": 2},
                 "events": [{"kind": "propose_exit"}], "frames": []}
        self.assertFalse(experiment.control_ok(trace))
        self.assertTrue(experiment.control_ok({**trace, "exit_proposed": False, "events": []}))

    def test_held_out_agreement_counts_and_names_differences(self):
        _, rows = committed_rows()
        outcomes = {}
        for block in cases.HELD_OUT:
            for row in rows:
                if row["kind"] in ("pair", "keep"):
                    outcomes[block + row["case_id"][1:]] = {"applied_by_limit": row["applied_by_limit"]}
        self.assertEqual(experiment.heldout_agreement(rows, outcomes)["agreeing_pairs"], 1000)
        outcomes["h2-C-r07-d2-ret"]["applied_by_limit"] = not outcomes["h2-C-r07-d2-ret"]["applied_by_limit"]
        report = experiment.heldout_agreement(rows, outcomes)
        self.assertEqual((report["agreeing_pairs"], report["differing_pairs"]), (999, ["h2-C-r07-d2"]))


@unittest.skipUnless(shutil.which("go"), "Go is needed to build the harness")
class HarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.mkdtemp()
        cls.binary = experiment.build(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.folder)

    def run_case(self, *arguments):
        return subprocess.run([str(self.binary), "--fixture", str(ROOT / "methodology/experiment-raft-handover-trace/council.json"),
                               *arguments], capture_output=True, cwd=STUDY)

    def test_held_out_seed_is_refused_without_a_confirmation_folder(self):
        refused = self.run_case("--case", "C", "--policy", "keep", "--order", "12345")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn(b"held-out delivery order", refused.stderr)
        elsewhere = Path(self.folder) / "receipt-holder"
        elsewhere.mkdir()
        (elsewhere / "receipt.json").write_text(json.dumps({"block_seeds": {"h1": 12345}}))
        moved = self.run_case("--case", "C", "--policy", "keep", "--order", "12345", "--confirmation", str(elsewhere))
        self.assertNotEqual(moved.returncode, 0)

    def test_registered_bounds(self):
        for arguments in (("--delay", "4"), ("--ticks", "25"), ("--case", "D"), ("--policy", "keep", "--return-tick", "3")):
            with self.subTest(arguments):
                self.assertNotEqual(self.run_case(*arguments).returncode, 0)

    def test_synthetic_confirmation_folder_is_read_sampled_and_reported(self):
        _, rows = committed_rows()
        seeds = {"h1": 7, "h2": 11}
        root = Path(self.folder) / "experiment-validator-return/confirmation"
        folder = root / "424242"
        folder.mkdir(parents=True)
        (folder / "receipt.json").write_text(json.dumps({"block_seeds": seeds}))
        runs = [run for block in cases.HELD_OUT for run in cases.plan(block, seeds[block])]
        results = experiment.execute(self.binary, runs, confirmation=folder)
        lines = []
        for run, (raw, failure) in zip(runs, results):
            self.assertIsNone(failure, run["case_id"])
            trace = json.loads(raw)
            lines.append(json.dumps({"case_id": run["case_id"], "applied_by_limit": trace["applied_by_limit"],
                                     "trace_sha256": hashlib.sha256(raw).hexdigest()}))
        (folder / "outcomes.jsonl").write_text("\n".join(lines) + "\n")
        checks, reports = experiment.verify_confirmations(self.binary, rows, root=root)
        self.assertEqual(checks, [True])
        self.assertEqual(reports[0]["sampled"], 136)
        self.assertEqual(reports[0]["planned_pairs"], 1000)
        verdict = experiment.hypotheses(rows, reports)["H4_held_out_orders_agree"]
        self.assertEqual(verdict["holds"], not reports[0]["differing_pairs"])
        # A tampered digest turns the sample check red.
        tampered = [json.loads(line) for line in lines]
        tampered[0]["trace_sha256"] = "0" * 64
        (folder / "outcomes.jsonl").write_text("".join(json.dumps(row) + "\n" for row in tampered))
        self.assertEqual(experiment.verify_confirmations(self.binary, rows, root=root)[0], [False])

    def test_placebo_equals_its_keep_twin_and_a_real_absence_does_not(self):
        keep = json.loads(self.run_case("--case", "B", "--policy", "keep", "--delay", "2").stdout)
        placebo = json.loads(self.run_case("--case", "B", "--policy", "ret", "--return-tick", "0", "--delay", "2").stdout)
        absent = json.loads(self.run_case("--case", "B", "--policy", "ret", "--return-tick", "3", "--delay", "2").stdout)
        self.assertEqual(experiment.without_params(placebo), experiment.without_params(keep))
        self.assertNotEqual(experiment.without_params(absent), experiment.without_params(keep))


if __name__ == "__main__":
    unittest.main()
