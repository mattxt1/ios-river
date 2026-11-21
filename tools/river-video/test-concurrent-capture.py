#!/usr/bin/env python3
"""Simulate a slow launch reply while capturing two real decoded clip frames."""
from pathlib import Path
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import zlib

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('concurrent_capture', here/'capture-concurrently.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
# These inputs come from test-app-frames, using the exact app decoder/render code.
first, last = map(Path, sys.argv[1:])
with tempfile.TemporaryDirectory(prefix='capture-dry-run-',dir=here.parents[2]) as directory:
    root = Path(directory)
    for name, source in [('first',first),('last',last)]:
        subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-i',str(source),
            '-vf','scale=201:113','-frames:v','1',str(root/(name+'.ppm'))],check=True)
    marker = root/'launched'
    sampler = root/'sampler.py'
    sampler.write_text('''import hashlib,pathlib,time,zlib
root=pathlib.Path(__file__).parent
print('capture_ready',flush=True)
for i in range(28):
    path=root/('first.ppm' if i%2==0 else 'last.ppm')
    data=path.read_bytes()
    active=(root/'launched').exists()
    print('capture index=%d time=%f active=%d video_hash=%s'%(i,time.monotonic(),active,hashlib.sha256(data).hexdigest()),flush=True)
    if active: print('frame index=%d data=%s'%(i,zlib.compress(data).hex()),flush=True)
    time.sleep(.2)
''')
    launch = root/'launch.py'
    launch.write_text('import pathlib,time\npathlib.Path(__file__).with_name("launched").touch()\ntime.sleep(6)\nprint("launch returned")\n')
    result = module.capture_and_launch([sys.executable,str(sampler)],
        [sys.executable,str(launch)],root/'records')
    assert result['capture_started'] < result['launch_started'] < result['launch_returned']
    text = (root/'records/capture.txt').read_text()
    active = re.findall(r'capture index=\d+ time=([\d.]+) active=1 video_hash=(\w+)',text)
    early = {digest for timestamp,digest in active if float(timestamp)<result['launch_returned']}
    assert len(early)==2,early
    pictures = [zlib.decompress(bytes.fromhex(value)) for value in re.findall(r'frame index=\d+ data=(\w+)',text)]
    assert len(set(pictures))==2
    assert result['launch_exit']==0 and result['capture_exit']==0,result
    print('PASS capture began before launch and retained two distinct decoded clip frames before launch returned')
    print(json.dumps({key:round(value,6) if isinstance(value,float) else value for key,value in result.items()}))
