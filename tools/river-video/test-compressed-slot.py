#!/usr/bin/env python3
"""Run full real guard offline with local SSH model + actual receiver reconstruction.
Identity/health/remote tools and native GPU probe are simulated; never uses SSH.
"""
from pathlib import Path
import argparse,hashlib,json,os,runpy,shlex,shutil,subprocess,sys,tempfile
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('output',type=Path);a=p.parse_args();w=a.work.resolve();a.output.mkdir(parents=True,exist_ok=True)
repo=w/'ios-river';guard=repo/'tools/river-video/candidate-nv12-slot.py';real_run=subprocess.run
host_receiver=w/'renderer-nv12-v1/receiver-host-tests/receiver-normal'
assert host_receiver.is_file()
results=[]
for scenario in ['success','receiver-corrupt-input','host-timeout','cleanup-failure']:
 with tempfile.TemporaryDirectory(prefix='slot-',dir=a.output) as directory:
  root=Path(directory).resolve();fw=root/'project/work';fr=fw/'ios-river';remote=root/'remote';remote.mkdir();tool=root/'tools';tool.mkdir()
  for rel in ['route-0367-slot.py','video-0370-manifest.json','renderer-nv12-v1/offscreen-probe/manifest.json','renderer-nv12-v1/artifacts/manifest.json','renderer-nv12-v1/receiver-v1/manifest.json','river-video-baseline-0358','player-layer-app-proof/river-player-control','river-video-display-contract']:
   dest=fw/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(w/rel,dest)
  for rel in ['tools/river-video/candidate-nv12-slot.py','tools/river-video/analyze-plane-import.py','phone-tools/river-video-compressed-receiver.c','phone-tools/river-video-plane-import.m','phone-tools/river-video-plane-pattern.h','phone-tools/river-video-plane-geometry.h','phone-tools/river-video-plane-json.h','mesa/candidates/river-video-nv12-v1.patch']:
   dest=fr/rel;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(repo/rel,dest)
  # The GPU program cannot run on host; model only its existing host-timeout result.
  (fr/'tools/river-video/run-bounded-probe.py').write_text("def run_bounded(command, output, **kwargs):\n output.write_bytes(b'')\n return {'exit_code':124,'host_timeout':True,'output_cap_exceeded':False}\n")
  lock=root/'ios-river-device-usability/work';lock.mkdir(parents=True)
  model=tool/'model.py'
  baseline=(w/'candidate-plane-0370-20261122T020022072634Z/baseline.txt').read_text()
  model.write_text('''#!/usr/bin/env python3
import sys,hashlib,os
from pathlib import Path
op=sys.argv[1];args=sys.argv[2:]
if op=='psx':
 if args[0]=='SpringBoard':print('26 1 501 0 SpringBoard')
 elif args[0]=='mediaserverd':print('28 1 501 0 mediaserverd')
elif op=='health':print(%r)
elif op=='wifi':print('interface=en0 state=4\\ninterface=en0 association_result=1')
elif op=='sha':
 path=Path(args[0])
 if str(path).endswith('/systemrenderer'):print('e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc 20074720')
 elif str(path).endswith('/launchd'):print('f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0 793864')
 else:print(hashlib.sha256(path.read_bytes()).hexdigest(),path.stat().st_size)
elif op=='put':
 path=Path(args[0]);assert not path.exists();path.write_bytes(sys.stdin.buffer.read());path.chmod(0o700)
elif op=='rm':
 if %r:sys.exit(1)
 Path(args[0]).unlink()
'''%(next(x for x in baseline.splitlines() if x.startswith('attempted=')),scenario=='cleanup-failure'))
  calls=[];receiver_ran=False
  def fake_run(command,*args,**kwargs):
   global receiver_ran
   if command[0]!='ssh':return real_run(command,*args,**kwargs)
   text=command[-1];calls.append(text);input_data=kwargs.get('input')
   # Narrow helper outputs preserve actual hashes of the staged signed helper files.
   if text.startswith('/private/var/tmp/') and ' status' in text:
    kwargs['stdout'].write(b'lock_status=0 locked=0 home=1 player_frontmost=0\n');return subprocess.CompletedProcess(command,0)
   if text.startswith('/private/var/tmp/') and text.endswith('-id'):
    kwargs['stdout'].write((w/'candidate-plane-0370-20261122T020022072634Z/identity.txt').read_bytes());return subprocess.CompletedProcess(command,0)
   if text.startswith('/private/var/tmp/') and text.endswith('-contract'):
    kwargs['stdout'].write(b'plane_dictionary=1 linear_number=1 linear_bytes=64 stride_absent=1 stride_default_bytes=64\n');return subprocess.CompletedProcess(command,0)
   receiver_call=text.startswith('/private/var/tmp/') and '-rx /private/var/tmp/' in text
   if receiver_call:
    receiver_ran=True
    if scenario=='host-timeout':
     (remote/'river-video-nv12-v1.dylib.rvz').write_bytes(b'owned partial')
     raise subprocess.TimeoutExpired(command,105)
    if scenario=='receiver-corrupt-input':
     changed=bytearray(input_data);changed[4]^=1;input_data=bytes(changed)
    text=str(host_receiver)+' '+text.split(' ',1)[1]
   text=text.replace('/private/var/tmp/',str(remote)+'/').replace('/usr/local/lib/sweetgl-p0340.dylib',str(remote/'systemrenderer')).replace('/System/Library/xpc/launchd.plist',str(remote/'launchd'))
   for path,op in [('/usr/local/bin/psx','psx'),('/usr/local/bin/river-file-sha339','sha'),('/usr/local/bin/river-adsp-status','health'),('/usr/local/bin/river-wifi-state','wifi'),('/usr/local/bin/rput','put'),('/usr/local/bin/fops rm','rm')]:text=text.replace(path,shlex.quote(sys.executable)+' '+shlex.quote(str(model))+' '+op)
   return real_run(['/bin/sh','-c',text],stdout=kwargs.get('stdout'),stderr=kwargs.get('stderr'),timeout=kwargs.get('timeout'),**({'input':input_data} if input_data is not None else {'stdin':subprocess.DEVNULL}))
  original_argv=sys.argv;subprocess.run=fake_run
  sys.argv=[str(fr/'tools/river-video/candidate-nv12-slot.py'),'--execute','--transport','wifi','--slot-token','host-offline-test-token','--boot-record',str(w/'boot-0370-20261121T235823824378Z/boot-record.json')]
  error=None
  try:runpy.run_path(sys.argv[0],run_name='__main__')
  except (AssertionError,subprocess.TimeoutExpired) as e:error=type(e).__name__
  finally:sys.argv=original_argv;subprocess.run=real_run
  evidence=next(fw.glob('candidate-plane-0370-*'));summary=json.loads((evidence/'recovery-summary.json').read_text());assert receiver_ran
  assert not any('/usr/local/bin/rput /private/var/tmp/river-video-nv12-v1.dylib' in x for x in calls),'whole renderer rput'
  assert summary['reservation_retained']==(scenario!='success')
  assert (lock/'milestone-device-owner/owner').exists()==(scenario!='success')
  if scenario=='success':
   assert error is None and not list(remote.iterdir()) and summary['probe_invoked']
   assert (evidence/'compressed-renderer-hash.txt').read_text().split()==['68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715','20091616']
  elif scenario=='cleanup-failure':assert summary['probe_invoked'] and list(remote.iterdir())
  else:assert not summary['probe_invoked'] and summary['transfer_uncertain'] and list(remote.iterdir())
  assert (evidence/'post-cleanup-installed-hashes.txt').exists() and (evidence/'post-cleanup-health.txt').exists()
  results.append({'case':scenario,'passed':True,'probe_simulated':True,'actual_receiver':scenario!='host-timeout','guard_exit_exception':error})
report={'guard_sha256':hashlib.sha256(guard.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cases':results,'device_access':False,'scope':'Full guard with modeled identity/services/native probe; actual receiver and artifact hash/reconstruction/cleanup'}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print('4 full offline guard paths passed; no device access')
