#!/usr/bin/env python3
"""Start a readback process, then issue one launch request while draining capture."""
from pathlib import Path
import subprocess
import threading
import time


def capture_and_launch(capture_command, launch_command, folder):
    folder = Path(folder)
    folder.mkdir()
    first_capture = threading.Event()
    capture = subprocess.Popen(capture_command, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    timing = {}

    def drain():
        with (folder / 'capture.txt').open('wb') as output:
            for line in iter(capture.stdout.readline, b''):
                output.write(line)
                if line.startswith(b'capture index=') and b'video_hash=' in line:
                    if 'capture_started' not in timing:
                        timing['capture_started'] = time.monotonic()
                    first_capture.set()

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    try:
        if not first_capture.wait(8):
            raise RuntimeError('No valid compositor sample before launch')
        timing['launch_started'] = time.monotonic()
        with (folder / 'launch.txt').open('wb') as output:
            result = subprocess.run(launch_command, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT, timeout=35)
        timing['launch_returned'] = time.monotonic()
        timing['launch_exit'] = result.returncode
        timing['capture_exit'] = capture.wait(timeout=20)
        reader.join(timeout=2)
        if reader.is_alive():
            raise RuntimeError('Capture stream did not close')
        return timing
    finally:
        if capture.poll() is None:
            capture.kill()
            capture.wait(timeout=3)
        reader.join(timeout=2)
        capture.stdout.close()
