#!/usr/bin/env python3
"""Conservatively match calibrated wallpaper samples to fitted submissions."""

import argparse
import json
from pathlib import Path

POINTS = [[x, y] for y in (320, 736, 1216, 1700) for x in (86, 337, 742, 995)]
CONTROL_KINDS = ("placeholder", "lock", "other")
MARGIN = 1
MIN_POINTS = 14
MIN_RUN = 3
MAX_GAP_NS = 2_000_000_000


def signature(values):
    if not isinstance(values, list) or len(values) != 16 or any(
        type(value) is not int or not 0 <= value <= 0xfff for value in values
    ):
        raise ValueError("Expected sixteen RGB444 values")
    return values


def near(sample, reference):
    return sum(
        all(abs(((a >> shift) & 15) - ((b >> shift) & 15)) <= MARGIN for shift in (0, 4, 8))
        for a, b in zip(sample, reference)
    ) >= MIN_POINTS


def classify(trace, references):
    if (trace.get("kind") != "fit_scanout_content_samples" or trace.get("version") != 1
            or trace.get("points") != POINTS or references.get("points") != POINTS):
        raise ValueError("Trace and references must use the version 1 fit sample coordinates")
    positive = [signature(sample) for sample in references["positive"]]
    holdout = [signature(sample) for sample in references["holdout_positive"]]
    if len(positive) < 2 or not holdout:
        raise ValueError("Provide two confirmed positive samples and independent positive holdout")

    def known(sample):
        return any(near(sample, ref) for ref in positive)

    for group in ("control", "holdout_control"):
        for kind in CONTROL_KINDS:
            controls = references[group][kind]
            if not controls or any(known(signature(control)) for control in controls):
                raise ValueError(f"Calibration lacks a separating {group} sample for {kind}")
    if not all(known(sample) for sample in holdout):
        raise ValueError("Independent positive holdout did not match")

    records = trace["records"]
    if trace.get("total") != len(records) or len(records) > 480:
        raise ValueError("Incomplete or oversized scanout trace")
    timestamps = [row["submit_continuous_ns"] for row in records]
    if (any(type(tick) is not int or not 0 <= tick < 480_000_000_000 for tick in timestamps)
            or any(b - a < 1_000_000_000 for a, b in zip(timestamps, timestamps[1:]))):
        raise ValueError("Invalid boot-window submission timestamps")
    matches = [known(signature(row["rgb444"])) for row in records]
    run = 0
    for i, matched in enumerate(matches):
        if not matched:
            run = 0
            continue
        run = run + 1 if run and timestamps[i] - timestamps[i - 1] <= MAX_GAP_NS else 1
        if run == MIN_RUN:
            first = i + 1 - MIN_RUN
            return {
                "last_nonmatching_submit_ns": (
                    timestamps[first - 1] if first and not matches[first - 1] else None
                ),
                "first_matching_submit_ns": timestamps[first],
                "stable_match_confirmed_submit_ns": timestamps[i],
                "clock": "device-continuous",
                "boundary": "fitted buffer submission",
            }
    return {"first_matching_submit_ns": None, "reason": "No three-sample stable match"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("references", type=Path)
    args = parser.parse_args()
    try:
        result = classify(json.loads(args.trace.read_text()), json.loads(args.references.read_text()))
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
