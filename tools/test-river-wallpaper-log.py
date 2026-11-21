#!/usr/bin/env python3
"""Check the wallpaper reader with the compiled host fixture."""

import os
import re
import subprocess
import sys
import tempfile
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
        start, push, notification, generic, observer, wallpaper, missing_ticks, gallery, active, end = result.stdout.splitlines()
        self.assertRegex(start, r"^# oslog activating CT=\d+ timebase=[1-9]\d*/[1-9]\d*$")
        self.assertRegex(push, r"^CT=100 RX=[1-9]\d* UTC=3660\.000000 stage=proactive-gallery 01:01:00\.000 ")
        self.assertIn("Push To Proactive", push)
        self.assertRegex(notification, r"^CT=200 RX=[1-9]\d* UTC=1\.000000 stage=active-home-notice 00:00:01\.000 ")
        self.assertIn("stage=active-config-notice", generic)
        self.assertIn("(RunningBoardServices)", observer)
        self.assertIn("initializing PRSWallpaperObserver", observer)
        self.assertRegex(wallpaper, r"^CT=300 RX=[1-9]\d* UTC=1\.000000 stage=wallpaper-set ")
        self.assertRegex(missing_ticks, r"^CT=- RX=[1-9]\d* UTC=1\.000000 stage=wallpaper-snapshot ")
        self.assertRegex(gallery, r"^CT=- RX=[1-9]\d* UTC=1\.000000 stage=gallery-update ")
        receipt_ticks = [int(re.search(r" RX=(\d+)", line)[1])
                         for line in (push, notification, observer, wallpaper, missing_ticks, gallery)]
        self.assertEqual(receipt_ticks, sorted(receipt_ticks))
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
        push, extra, gallery, end = result.stdout.splitlines()
        self.assertTrue(push.startswith("01:01:00.000 Df PosterBoard[26] (PosterBoard) "))
        self.assertIn("PosterBoardExtra", extra)
        self.assertIn("gallery update received", gallery)
        self.assertEqual(end, "oslog: stream ended (42)")

    def test_boot_logging_requires_exact_flag(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE.parent) as work:
            output = Path(work) / "boot.log"
            result = self.run_fixture("-b", "-w", "-t", "1", OSLOG_TEST_BOOT_FILE=str(output),
                                      OSLOG_TEST_BOOT_ARGS="other=rwt=1 rwt=10")
            self.assertEqual(result.returncode, 0)
            self.assertFalse(output.exists())
            result = self.run_fixture("-b", "-w", "-t", "1", OSLOG_TEST_BOOT_FILE=str(output),
                                      OSLOG_TEST_BOOT_ARGS="test=1 rwt=1 another=2")
            self.assertEqual(result.returncode, 0, result.stderr)
            trace = output.read_text()
            self.assertEqual(output.stat().st_mode & 0o777, 0o600)
            self.assertIn("stage=active-home-notice", trace)
            self.assertIn("stage=gallery-update", trace)
            self.assertIn("stage=wallpaper-snapshot", trace)
            self.assertNotIn("stage=context", trace)
            self.assertIn("source-filter=requested processes=SpringBoard,PosterBoard", trace)
            self.assertRegex(trace, r"counts callbacks=9 formatted=7 retained=6 cpu_us=\d+")
            self.assertNotIn("Will reap gallery snapshot", trace)
            self.assertIn("# oslog deadline", trace)

    def test_boot_stops_at_cpu_budget(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE.parent) as work:
            output = Path(work) / "boot.log"
            result = self.run_fixture("-b", "-w", "-t", "4", OSLOG_TEST_BOOT_FILE=str(output),
                                      OSLOG_TEST_BOOT_ARGS="rwt=1", OSLOG_TEST_CPU_BUDGET="1")
            self.assertEqual(result.returncode, 1, result.stderr)
            trace = output.read_text()
            self.assertIn("cpu_us=30000000", trace)
            self.assertIn("reason=cpu-budget", trace)
            self.assertNotIn("# oslog deadline", trace)

    def test_boot_refuses_unfiltered_fallback(self):
        with tempfile.TemporaryDirectory(dir=FIXTURE.parent) as work:
            for env in ({"OSLOG_TEST_NO_FILTER": "1"}, {"LOG_USE_STREAMFILTER": "0"}):
                with self.subTest(env=env):
                    output = Path(work) / (next(iter(env)) + ".log")
                    result = self.run_fixture("-b", "-w", "-t", "1", OSLOG_TEST_BOOT_FILE=str(output),
                                              OSLOG_TEST_BOOT_ARGS="rwt=1", **env)
                    self.assertEqual(result.returncode, 1)
                    trace = output.read_text()
                    self.assertIn("process filter API unavailable", trace)
                    self.assertNotIn("# oslog active CT=", trace)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: test-river-wallpaper-log.py FIXTURE")
    FIXTURE = Path(sys.argv.pop()).resolve()
    unittest.main()
