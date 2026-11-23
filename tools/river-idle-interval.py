#!/usr/bin/env python3
"""Compare two bounded River power snapshots from the same boot."""
import argparse
import json
from pathlib import Path


def snapshot(path):
    pairs = [line.split("=", 1) for line in path.read_text().splitlines()]
    fields = dict(pairs)
    if len(fields) != len(pairs) or fields.get("version") != "1" or pairs[-1] != ["end", "1"]:
        raise ValueError("Incomplete, duplicate, or unknown snapshot")
    return fields


def compare(before, after):
    boot = ("boot_seconds", "boot_microseconds")
    if tuple(int(before[key]) for key in boot) != tuple(int(after[key]) for key in boot):
        raise ValueError("Snapshots identify different boots")
    first_lo, last_lo = (int(row["absolute_before_ns"]) for row in (before, after))
    first_hi, last_hi = (int(row["absolute_after_ns"]) for row in (before, after))
    elapsed = int(after["continuous_ns"]) - int(before["continuous_ns"])
    if not 0 <= first_lo <= first_hi <= last_lo <= last_hi or elapsed <= 0:
        raise ValueError("Clock endpoints are out of order")
    sleep_lower = elapsed - (last_hi - first_lo)
    sleep_upper = elapsed - (last_lo - first_hi)
    result = {
        "continuous_elapsed_ns": elapsed,
        "continuous_minus_absolute_bounds_ns": [sleep_lower, sleep_upper],
        "endpoint_bracket_ns": [first_hi - first_lo, last_hi - last_lo],
        "battery_endpoints": [before["battery"], after["battery"]],
    }
    keys = ("cpu_user", "cpu_system", "cpu_idle", "cpu_nice")
    if all(key in row for row in (before, after) for key in keys):
        deltas = {key: (int(after[key]) - int(before[key])) % (2**32) for key in keys}
        result["scheduler_cpu_tick_deltas"] = deltas
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(snapshot(args.before), snapshot(args.after)), indent=2))


if __name__ == "__main__":
    main()
