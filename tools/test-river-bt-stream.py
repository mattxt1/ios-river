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
    headers = directory / "bsd/dev"
    headers.mkdir(parents=True)
    for name in ("river_bt_h4.h", "river_bt_stream.h"):
        section = patch.split(f"+++ b/bsd/dev/{name}\n", 1)[1].split("\ndiff --git", 1)[0]
        hunk, body = section.split("\n", 1)
        if not hunk.startswith("@@ -0,0 ") or any(not line.startswith("+") for line in body.splitlines()):
            raise ValueError(f"Expected one complete new-file hunk for {name}")
        (headers / name).write_text("".join(line[1:] + "\n" for line in body.splitlines()))
    for name in ("0361-river-bluetooth-stream-lifecycle.patch",
                 "0362-river-bluetooth-stock-close-ack.patch"):
        patch_path = repo / "xnu/patches" / name
        subprocess.run(["patch", "-s", "-p1", "-i", str(patch_path)], cwd=directory, check=True)
    native = repo / "xnu/patches/0363-river-native-bluetooth-service.patch"
    stream_patch, _ = native.read_text().split("diff --git a/iokit/", 1)
    subprocess.run(["patch", "-s", "-p1"], cwd=directory, text=True, input=stream_patch, check=True)
    registry = repo / "xnu/patches/0366-river-bluetooth-registry-identity.patch"
    stream_patch, _ = registry.read_text().split("diff --git a/iokit/", 1)
    subprocess.run(["patch", "-s", "-p1"], cwd=directory, text=True, input=stream_patch, check=True)
    trace = repo / "xnu/patches/0368-river-bluetooth-startup-trace.patch"
    stream_patch, _ = trace.read_text().split("diff --git a/bsd/kern/", 1)
    subprocess.run(["patch", "-s", "-p1"], cwd=directory, text=True, input=stream_patch, check=True)
    capabilities = repo / "xnu/patches/0369-river-bluetooth-capability-trace.patch"
    subprocess.run(["patch", "-s", "-p1", "-i", str(capabilities)], cwd=directory, check=True)
    # The fixture supplies the same kernel calls and types with in-memory substitutes.
    stream = headers / "river_bt_stream.h"
    lines = [line for line in stream.read_text().splitlines() if not line.startswith(("#include <sys/", "#include <os/"))]
    stream.write_text("\n".join(lines) + "\n")
    executable = directory / "river-bt-stream-host"
    subprocess.run([os.environ.get("CC", "clang"), "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", "-fsanitize=address,undefined", "-I", str(headers),
                    str(repo / "tools/tests/river-bt-stream-host.c"), "-o", str(executable)], check=True)
    result = subprocess.run([str(executable)], check=True, text=True, stdout=subprocess.PIPE)
    trace = [line.split("trace pid=", 1)[1] for line in result.stdout.splitlines() if "trace pid=" in line]
    assert trace[:8] == [
        "42 open result=1",
        "42 tx opcode=0x0c03 bytes=3",
        "42 reject opcode=0xfc18 status=1",
        "42 rx event=0x0e opcode=0x0c03 status=12 bytes=6",
        "42 rx event=0x0f opcode=0x0401 status=22 bytes=6",
        "42 rx event=0x0e opcode=0x1002 status=0 bytes=70 caps_octet18=0x83",
        "42 rx event=0x0e opcode=0x1002 status=1 bytes=70",
        "42 rx event=0x0e opcode=0x1002 status=0 bytes=6",
    ]
    assert trace[8:-2] == ["42 rx event=0xff bytes=4"] * 57
    assert trace[-2:] == [
        "42 close cmd_tx=1 evt_rx=70 acl_tx=0 acl_rx=0 records=64",
        "42 exit status=3 signal=0 reason=7 code=0x123",
    ]
    print(result.stdout, end="")
