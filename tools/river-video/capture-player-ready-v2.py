#!/usr/bin/env python3
"""Future-session runner: one arm, strict ack, independent timeout corroboration.
Historical session runners remain unchanged. No device authorization is implied.
"""
from pathlib import Path
import json,subprocess,threading,time,importlib.util,re

_spec=importlib.util.spec_from_file_location('arm_bounds',Path(__file__).with_name('run-bounded-probe.py'))
_bounds=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_bounds)
ARM_ACK=b'lock_status=0 locked=0 home=0 player_frontmost=1\nplayer_capture_gate_armed=1\n'

def validate_arm_confirmation(output,pid,token):
 if type(pid) is not int or pid<=0 or not re.fullmatch(r'[0-9a-f]{16}',token):raise ValueError('Invalid current app identity')
 events=[json.loads(line) for line in output.decode('utf-8').splitlines()]
 if not events or any(type(e) is not dict or e.get('pid')!=pid or e.get('token')!=token for e in events):raise ValueError('Stale/mixed app evidence')
 def one(kind):
  matches=[i for i,e in enumerate(events) if e.get('event')==kind]
  if len(matches)!=1:raise ValueError('Missing/duplicate '+kind)
  return matches[0]
 launch,backend,ready,start=[one(k) for k in ['launch','backend','ready','play-start']]
 if not launch<backend<ready<start:raise ValueError('Invalid app event order')
 if events[backend].get('presentation')!='AVPlayerLayer' or events[backend].get('custom_decoder') is not False or events[ready].get('marker_written') is not True or events[start].get('pass')!=1:raise ValueError('Unqualified playback identity')
 samples=[e for e in events[start+1:] if e.get('event')=='sample' and e.get('pass')==1 and e.get('layer_ready') is True and e.get('rate')==1 and type(e.get('position')) in (int,float) and 0<e['position']<=4]
 if not samples or any(e.get('event') in ['error','failed','fatal'] for e in events):raise ValueError('No corroborating advancing sample')
 return {'pid':pid,'token':token,'play_start_confirmed':True,'advancing_layer_ready_sample':True}

def run_one_arm(command,confirmation_command,pid,token,folder,arm_budget=10,confirmation_budget=8):
 """One attempt, including ambiguity. A timeout never authorizes a second arm."""
 if type(pid) is not int or pid<=0 or type(token) is not str or not re.fullmatch(r'[0-9a-f]{16}',token):raise ValueError('Invalid current app identity')
 folder=Path(folder);attempt=folder/'arm-attempt.json'
 with attempt.open('x') as out:json.dump({'pid':pid,'token':token,'consumed_before_invocation':True},out)
 execution=_bounds.run_bounded(command,folder/'arm.txt',timeout=arm_budget,cap=1024)
 result={'execution':execution,'accepted':False,'duplicate_arm_permitted':False}
 try:
  if execution['output_cap_exceeded'] or (folder/'arm.txt').read_bytes()!=ARM_ACK:raise RuntimeError('Missing/excess/invalid exact arm acknowledgement')
  if execution['host_timeout']:
   if not confirmation_command:raise RuntimeError('Timed-out arm requires independent app evidence')
   evidence=_bounds.run_bounded(confirmation_command,folder/'arm-confirmation.txt',timeout=confirmation_budget,cap=65536)
   result['confirmation_execution']=evidence
   if evidence['host_timeout'] or evidence['output_cap_exceeded'] or evidence['exit_code']!=0:raise RuntimeError('Arm confirmation unavailable')
   result['confirmation']=validate_arm_confirmation((folder/'arm-confirmation.txt').read_bytes(),pid,token)
   result['acceptance']='exact_ack_and_current_app_play_start_sample_after_host_timeout'
  else:
   if execution['exit_code']!=0:raise RuntimeError('Arm command failed despite output')
   result['acceptance']='exact_ack_and_zero_exit'
  result['accepted']=True
  return result
 finally:
  (folder/'arm-result.json').write_text(json.dumps(result,indent=2))


def capture_player_ready(launch_command,ready_command,capture_command,arm_command,folder,startup_budget=30,readback_budget=8,capture_budget=20,before_arm=None,confirmation_command=None):
 folder=Path(folder)
 if (folder/'arm-attempt.json').exists():raise RuntimeError('Arm already consumed; no relaunch')
 folder.mkdir();timing={'launch_started':time.monotonic()};capture=None;reader=None;event=threading.Event()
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
  identity=before_arm() if before_arm else None
  if type(identity) is not dict or set(identity)!={'pid','token'}:raise RuntimeError('Fresh current app identity required before arm')
  arm=run_one_arm(arm_command,confirmation_command,identity['pid'],identity['token'],folder)
  timing['arm_result']=arm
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
