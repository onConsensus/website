"""validator_return_figure.py: the committed SVGs match result.json, bad input is refused, --check exits right."""
import contextlib
import copy
import io
import json
from pathlib import Path
import re
import shutil
import tempfile
import unittest
from unittest import mock

import validator_return_figure as figure

DRAFT = figure.ROOT / "_drafts/experiment-validator-return.md"


class ValidatorReturnFigureTests(unittest.TestCase):
    result = json.loads(figure.RESULT.read_text(encoding="utf-8"))

    def h2(self, result):
        return result["reported"]["hypotheses"]["H2_shared_member_threshold_per_delay"]

    def changed(self, change):
        result = copy.deepcopy(self.result)
        change(self.h2(result))
        return result

    def test_the_committed_svgs_are_up_to_date_byte_for_byte(self):
        for path, data in figure.outputs(self.result).items():
            self.assertEqual(data, path.read_bytes(), path)
            self.assertNotIn(b"\r", data)

    def test_one_bar_and_one_value_label_per_delay_at_the_bound_threshold(self):
        points = figure.thresholds(self.result)
        self.assertEqual(points, {int(d): m["A"] for d, m in self.h2(self.result)["thresholds_by_delay"].items()})
        self.assertEqual(figure.HORIZON, 24)
        for variant in figure.VARIANTS:
            text = figure.svg(points, variant).decode()
            self.assertEqual(len(points), text.count("<path "), variant)
            for value in points.values():
                self.assertRegex(text, rf'fill="{figure.INK}">{value}</text>')

    def test_each_svg_has_an_accessible_name(self):
        for variant in figure.VARIANTS:
            text = figure.svg(figure.thresholds(self.result), variant).decode()
            self.assertIn('role="img" aria-labelledby="t"', text)
            self.assertIn(f'<title id="t">{figure.TITLE}</title>', text)

    def test_the_draft_names_both_files_at_their_drawn_sizes(self):
        draft = DRAFT.read_text(encoding="utf-8")
        for name, (file, width, height, *_rest) in figure.VARIANTS.items():
            tag = re.search(rf'<(?:img|source)\b[^>]*{re.escape(file)}[^>]*>', draft)
            self.assertIsNotNone(tag, name)
            self.assertIn(f'width="{width}" height="{height}"', tag.group(0), name)
        source = re.search(r'<source\b[^>]*>', draft).group(0)
        self.assertIn('media="(max-width: 599px)"', source)  # phones get the narrow file
        self.assertIn(figure.VARIANTS["narrow"][0], source)

    def test_refusals(self):
        cases = {
            "shared voters disagree": lambda h: h["thresholds_by_delay"]["1"].update(B=17),
            "H2 does not hold": lambda h: h.update(holds=False),
            "counter-examples": lambda h: h.update(counter_examples=[{"x": 1}]),
            "not an integer tick": lambda h: h["thresholds_by_delay"].update({"1": dict.fromkeys("ABC", True)}),
            "not an integer tick in": lambda h: h["thresholds_by_delay"].update({"1": dict.fromkeys("ABC", 25)}),
            "at least two delays": lambda h: h.update(thresholds_by_delay={"0": dict.fromkeys("ABC", 24)}),
        }
        for message, change in cases.items():
            with self.subTest(message), self.assertRaisesRegex(ValueError, message):
                figure.thresholds(self.changed(change))
        with self.assertRaisesRegex(ValueError, "not an integer tick"):
            figure.thresholds(self.changed(lambda h: h["thresholds_by_delay"].update({"2": dict.fromkeys("ABC", None)})))

    def run_main(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = figure.main(list(args))
        return code, out.getvalue() + err.getvalue()

    def test_check_exit_codes(self):
        with tempfile.TemporaryDirectory() as temp:
            temp = Path(temp).resolve()  # main() resolves its own path; a symlinked TMPDIR (macOS) must match
            images = Path(temp) / "images/experiments"
            with mock.patch.object(figure, "IMAGES", images), mock.patch.object(figure, "ROOT", Path(temp)), \
                    mock.patch.object(figure, "__file__", str(Path(temp) / "scripts/tool.py")):
                code, text = self.run_main("--check")
                self.assertEqual((1, True), (code, "stale or missing" in text), text)   # missing
                self.assertEqual(0, self.run_main()[0])                                   # write
                self.assertEqual(0, self.run_main("--check")[0], "up to date")
                wide = images / figure.VARIANTS["wide"][0]
                wide.write_bytes(wide.read_bytes().replace(b"\n", b"\r\n"))              # a CRLF copy is stale
                self.assertEqual(1, self.run_main("--check")[0])
                self.run_main()
                (images / figure.VARIANTS["narrow"][0]).write_bytes(b"<svg/>\n")          # stale
                self.assertEqual(1, self.run_main("--check")[0])

    def test_a_refused_result_exits_1_without_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            bad = Path(temp) / "result.json"
            bad.write_text(json.dumps(self.changed(lambda h: h.update(holds=False))))
            images = Path(temp) / "images"
            with mock.patch.object(figure, "RESULT", bad), mock.patch.object(figure, "IMAGES", images):
                code, text = self.run_main()
            self.assertEqual(1, code)
            self.assertIn("H2 does not hold", text)
            self.assertFalse(images.exists())


if __name__ == "__main__":
    unittest.main()
