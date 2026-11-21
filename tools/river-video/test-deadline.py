#!/usr/bin/env python3
"""Exercise the actual diagnostic deadline, including a blocked stderr pipe."""
from pathlib import Path
import os
import re
import subprocess
import tempfile
import time

repo = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='video-deadline-', dir=repo.parents[1]) as folder:
    root = Path(folder)
    source = root / 'wait.c'
    binary = root / 'wait'
    source.write_text('#include "river-video-deadline.h"\n'
                      'int main(int argc, char **argv) { (void)argv; '
                      'if (river_video_start_deadline()) return 1; '
                      'if (argc > 1) { volatile unsigned long long ticks = 0; for (;;) ++ticks; } '
                      'for (;;) pause(); }\n')
    subprocess.run(['xcrun', '--sdk', 'macosx', 'clang', '-Wall', '-Wextra', '-Werror',
                    '-I', str(repo / 'phone-tools'), str(source), '-o', str(binary)], check=True)
    busy = subprocess.Popen([str(binary), "busy"], stderr=subprocess.PIPE)
    start = time.monotonic()
    result = subprocess.run([str(binary)], capture_output=True, timeout=14)
    assert result.returncode == 124, result.stderr
    assert b'deadline=10s' in result.stderr and b'pc=' in result.stderr, result.stderr
    assert all(f'sample={t}s'.encode() in result.stderr for t in (2, 5, 10)), result.stderr
    assert time.monotonic() - start < 13
    busy_output = busy.communicate(timeout=4)[1]
    assert busy.returncode == 124, busy_output
    waiting_cpu = max(map(int, re.findall(rb'user_us=(\d+)', result.stderr)))
    busy_cpu = max(map(int, re.findall(rb'user_us=(\d+)', busy_output)))
    assert waiting_cpu < 500000 and busy_cpu > 1000000, (waiting_cpu, busy_cpu)
    print('PASS own-process samples and CPU distinction between busy and waiting threads')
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
