#!/usr/bin/env python3
"""Compare actual default/local native decode of one pre-extracted clip."""
from pathlib import Path
import re
import struct
import subprocess
import sys

binary, fixture = map(Path, sys.argv[1:])
expected = struct.unpack_from('>I', fixture.read_bytes(), 16)[0]
hashes = []
for route in ('default', 'local'):
    result = subprocess.run([str(binary.resolve()), str(fixture.resolve()), route],
        capture_output=True, text=True, timeout=40)
    print(result.stdout, end='')
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        raise SystemExit(result.returncode)
    summary = re.search(r'inputs=(\d+) outputs=(\d+) changing=(\d+) bad=(\d+)',result.stdout)
    assert summary and tuple(map(int, summary.groups())) == (expected,expected,expected,0)
    hashes.append(re.findall(r'hash=([0-9a-f]+)',result.stdout))
assert hashes[0] and hashes[0] == hashes[1], hashes
print('PASS identical sampled output hashes from both decode routes')
