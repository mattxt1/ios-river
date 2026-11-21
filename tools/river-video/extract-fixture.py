#!/usr/bin/env python3
"""Write a bounded H.264 fixture with SPS/PPS and length-prefixed access units."""
from pathlib import Path
import re
import struct
import subprocess
import sys

source, destination = map(Path, sys.argv[1:])
raw = subprocess.run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-i', str(source),
    '-map', '0:v:0', '-c', 'copy', '-bsf:v', 'h264_mp4toannexb,h264_metadata=aud=insert',
    '-f', 'h264', '-'], capture_output=True, check=True).stdout
units = [part for part in re.split(b'\x00\x00\x00?\x01', raw) if part]
sps, pps, samples, current = None, None, [], []
for nal in units:
    kind = nal[0] & 31
    if kind == 7:
        sps = nal
    elif kind == 8:
        pps = nal
    elif kind == 9:
        if current:
            samples.append(b''.join(current))
            current = []
    else:
        current.append(struct.pack('>I', len(nal)) + nal)
if current:
    samples.append(b''.join(current))
assert sps and pps and 1 <= len(samples) <= 96
assert sps[1] == 66, 'Expected baseline H.264'
# Fixed 24 fps test fixture. Each packet contains the original compressed NALs.
header = b'RVH26401' + struct.pack('>IIII', len(sps), len(pps), len(samples), 24)
result = header + sps + pps + b''.join(struct.pack('>I',len(p)) + p for p in samples)
assert len(result) <= 8 * 1024 * 1024
with destination.open('xb') as output:
    output.write(result)
print(len(samples), 'access units,', len(result), 'bytes')
