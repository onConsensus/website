"""split_audit.py reproduces the registered split table and refuses bad splits (#134, D11)."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "methodology/experiment-penguin-islands/penguins.csv"
PROTOCOL = ROOT / "methodology/experiment-penguin-shift-ranking/protocol/v1.json"
RESULT = ROOT / "methodology/experiment-penguin-shift-ranking/result.json"
spec = importlib.util.spec_from_file_location("split_audit", Path(__file__).with_name("split_audit.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
BASE = ["--data", str(DATA), "--label", "species", "--groups", "island,year"]


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = audit.main(list(argv))
    return code, out.getvalue(), err.getvalue()


class SplitAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def splits(self, splits):
        path = Path(self.tmp.name) / "splits.json"
        path.write_text(json.dumps({"splits": splits}), encoding="utf-8")
        return str(path)

    def test_protocol_example_passes_and_matches_the_study(self):
        code, out, _ = run(*BASE, "--splits", str(PROTOCOL), "--json")
        self.assertEqual(0, code)
        report = json.loads(out)
        self.assertEqual((344, 342), (report["rows_read"], report["rows_kept"]))
        result = json.loads(RESULT.read_text(encoding="utf-8"))
        study = {s["split"]: s for s in result["splits"]}
        for s in report["splits"]:
            mine = study[s["name"]]
            self.assertEqual((mine["training_rows"], mine["fit_rows"], len(mine["validation_row_ids"]),
                              len(mine["held_out_rows"]), mine["scored_rows"], mine["absent_class_rows"],
                              mine["fit_by_species"], mine["majority_baseline"]),
                             (s["training_rows"], s["fit_rows"], s["validation_rows"], s["held_out_rows"],
                              s["scored_rows"], s["absent_class_rows"], s["fit_by_species"], s["majority_baseline"]))
        self.assertEqual(9, len(report["splits"]))

    def test_overlapping_split_fails(self):
        code, out, _ = run(*BASE, "--splits", self.splits([{"name": "x", "train": {"years": [2007, 2008]},
                                                            "held_out": {"years": [2008]}}]))
        self.assertEqual(1, code)
        self.assertIn("overlap", out)

    def test_unknown_column_fails(self):
        code, _, err = run("--data", str(DATA), "--label", "species", "--groups", "colony",
                           "--splits", self.splits([{"name": "x", "train": {"years": [2007]}, "held_out": {"years": [2008]}}]))
        self.assertEqual(2, code)
        self.assertIn("unknown column", err)
        code, _, err = run(*BASE, "--splits", self.splits([{"name": "x", "train": {"colonies": ["a"]},
                                                            "held_out": {"years": [2008]}}]))
        self.assertEqual(2, code)

    def test_absent_class_needs_a_declaration_or_the_flag(self):
        split = {"name": "S6", "train": {"islands": ["Dream", "Torgersen"]}, "held_out": {"islands": ["Biscoe"]}}
        code, out, _ = run(*BASE, "--splits", self.splits([split]))
        self.assertEqual(1, code)
        self.assertIn("absent from training", out)
        self.assertEqual(0, run(*BASE, "--allow-absent", "--splits", self.splits([split]))[0])
        self.assertEqual(0, run(*BASE, "--splits", self.splits([{**split, "expected": {"absent_class_rows": 123}}]))[0])

    def test_unexpected_count_fails(self):
        spec = json.loads(PROTOCOL.read_text(encoding="utf-8"))
        for case in spec["inclusion"]["cases"]:
            if case["split"] == "S4":
                case["params"]["expected"]["held_out_rows"] = 110
        path = Path(self.tmp.name) / "v1.json"
        path.write_text(json.dumps(spec), encoding="utf-8")
        code, out, _ = run(*BASE, "--splits", str(path))
        self.assertEqual(1, code)
        self.assertIn("held_out_rows: expected 110, found 109", out)


if __name__ == "__main__":
    unittest.main()
