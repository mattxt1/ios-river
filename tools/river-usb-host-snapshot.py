#!/usr/bin/env python3
"""Snapshot macOS's existing River USB Ethernet state without sending a probe."""
from datetime import datetime, timezone
import json
import plistlib
import re
import subprocess
import time

HOST_MAC = "02:00:5e:77:ee:01"
PEER = "192.168.7.2"


def query(argv):
    try:
        result = subprocess.run(argv, capture_output=True, timeout=4, check=False)
        return result.returncode, result.stdout, result.stderr.decode(errors="replace").strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, b"", str(error)


def river_registry(data):
    rows = []

    def visit(node):
        if (node.get("idVendor") == 0x1209 and node.get("idProduct") == 1 and
            ("River XNU (USB Ethernet)" in (node.get("USB Product Name"), node.get("IORegistryEntryName")) or
             node.get("USB Vendor Name") == "river-xnu")):
            rows.append({key: node[key] for key in ("locationID", "IORegistryEntryID") if key in node})
        for child in node.get("IORegistryEntryChildren", []):
            visit(child)

    for node in plistlib.loads(data):
        visit(node)
    return rows


def cdc_interfaces(data):
    result = {}
    for block in re.split(r"(?m)(?=^\w+: flags=)", data):
        if not re.search(rf"(?im)^\s*ether\s+{HOST_MAC}\s*$", block):
            continue
        lines = block.splitlines()
        name = lines[0].split(":", 1)[0]
        result[name] = [line.strip() for line in lines
                        if line == lines[0] or line.strip().startswith(("inet ", "media:", "status:"))]
    return result


def main():
    snapshot = {"started_utc": datetime.now(timezone.utc).isoformat(), "started_monotonic_ns": time.monotonic_ns()}
    commands = {
        "route": ["/sbin/route", "-n", "get", PEER],
        "neighbor": ["/usr/sbin/arp", "-n", PEER],
        "interfaces": ["/sbin/ifconfig", "-a"],
        "usb_registry": ["/usr/sbin/ioreg", "-a", "-r", "-c", "IOUSBHostDevice"],
    }
    for name, argv in commands.items():
        started = time.monotonic_ns()
        status, data, error = query(argv)
        item = {"status": status, "started_monotonic_ns": started, "finished_monotonic_ns": time.monotonic_ns()}
        if error:
            item["error"] = error
        if name == "usb_registry" and status == 0:
            try:
                item["river_matches"] = river_registry(data)
            except (ValueError, TypeError, AttributeError, plistlib.InvalidFileException) as failure:
                item["parse_error"] = str(failure)
        elif name == "interfaces" and status == 0:
            item["cdc_interfaces"] = cdc_interfaces(data.decode(errors="replace"))
        elif name in ("route", "neighbor"):
            item["text"] = data.decode(errors="replace").strip()
        snapshot[name] = item
    for interface in snapshot["interfaces"].get("cdc_interfaces", {}):
        status, data, error = query(["/usr/sbin/netstat", "-n", "-b", "-I", interface])
        snapshot.setdefault("counters", {})[interface] = {
            "status": status, "text": data.decode(errors="replace").strip(), "error": error,
        }
    snapshot["finished_monotonic_ns"] = time.monotonic_ns()
    print(json.dumps(snapshot, indent=2))


if __name__ == "__main__":
    main()
