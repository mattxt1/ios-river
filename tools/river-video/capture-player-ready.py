#!/usr/bin/env python3
"""One app launch; wait for its ready marker, capture readback, then arm once."""
from pathlib import Path
import json,subprocess,threading,time

def capture_player_ready(launch_command,ready_command,capture_command,arm_command,folder,startup_budget=30,readback_budget=8,capture_budget=20,before_arm=None):
 folder=Path(folder);folder.mkdir();timing={'launch_started':time.monotonic()};capture=None;reader=None;event=threading.Event()
 launch_log=(folder/'launch.txt').open('wb');launch=subprocess.Popen(launch_command,stdin=subprocess.DEVNULL,stdout=launch_log,stderr=subprocess.STDOUT)
 def drain():
  with (folder/'capture.txt').open('wb') as output:
   for line in iter(capture.stdout.readline,b''):
    output.write(line)
    if line.startswith(b'capture index=') and b'video_hash=' in line:
     timing.setdefault('capture_ready',time.monotonic());event.set()
 try:
  end=timing['launch_started']+startup_budget
  with (folder/'ready.txt').open('wb') as output:
   while time.monotonic()<end:
    if launch.poll() not in (None,0):raise RuntimeError('App launch failed')
    ready=subprocess.run(ready_command,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,timeout=max(.1,min(4,end-time.monotonic())))
    if ready.returncode==0:timing['app_ready']=time.monotonic();break
    if ready.returncode!=1:raise RuntimeError('App ready transport failed')
    time.sleep(.1)
   else:raise TimeoutError('App startup deadline; capture/playback not started')
  capture=subprocess.Popen(capture_command,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
  reader=threading.Thread(target=drain,daemon=True);reader.start()
  if not event.wait(readback_budget) or capture.poll() is not None:raise TimeoutError('No live compositor readback; playback not armed')
  if before_arm:before_arm()
  with (folder/'arm.txt').open('wb') as output:
   result=subprocess.run(arm_command,stdin=subprocess.DEVNULL,stdout=output,stderr=subprocess.STDOUT,timeout=10)
  if result.returncode:raise RuntimeError('One-shot playback gate rejected')
  timing['playback_armed']=time.monotonic();timing['capture_exit']=capture.wait(timeout=capture_budget)
  reader.join(timeout=2)
  if reader.is_alive():raise RuntimeError('Capture output did not close')
  timing['launch_exit']=launch.wait(timeout=5)
  if timing['capture_exit'] or timing['launch_exit']:raise RuntimeError('Launch/capture did not complete normally')
  return timing
 finally:
  for process in [capture,launch]:
   if process and process.poll() is None:process.kill();process.wait(timeout=3)
  if reader:reader.join(timeout=2)
  if capture:capture.stdout.close()
  launch_log.close();(folder/'timing.json').write_text(json.dumps(timing,indent=2))
