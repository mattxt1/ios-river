#!/usr/bin/env python3
"""Extract only River's WCNSS split files from a local raw ext4 modem image."""

import argparse
import os
from pathlib import Path
import re
import runpy
import struct


def read_file(fs, inode, maximum):
    record = fs.inode(inode)
    if fs.u16(record, 0) & 0xf000 != 0x8000:
        raise ValueError("Expected a regular firmware file")
    size = fs.u32(record, 4) | (fs.u32(record, 108) << 32)
    if size > maximum:
        raise ValueError(f"Unexpected firmware file size {size}")
    return fs.content(inode)


def extract(fs):
    directory = fs.lookup("/image")
    candidates = {}
    for name, inode, _ in fs.directory(directory):
        if name == "wcnss.mdt" or re.fullmatch(r"wcnss\.b\d{2}", name, re.ASCII):
            if name in candidates:
                raise ValueError(f"Duplicate firmware entry {name}")
            candidates[name] = inode
    mdt_inode = candidates.get("wcnss.mdt")
    if mdt_inode is None:
        raise ValueError("Missing /image/wcnss.mdt")
    mdt = read_file(fs, mdt_inode, 1024 * 1024)
    if len(mdt) < 52 or mdt[:6] != b"\x7fELF\x01\x01":
        raise ValueError("Expected a little-endian ELF32 WCNSS MDT")
    offset, = struct.unpack_from("<I", mdt, 28)
    entry_size, count = struct.unpack_from("<HH", mdt, 42)
    if entry_size != 32 or not 0 < count <= 100 or offset + entry_size * count > len(mdt):
        raise ValueError("Invalid WCNSS program headers")
    result = {"wcnss.mdt": mdt}
    remaining = 8 * 1024 * 1024
    for index in range(count):
        size, = struct.unpack_from("<I", mdt, offset + index * entry_size + 16)
        if size == 0:
            continue
        name = f"wcnss.b{index:02d}"
        if name not in candidates or size > remaining:
            raise ValueError(f"Missing or oversized firmware segment {name}")
        payload = read_file(fs, candidates[name], size)
        if len(payload) != size:
            raise ValueError(f"Wrong size for {name}")
        result[name] = payload
        remaining -= size
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("output", type=Path, help="New private output directory")
    args = parser.parse_args()
    if not args.image.is_file() or str(args.image).startswith("ssh:"):
        parser.error("A local regular raw ext4 image is required")
    ext4 = runpy.run_path(str(Path(__file__).with_name("river-ext4-read.py")))["Ext4"]
    fs = ext4(args.image)
    with fs.f:
        result = extract(fs)
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    for name, data in result.items():
        with (args.output / name).open("xb") as output:
            output.write(data)
    print(f"Extracted {len(result)} WCNSS files, {sum(map(len, result.values()))} bytes.")
    print("Vendor provenance and authentication must be verified separately.")


if __name__ == "__main__":
    main()
