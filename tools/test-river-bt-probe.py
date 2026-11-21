#!/usr/bin/env python3
"""Exercise the Bluetooth probe implementation directly from its kernel patch."""
import os
from pathlib import Path
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
patch = repo / "xnu/patches/0359-river-bluetooth-version-probe.patch"
header = patch.read_text().split("+++ b/bsd/dev/river_bt_probe.h\n", 1)[1]
hunk, source = header.split("\n", 1)
lines = source.splitlines()
if not hunk.startswith("@@ -0,0 ") or not all(line.startswith("+") for line in lines):
    raise ValueError("Expected one complete new-file hunk")
with tempfile.TemporaryDirectory(prefix="river-bt-probe-", dir=os.environ.get("TMPDIR")) as temporary:
    directory = Path(temporary)
    (directory / "river_bt_probe.h").write_text("".join(line[1:] + "\n" for line in lines))
    executable = directory / "river-bt-probe-host"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-I", str(directory),
                    str(repo / "tools/tests/river-bt-probe-host.c"), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
