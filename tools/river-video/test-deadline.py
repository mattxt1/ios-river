#!/usr/bin/env python3
"""Exercise the actual diagnostic deadline, including a blocked stderr pipe."""
from pathlib import Path
import os
import subprocess
import tempfile
import time

repo = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='video-deadline-', dir=repo.parents[1]) as folder:
    root = Path(folder)
    source = root / 'wait.c'
    binary = root / 'wait'
    source.write_text('#include "river-video-deadline.h"\n'
                      'int main(void) { if (river_video_start_deadline()) return 1; '
                      'for (;;) pause(); }\n')
    subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-Wall', '-Wextra', '-Werror',
                    '-I', str(repo / 'phone-tools'), str(source), '-o', str(binary)], check=True)
    start = time.monotonic()
    result = subprocess.run([str(binary)], capture_output=True, timeout=14)
    assert result.returncode == 124, result.stderr
    assert b'deadline=10s' in result.stderr and b'pc=' in result.stderr, result.stderr
    assert time.monotonic() - start < 13
    print('PASS own-process thread capture and exit within 13 seconds')
    reader, writer = os.pipe()
    try:
        os.set_blocking(writer, False)
        try:
            while True:
                os.write(writer, b'x' * 4096)
        except BlockingIOError:
            pass
        os.set_blocking(writer, True)
        start = time.monotonic()
        result = subprocess.run([str(binary)], stderr=writer, timeout=14)
        assert result.returncode == 124
        assert 11.5 < time.monotonic() - start < 13
        print('PASS hard deadline despite blocked diagnostic output')
    finally:
        os.close(writer)
        os.close(reader)
