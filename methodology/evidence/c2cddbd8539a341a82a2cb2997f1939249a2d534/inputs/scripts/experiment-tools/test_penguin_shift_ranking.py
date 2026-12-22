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
    def faulted(self, name, replacement, only=ONLY):
        with unittest.mock.patch.object(experiment, name, replacement):
            return experiment.run(only=only)[1]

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

    # Controls with no fault test before #270. Each fault leaves the run complete and trips the named control;
    # where a control has several conjuncts, each conjunct has its own fault, and each test was checked by removing
    # its conjunct or turning its equality into >= or <= (the test then fails). Each of these tests also asserts that
    # only its named control fails. Two tests are not faults: a clean run of an interior split beside another majority
    # and a band at the parent's exact margin, where every control must pass. Not caught: a conjunct narrowed to a
    # subset that still holds the faulted item (one split, the first fold, one species); all() turned into any() where
    # every fault breaks every item at once; data_pin's comparison of the fold matrices and of the correct counts with
    # the parent's, each dropped on its own; and reported_recomputed's scored, absent, beaten and h2_total counts and
    # the full-run enumerations, which have no fault of their own here.

    def assertOnlyFails(self, checks, *names):
        """The witness: exactly the named controls fail, and every other control still passes."""
        self.assertEqual(sorted(name for name, ok in checks.items() if not ok), sorted(names))

    @staticmethod
    def fold_sizes():
        rows, _ = experiment.load_rows()
        return {sum(r["year"] < year for r in rows) for year in (2008, 2009)}

    def test_a_complete_row_count_off_the_registered_one_trips_the_data_pin(self):
        # The registered count (342) read as 343 and as 341: the data are unchanged, so the parent regression still
        # holds. Both directions, so neither >= nor <= in place of == survives.
        original = experiment.load_protocol
        for offset in (1, -1):
            def protocol():
                spec = original()
                for item in spec["inclusion"]["supporting_enumerations"]:
                    if item["result_field"] == "reported.data.complete_rows":
                        item["count"] += offset
                return spec
            with self.subTest(offset=offset):
                self.assertOnlyFails(self.faulted("load_protocol", protocol), "data_pin_and_parent_regression")

    def test_fold_moments_off_the_parent_trip_the_parent_regression(self):
        # Means of zero in the parent folds only: the fold models leave the parent's tables, while the splits'
        # moments, and so federated_moments, are untouched.
        original, sizes = experiment.two_pass_moments, self.fold_sizes()

        def moments(rows):
            means, scales = original(rows)
            return ([0.0] * len(means) if len(rows) in sizes else means), scales
        self.assertOnlyFails(self.faulted("two_pass_moments", moments), "data_pin_and_parent_regression")

    def nudged_one_step(self, folds):
        """FedAvg-1 weights moved by 1e-9 in one coordinate, in the folds only or in the splits only."""
        original, sizes = experiment.train, self.fold_sizes()

        def nudged(records, name):
            weights, budget = original(records, name)
            if name == "fedavg-1" and (len(records) in sizes) == folds:
                weights = [weights[0] + 1e-9] + weights[1:]
            return weights, budget
        return self.faulted("train", nudged)

    def test_a_1e_9_gap_in_the_splits_only_trips_one_step_fedavg_equals_pooled(self):
        self.assertOnlyFails(self.nudged_one_step(folds=False), "one_step_fedavg_equals_pooled")

    def test_a_1e_9_gap_in_the_folds_only_trips_one_step_fedavg_equals_pooled(self):
        self.assertOnlyFails(self.nudged_one_step(folds=True), "one_step_fedavg_equals_pooled")

    def test_one_coordinate_of_the_first_step_off_trips_exact_first_step(self):
        original = experiment.parent.step

        def step(weights, records):
            out = original(weights, records)
            return out[:7] + [out[7] + 1e-9] + out[8:] if not any(weights) else out
        self.assertOnlyFails(self.faulted_parent("step", step), "exact_first_step")

    def test_one_gradient_coordinate_off_by_1e_5_trips_finite_difference_gradient(self):
        # Only away from zero weights, so the exact first step still passes.
        original = experiment.parent.step

        def step(weights, records):
            out = original(weights, records)
            return out[:11] + [out[11] - experiment.RATE * 1e-5] + out[12:] if any(weights) else out
        self.assertOnlyFails(self.faulted_parent("step", step), "finite_difference_gradient")

    def test_a_wrong_separate_majority_trips_majority_baseline(self):
        def minority(fit_rows):
            counts = {}
            for row in fit_rows:
                counts[row["label"]] = counts.get(row["label"], 0) + 1
            return min(counts, key=lambda k: (counts[k], k))
        self.assertOnlyFails(self.faulted("separate_majority", minority), "majority_baseline")

    @staticmethod
    def counted_as(species):
        """A separate majority that names the right species (so `predicts` holds) but whose comparison with a
        scored row's label matches only `species`: it changes correct_on_scored alone. Sound because the control
        only indexes SPECIES with it and compares labels to it with ==; != would bypass Label.__eq__."""
        original = experiment.separate_majority

        class Label(int):
            def __eq__(self, other):
                return other == species

            __hash__ = int.__hash__

        return lambda fit_rows: Label(original(fit_rows))

    def test_a_baseline_count_above_the_registered_one_trips_majority_baseline(self):
        # S8 and S11 score Adelie rows only and register 0 correct for the Gentoo baseline; counting Adelie raises
        # the count to every scored row. The wrong-species test above trips `predicts` instead: its minority pick,
        # Chinstrap, also scores 0 there, so it leaves the count unchanged.
        adelie = experiment.SPECIES.index("Adelie")
        self.assertOnlyFails(self.faulted("separate_majority", self.counted_as(adelie)), "majority_baseline")

    def test_a_baseline_count_below_the_registered_one_trips_majority_baseline(self):
        # S9's Adelie baseline registers 16 of 16 correct; counting a species never scored there gives 0.
        gentoo = experiment.SPECIES.index("Gentoo")
        self.assertOnlyFails(self.faulted("separate_majority", self.counted_as(gentoo), only=("S9",)),
                             "majority_baseline")

    def test_the_baseline_count_holds_on_an_interior_split_beside_another_majority(self):
        # S3 registers 52 of 119 for Adelie, neither none nor all, so a count of all-or-nothing (len * all, len * any)
        # fails it; S8's majority is Gentoo, so one separate majority reused for every split fails too.
        checks = experiment.run(only=("S3", "S8"))[1]
        self.assertEqual([name for name, ok in checks.items() if not ok], [])

    def test_a_band_at_the_parent_margin_still_passes(self):
        # The parent beats its baseline by exactly 61 records on the 2008 fold (its smallest margin; 2009's is 62):
        # "ahead by BAND or more" holds at 61.
        self.assertEqual([name for name, ok in self.faulted("BAND", 61).items() if not ok], [])

    def test_a_fold_model_not_ahead_of_the_baseline_trips_majority_baseline(self):
        # A band wider than every parent margin over the baseline (61 on the 2008 fold, at least 62 on 2009).
        self.assertOnlyFails(self.faulted("BAND", 70), "majority_baseline")

    def test_non_finite_weights_trip_majority_baseline(self):
        original = experiment.train

        def broken(records, name):
            weights, budget = original(records, name)
            return ([float("nan")] + weights[1:] if name == "fedavg-32" else weights), budget
        self.assertOnlyFails(self.faulted("train", broken), "majority_baseline")

    def test_a_miscounted_report_trips_reported_recomputed(self):
        # The existing recount test calls recompute_reported() directly; this one goes through the control.
        original = experiment.report

        def report(*args):
            reported = original(*args)
            reported["h2"]["tied_comparisons"] -= 1
            return reported
        self.assertOnlyFails(self.faulted("report", report), "reported_recomputed")

    def relabelled(self, split, from_year, to_year):
        """One held-out row of one split moved to another season: counts by species are kept."""
        original = experiment.build_split

        def build(rows, definition):
            result = original(rows, definition)
            if definition["split"] != split:
                return result
            held = list(result["held"])
            i = next(i for i, row in enumerate(held) if row["year"] == from_year)
            held[i] = {**held[i], "year": to_year}
            return {**result, "held": held}
        return self.faulted("build_split", build)

    def test_one_exposed_row_relabelled_unexposed_trips_exposure_labels(self):
        self.assertOnlyFails(self.relabelled("S11", 2009, 2007), "exposure_labels")

    def test_one_unexposed_row_relabelled_exposed_trips_exposure_labels(self):
        self.assertOnlyFails(self.relabelled("S8", 2007, 2008), "exposure_labels")

    def test_a_changed_parent_result_is_refused(self):
        with unittest.mock.patch.object(experiment, "PARENT_RESULT_SHA", "0" * 64):
            with self.assertRaisesRegex(ValueError, "parent's result.json"):
                experiment.run(only=ONLY)


if __name__ == "__main__":
    unittest.main()
