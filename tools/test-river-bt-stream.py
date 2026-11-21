#!/usr/bin/env python3
"""Exercise the committed bridge implementation against host fixtures."""
import os
from pathlib import Path
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
patch = (repo / "xnu/patches/0360-river-bluetooth-h4-stream.patch").read_text()
with tempfile.TemporaryDirectory(prefix="river-bt-stream-") as temporary:
    directory = Path(temporary)
    for name in ("river_bt_h4.h", "river_bt_stream.h"):
        section = patch.split(f"+++ b/bsd/dev/{name}\n", 1)[1].split("\ndiff --git", 1)[0]
        hunk, body = section.split("\n", 1)
        if not hunk.startswith("@@ -0,0 ") or any(not line.startswith("+") for line in body.splitlines()):
            raise ValueError(f"Expected one complete new-file hunk for {name}")
        # The fixture supplies the same kernel calls and types with in-memory substitutes.
        lines = [line[1:] for line in body.splitlines() if not line.startswith("+#include <sys/")]
        (directory / name).write_text("\n".join(lines) + "\n")
    executable = directory / "river-bt-stream-host"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", "-fsanitize=address,undefined", "-I", str(directory),
                    str(repo / "tools/tests/river-bt-stream-host.c"), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
