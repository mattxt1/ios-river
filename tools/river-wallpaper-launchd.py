#!/usr/bin/env python3
"""Add the opt-in wallpaper reader job to an extracted River launchd plist."""

import argparse
import os
from pathlib import Path
import plistlib

LABEL = "org.river.wallpaper-trace"
JOB_PATH = f"/System/Library/LaunchDaemons/{LABEL}.plist"
HELPER = "/usr/local/bin/river-wallpaper-log"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()

    config = plistlib.loads(args.base.read_bytes())
    jobs = config["LaunchDaemons"]
    if JOB_PATH in jobs or any(job.get("Label") == LABEL for job in jobs.values()):
        parser.error("A wallpaper trace job is already present")
    jobs[JOB_PATH] = {
        "Label": LABEL,
        "ProgramArguments": [HELPER, "-b", "-w", "-t", "420"],
        "UserName": "root",
        "RunAtLoad": True,
    }
    os.umask(0o077)
    with args.output.open("xb") as output:
        plistlib.dump(config, output, fmt=plistlib.FMT_BINARY, sort_keys=False)


if __name__ == "__main__":
    main()
