#!/usr/bin/env python3
"""Exercise the replay's bounded stall resample without a phone."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location(
    "river_replay", Path(__file__).with_name("river-ui-replay.py"))
replay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(replay)

STABLE = b" 169 1 501 4.2 SpringBoard\n 61 1 501 5.1 backboardd\n"
RESTARTED = b" 169 1 501 4.2 SpringBoard\n 62 1 501 0.1 backboardd\n"


class StallResample(unittest.TestCase):
    def river(self, latest=STABLE):
        river = object.__new__(replay.River)
        river.helper = "/verified/helper"
        river.trace = "/verified/trace"
        river.viewport = "fit"
        river.mark = Mock()

        def read(name, argv, timeout):
            if name == "failure-processes.txt":
                return STABLE
            if name == "resample-processes.txt":
                return latest
            if name.endswith("-trace.json"):
                return b'{"total":0,"records":[]}'
            return b"evidence"

        river.read = Mock(side_effect=read)
        return river

    def test_idle_is_distinct_from_gesture_that_produced_no_attempt(self):
        river = self.river()
        with patch.object(replay.time, "sleep"):
            with self.assertRaises(replay.NoPresentation) as idle:
                river.snapshot("idle")
            with self.assertRaises(replay.GestureNoPresentation):
                river.snapshot("opening", ["gesture"])
        self.assertNotIsInstance(idle.exception, replay.GestureNoPresentation)

    def test_default_diagnosis_does_not_resample(self):
        river = self.river()
        self.assertTrue(river.diagnose())
        self.assertFalse(any(call.args[0].startswith("resample-")
                             for call in river.read.call_args_list))
        self.assertFalse(any("vnode-pressure" in call.args[0] for call in river.read.call_args_list))

    def test_same_pids_get_one_additional_pair(self):
        river = self.river()
        self.assertTrue(river.diagnose(resample_stall=True))
        extra = [call.args[:2] for call in river.read.call_args_list
                 if call.args[0].startswith("resample-") and call.args[0].endswith(".kcdata")]
        self.assertCountEqual(extra, [
            ("resample-SpringBoard-169.kcdata", [river.helper, "stackshot", "169"]),
            ("resample-backboardd-61.kcdata", [river.helper, "stackshot", "61"]),
        ])
        river.mark.assert_any_call("stall-resample-end",
                                   stable_pids={"SpringBoard": "169", "backboardd": "61"},
                                   captured={"SpringBoard": True, "backboardd": True})

    def test_system_sample_is_first_and_runs_once(self):
        river = self.river()
        self.assertTrue(river.diagnose(system_stall=True))
        self.assertEqual(river.read.call_args_list[0].args,
                         ("stall-system.kcdata", [river.helper, "stackshot", "system"]))
        self.assertEqual(sum(call.args[0] == "stall-system.kcdata"
                             for call in river.read.call_args_list), 1)
        self.assertFalse(any(call.args[0].startswith("resample-")
                             for call in river.read.call_args_list))
        river.mark.assert_any_call("stall-system-end", captured=True)

    def test_rejected_system_sample_preserves_targeted_diagnostics(self):
        river = self.river()
        normal = river.read.side_effect

        def read(name, argv, timeout):
            if name == "stall-system.kcdata":
                raise RuntimeError("capture denied")
            return normal(name, argv, timeout)

        river.read.side_effect = read
        self.assertTrue(river.diagnose(system_stall=True))
        river.mark.assert_any_call("stall-system-end", captured=False)
        river.read.assert_any_call("failure-backboardd-61.kcdata",
                                   [river.helper, "stackshot", "61"], timeout=16)

    def test_opt_in_vnode_sample_follows_system_capture_and_failure_is_nonfatal(self):
        river = self.river()
        normal = river.read.side_effect

        def read(name, argv, timeout):
            if name == "stall-vnode-pressure.txt":
                raise RuntimeError("counter read denied")
            return normal(name, argv, timeout)

        river.read.side_effect = read
        self.assertTrue(river.diagnose(system_stall=True, vnode_stall=True))
        self.assertEqual([call.args[0] for call in river.read.call_args_list[:2]],
                         ["stall-system.kcdata", "stall-vnode-pressure.txt"])
        river.read.assert_any_call("stall-vnode-pressure.txt", [river.helper, "vnode-pressure"], timeout=4)

    def test_restarted_process_is_not_compared_to_the_original(self):
        river = self.river(latest=RESTARTED)
        self.assertTrue(river.diagnose(resample_stall=True))
        extra = [call.args[0] for call in river.read.call_args_list
                 if call.args[0].startswith("resample-") and call.args[0].endswith(".kcdata")]
        self.assertEqual(extra, ["resample-SpringBoard-169.kcdata"])
        river.mark.assert_any_call("stall-resample-end", stable_pids={"SpringBoard": "169"},
                                   captured={"SpringBoard": True})


if __name__ == "__main__":
    unittest.main()
