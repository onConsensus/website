"""Controls of methodology/experiment-penguin-shift-ranking fail on injected faults (#134, D11)."""
import importlib.util
import json
from pathlib import Path
import unittest
import unittest.mock

ROOT = Path(__file__).resolve().parents[2]
STUDY = ROOT / "methodology/experiment-penguin-shift-ranking"
spec = importlib.util.spec_from_file_location("penguin_shift_ranking", STUDY / "experiment.py")
experiment = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experiment)
ONLY = ("S8", "S11")  # small splits keep each faulted run short


class CommittedResultTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = json.loads((STUDY / "result.json").read_text(encoding="utf-8"))
        rows, _ = experiment.load_rows()
        cls.labels = {r["id"]: r["label"] for r in rows}

    def test_every_control_passed_and_counts_match_the_protocol(self):
        self.assertEqual(11, len(self.result["checks"]))
        self.assertTrue(all(self.result["checks"].values()))
        protocol = json.loads((STUDY / "protocol/v1.json").read_text(encoding="utf-8"))
        self.assertEqual(experiment.sha256(STUDY / "protocol/v1.json"), self.result["protocol"]["sha256"])
        cases = {c["case_id"] for c in protocol["inclusion"]["cases"]}
        self.assertEqual(cases, set(self.result["reported"]["evaluations"]))
        self.assertEqual((9, 27, 54), (self.result["reported"]["h1"]["splits"], self.result["reported"]["h2"]["comparisons"],
                                       self.result["reported"]["pairs"]["count"]))

    def test_reported_is_recomputed_from_the_prediction_table(self):
        self.assertTrue(experiment.recompute_reported(self.result, self.labels))

    def test_an_edited_prediction_breaks_the_recount(self):
        result = json.loads(json.dumps(self.result))
        split = next(s for s in result["splits"] if s["split"] == "S3")
        # Make pooled wrong on its first three right Adelie rows: H2 and the baseline margin both move.
        row = split["candidates"]["pooled"]
        letters = list(row["predicted"])
        changed = 0
        for i, rid in enumerate(split["held_out_rows"]):
            if changed < 3 and self.labels[rid] == 0 and letters[i] == "A":
                letters[i], changed = "G", changed + 1
        row["predicted"] = "".join(letters)
        self.assertFalse(experiment.recompute_reported(result, self.labels))


class SelectionTests(unittest.TestCase):
    @staticmethod
    def ev(recall, loss):
        from fractions import Fraction
        return {"validation_macro": Fraction(recall), "validation": {"mean_log_loss": loss}}

    def test_each_key_decides_and_reports_the_set_it_was_applied_to(self):
        select = experiment.select
        self.assertEqual(("fedavg-4", "validation_macro_recall", ["pooled", "fedavg-4"]),
                         select({"pooled": self.ev("9/10", 0.1), "fedavg-4": self.ev(1, 0.2)}))
        self.assertEqual(("fedavg-16", "validation_log_loss", ["pooled", "fedavg-16"]),
                         select({"pooled": self.ev(1, 0.2), "fedavg-16": self.ev(1, 0.1), "fedavg-4": self.ev("1/2", 0.0)}))
        self.assertEqual(("fedavg-32", "fixed_order", ["fedavg-4", "fedavg-32"]),
                         select({"fedavg-4": self.ev(1, 0.1), "fedavg-32": self.ev(1, 0.1), "pooled": self.ev(1, 0.3)}))


class FaultTests(unittest.TestCase):
    def faulted(self, name, replacement):
        with unittest.mock.patch.object(experiment, name, replacement):
            return experiment.run(only=ONLY)[1]

    def faulted_parent(self, name, replacement):
        with unittest.mock.patch.object(experiment.parent, name, replacement):
            return experiment.run(only=ONLY)[1]

    def test_clean_subset_passes(self):
        self.assertTrue(all(experiment.run(only=ONLY)[1].values()))

    def test_validation_row_in_fit_rows_trips_split_integrity(self):
        original = experiment.partition

        def leaky(training):
            fit, validation = original(training)
            return fit + validation[:1], validation
        self.assertFalse(self.faulted("partition", leaky)["split_integrity"])

    def test_scales_from_all_training_rows_trip_federated_moments(self):
        original = experiment.standardizer
        checks = self.faulted("standardizer", lambda split: original({**split, "fit": split["training"]}))
        self.assertFalse(checks["federated_moments"])

    def test_a_33_step_candidate_trips_equal_budget(self):
        original = experiment.schedule
        checks = self.faulted("schedule", lambda name: (33, 1) if name == "pooled" else original(name))
        self.assertFalse(checks["equal_budget"])

    def test_a_flipped_prediction_trips_confusion_recount(self):
        original = experiment.encode

        def flipped(predictions):
            text = original(predictions)
            return ("C" if text[0] != "C" else "A") + text[1:]
        self.assertFalse(self.faulted("encode", flipped)["confusion_recount"])

    # The five controls below had no fault test. Each fault leaves the run complete and trips the named control.

    def test_two_local_steps_in_the_one_step_control_trip_one_step_fedavg_equals_pooled(self):
        original = experiment.schedule
        checks = self.faulted("schedule", lambda name: (2, experiment.STEPS // 2) if name == "fedavg-1" else original(name))
        self.assertFalse(checks["one_step_fedavg_equals_pooled"])

    def test_a_float_step_off_the_registered_rate_trips_exact_first_step(self):
        with unittest.mock.patch.object(experiment.parent, "RATE", experiment.RATE * (1 + 1e-9)):
            checks = experiment.run(only=ONLY)[1]
        self.assertFalse(checks["exact_first_step"])

    def test_a_gradient_wrong_only_away_from_zero_trips_finite_difference_gradient(self):
        # Scaled scores give the same probabilities (1/3 each) at zero weights, so the exact first step still
        # passes; after four steps the parent's gradient no longer matches the separate loss.
        original = experiment.parent.probabilities
        checks = self.faulted_parent("probabilities", lambda weights, x: original([1.05 * w for w in weights], x))
        self.assertTrue(checks["exact_first_step"])
        self.assertFalse(checks["finite_difference_gradient"])

    def test_non_finite_weights_trip_majority_baseline(self):
        original = experiment.train

        def broken(records, name):
            weights, budget = original(records, name)
            return ([float("nan")] + weights[1:] if name == "fedavg-32" else weights), budget
        self.assertFalse(self.faulted("train", broken)["majority_baseline"])

    def test_a_dropped_held_out_row_trips_exposure_labels(self):
        original = experiment.build_split

        def short(rows, definition):
            split = original(rows, definition)
            return {**split, "held": split["held"][:-1]}
        self.assertFalse(self.faulted("build_split", short)["exposure_labels"])

    def test_a_changed_parent_result_is_refused(self):
        with unittest.mock.patch.object(experiment, "PARENT_RESULT_SHA", "0" * 64):
            with self.assertRaisesRegex(ValueError, "parent's result.json"):
                experiment.run(only=ONLY)


if __name__ == "__main__":
    unittest.main()
