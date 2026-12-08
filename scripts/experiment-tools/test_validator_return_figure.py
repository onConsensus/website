"""validator_return_figure.py: the committed SVG matches result.json, and disagreeing voters are refused."""
import copy
import json
import unittest

import validator_return_figure as figure


class ValidatorReturnFigureTests(unittest.TestCase):
    result = json.loads(figure.RESULT.read_text(encoding="utf-8"))

    def test_the_committed_svg_is_up_to_date(self):
        self.assertEqual(figure.OUTPUT.read_text(encoding="utf-8"), figure.svg(figure.thresholds(self.result)))

    def test_it_plots_one_point_per_delay_at_the_bound_threshold(self):
        points = figure.thresholds(self.result)
        by_delay = self.result["reported"]["hypotheses"]["H2_shared_member_threshold_per_delay"]["thresholds_by_delay"]
        self.assertEqual(points, {int(d): members["A"] for d, members in by_delay.items()})
        self.assertEqual(figure.svg(points).count("<circle "), len(points))

    def test_shared_voters_that_disagree_are_refused(self):
        changed = copy.deepcopy(self.result)
        changed["reported"]["hypotheses"]["H2_shared_member_threshold_per_delay"]["thresholds_by_delay"]["1"]["B"] = 17
        with self.assertRaisesRegex(ValueError, "shared voters disagree"):
            figure.thresholds(changed)


if __name__ == "__main__":
    unittest.main()
