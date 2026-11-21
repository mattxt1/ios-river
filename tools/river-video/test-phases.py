#!/usr/bin/env python3
"""Check setup and decode budgets independently using the actual watchdog."""
from pathlib import Path
import os
import subprocess
import tempfile
import time

repo = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix='video-phases-', dir=repo.parents[1]) as folder:
    root = Path(folder)
    source = root / 'phases.c'
    binary = root / 'phases'
    source.write_text('#include "river-video-phases.h"\n'
        'int main(int argc, char **argv) { (void)argv; '
        'if (river_video_start_phased_deadline()) return 1; '
        'if (argc > 1) { struct timespec delay = {.tv_sec=8}; '
        'while (nanosleep(&delay,&delay) && errno==EINTR) {} river_video_begin_decode(); } '
        'for (;;) pause(); }\n')
    subprocess.run(['xcrun','--sdk','macosx','clang','-Wall','-Wextra','-Werror','-I',
        str(repo/'phone-tools'),str(source),'-o',str(binary)],check=True)
    jobs = []
    for name, args in [('setup',[]),('decode',['decode'])]:
        stream = (root/name).open('wb')
        jobs.append((name,stream,subprocess.Popen([str(binary),*args],stderr=stream),time.monotonic()))
    read_fd, write_fd = os.pipe()
    try:
        os.set_blocking(write_fd,False)
        try:
            while True: os.write(write_fd,b'x'*4096)
        except BlockingIOError: pass
        os.set_blocking(write_fd,True)
        blocked = subprocess.Popen([str(binary)],stderr=write_fd)
        started = time.monotonic()
        for name, stream, process, start in jobs:
            assert process.wait(timeout=24)==124
            stream.close()
            text = (root/name).read_text()
            expected = 'window=setup elapsed=20s' if name=='setup' else 'window=decode elapsed=10s'
            assert expected in text,text
            if name=='decode':
                assert 'window=setup elapsed=5s' in text,text
                assert 'window=decode elapsed=2s' in text,text
            print('PASS',name,'independent deadline')
        assert blocked.wait(timeout=4)==124
        assert time.monotonic()-started<24
        print('PASS blocked diagnostic output hard exit')
    finally:
        os.close(write_fd)
        os.close(read_fd)
