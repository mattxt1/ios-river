#!/usr/bin/env python3
"""Check the wallpaper reader with the compiled host fixture."""

import os
import subprocess
import sys
import unittest
from pathlib import Path


class WallpaperLogTest(unittest.TestCase):
    def run_fixture(self, *args, **env):
        return subprocess.run(
            [str(FIXTURE), *args],
            env={**os.environ, "TZ": "UTC", **env},
            capture_output=True,
            text=True,
            timeout=5,
        )

    def test_clock_step_and_filter(self):
        result = self.run_fixture("-w", "-t", "1")
        self.assertEqual(result.returncode, 0, result.stderr)
        start, push, notification, observer, wallpaper, missing_ticks, active, end = result.stdout.splitlines()
        self.assertRegex(start, r"^# oslog activating CT=\d+ timebase=[1-9]\d*/[1-9]\d*$")
        self.assertTrue(push.startswith("CT=100 01:01:00.000 "))
        self.assertIn("Push To Proactive", push)
        self.assertTrue(notification.startswith("CT=200 00:00:01.000 "))
        self.assertIn("PRSServiceDidUpdateActivePosterConfigurationNotification", notification)
        self.assertIn("CT=250 00:00:01.000 Df SpringBoard[26] (RunningBoardServices)", observer)
        self.assertIn("initializing PRSWallpaperObserver", observer)
        self.assertIn("CT=300 00:00:01.000 Df SpringBoard[26] (SpringBoard) SETTING WALLPAPER", wallpaper)
        self.assertTrue(missing_ticks.startswith("CT=0 "))
        self.assertRegex(active, r"^# oslog active CT=\d+$")
        self.assertRegex(end, r"^# oslog deadline CT=\d+$")

    def test_missing_activation_fails(self):
        result = self.run_fixture("-w", "-t", "1", OSLOG_TEST_NO_ACTIVATION="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("did not activate before deadline", result.stderr)

    def test_invalidated_stream_fails(self):
        result = self.run_fixture("-w", "-t", "1", OSLOG_TEST_INVALIDATE="1")
        self.assertEqual(result.returncode, 1)
        self.assertIn("stream ended (42)", result.stdout)
        self.assertNotIn("deadline", result.stdout)

    def test_rejects_invalid_wallpaper_windows(self):
        for args in ((), ("-t", "0"), ("-t", "601"), ("-t", "1s"), ("-t", "1", "PosterBoard")):
            with self.subTest(args=args):
                result = self.run_fixture("-w", *args)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")

    def test_legacy_output_and_process_substrings(self):
        result = self.run_fixture("-t", "1", "PosterBoard", OSLOG_TEST_INVALIDATE="1")
        self.assertEqual(result.returncode, 0)
        push, extra, end = result.stdout.splitlines()
        self.assertTrue(push.startswith("01:01:00.000 Df PosterBoard[26] (PosterBoard) "))
        self.assertIn("PosterBoardExtra", extra)
        self.assertEqual(end, "oslog: stream ended (42)")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: test-river-wallpaper-log.py FIXTURE")
    FIXTURE = Path(sys.argv.pop()).resolve()
    unittest.main()
