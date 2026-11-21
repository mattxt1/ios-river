#!/usr/bin/env python3
"""Check conservative fit scanout matching with synthetic signatures."""

from copy import deepcopy
from pathlib import Path
import runpy
import unittest

MATCHER = runpy.run_path(str(Path(__file__).with_name("river-wallpaper-scanout-match.py")))
classify = MATCHER["classify"]
POINTS = MATCHER["POINTS"]
TARGET = [0x225, 0x754, 0x375, 0x915, 0x875, 0x245, 0xa85, 0x765,
          0x34b, 0xbc5, 0x462, 0xa13, 0x97b, 0xc74, 0xaa1, 0xdb3]
CONTROLS = {"placeholder": [[0] * 16], "lock": [[0x444] * 16], "other": [[0xfff] * 16]}


def make_trace(*samples):
    return {
        "kind": "fit_scanout_content_samples", "version": 1, "total": len(samples), "points": POINTS,
        "records": [{"submit_continuous_ns": ns * 10**9, "rgb444": rgb} for ns, rgb in samples],
    }


class MatchTests(unittest.TestCase):
    def setUp(self):
        self.refs = {
            "points": POINTS, "positive": [TARGET, TARGET[0:15] + [0]],
            "control": deepcopy(CONTROLS), "holdout_control": deepcopy(CONTROLS),
            "holdout_positive": [[0, 0, *TARGET[2:]]],
        }

    def test_three_stable_submissions_define_the_bracket(self):
        trace = make_trace((1, [0]*16), (2, TARGET), (3, TARGET), (4, TARGET))
        result = classify(trace, self.refs)
        self.assertEqual(result["last_nonmatching_submit_ns"], 10**9)
        self.assertEqual(result["first_matching_submit_ns"], 2 * 10**9)
        self.assertEqual(result["stable_match_confirmed_submit_ns"], 4 * 10**9)

    def test_transient_or_gap_does_not_establish_match(self):
        trace = make_trace((1, TARGET), (2, TARGET), (6, TARGET), (7, [0]*16), (8, TARGET))
        self.assertIsNone(classify(trace, self.refs)["first_matching_submit_ns"])

    def test_a_matching_lock_screen_blocks_home_classification(self):
        self.refs["holdout_control"]["lock"] = [TARGET]
        with self.assertRaisesRegex(ValueError, "separating holdout_control sample for lock"):
            classify(make_trace(), self.refs)

    def test_missing_positive_agreement_blocks_calibration(self):
        self.refs["holdout_positive"] = [[0]*16]
        with self.assertRaisesRegex(ValueError, "positive holdout"):
            classify(make_trace(), self.refs)

    def test_valid_match_after_a_gap_has_no_invented_lower_endpoint(self):
        trace = make_trace((1, TARGET), (5, TARGET), (6, TARGET), (7, TARGET))
        self.assertIsNone(classify(trace, self.refs)["last_nonmatching_submit_ns"])

    def test_unsupported_coordinates_and_out_of_order_records_fail(self):
        trace = make_trace((2, TARGET), (1, TARGET))
        with self.assertRaisesRegex(ValueError, "timestamps"):
            classify(trace, self.refs)
        trace["points"] = [[0, 0]] * 16
        with self.assertRaisesRegex(ValueError, "coordinates"):
            classify(trace, self.refs)


if __name__ == "__main__":
    unittest.main()
