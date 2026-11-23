#!/usr/bin/env python3
"""Full phase guard offline. Real receiver/access, modeled boot/services/app/UUID."""
from pathlib import Path
import argparse,hashlib,json,os,runpy,shlex,shutil,subprocess,sys,tempfile,time
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('output',type=Path);p.add_argument('--fault',choices=['none','loaded-identity','access-failure','lease-expired','rollback-identity','retained-hash','file-changed','expired-before-arm'],default='none');a=p.parse_args();w=a.work.resolve();a.output.mkdir(parents=True,exist_ok=True);repo=w/'ios-river';real_run=subprocess.run
with tempfile.TemporaryDirectory(prefix='integration-',dir=a.output) as directory:
 root=Path(directory).resolve();fw=root/'project/work';fr=fw/'ios-river';fp=fw/'renderer-nv12-v1/onscreen-v2/continuation-v1';remote=root/'remote';remote.mkdir();model=root/'model.py';lock=root/'ios-river-device-usability/work';lock.mkdir(parents=True)
 parent=w/'renderer-nv12-v1/onscreen-v2';actual=parent/'continuation-v1';ready=json.loads((actual/'draft-manifest.json').read_text());ready['qualification_complete']=True
 fp.mkdir(parents=True);guard=fr/'tools/river-video/video-continuation.py';guard.parent.mkdir(parents=True)
 for name in ['video-continuation.py','compositor-slot640.py']:shutil.copyfile(repo/'tools/river-video'/name,guard.with_name(name))
 shutil.copyfile(w/'route-0367-slot.py',fw/'route-0367-slot.py')
 ready['guard_sha256']=hashlib.sha256(guard.read_bytes()).hexdigest()
 for file,entry in ready['files'].items():entry['sha256']=hashlib.sha256(Path(file).read_bytes()).hexdigest();entry['bytes']=Path(file).stat().st_size
 (fp/'ready-manifest.json').write_text(json.dumps(ready));local_by_hash={record['sha256']:Path(path) for path,record in ready['files'].items()}
 for item in ready['inherited_stage']['paths']:
  target=remote/Path(item['path']).name;shutil.copyfile(local_by_hash[item['sha256']],target);target.chmod(0o755 if item['path']==ready['image']['renderer_path'] else 0o700)
 if a.fault=='retained-hash':
  target=remote/Path(ready['inherited_stage']['archive']).name;data=target.read_bytes();target.write_bytes(bytes([data[0]^1])+data[1:])
 if a.fault=='access-failure':
  target=remote/Path(ready['image']['renderer_path']).name;data=target.read_bytes();target.write_bytes(bytes([data[0]^1])+data[1:])
 (lock/'milestone-device-owner').mkdir();(lock/'milestone-device-owner/owner').write_text('River video milestone\n')
 image=ready['image'];app=ready['app'];backend={'mode':'fastboot','boot_seconds':0};calls=[]
 model.write_text('''import sys,hashlib,json,tarfile
from pathlib import Path
op=sys.argv[1];args=sys.argv[2:];root=Path(%r);state=root/'process.json'
p=json.loads(state.read_text()) if state.exists() else {'app':False,'live':False}
if op=='psx':
 if args[0] in ['backboardd','SpringBoard','mediaserverd']:print({'backboardd':61,'SpringBoard':26,'mediaserverd':28}[args[0]],1,501,0,args[0])
 elif args[0]=='RiverPlayer' and p['live']:print('999 1 501 0 RiverPlayer')
 elif args[0]=='-k' and args[1]=='RiverPlayer':p['live']=False
elif op=='health':print('attempted=1 enabled=1 worker=1 blocked=0 error=0')
elif op=='wifi':print('interface=en0 state=4\\ninterface=en0 association_result=1')
elif op=='sha':
 path=Path(args[0])
 if str(path).endswith('/systemrenderer'):print('e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc 20074720')
 elif str(path).endswith('/launchd'):print('f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0 793864')
 else:print(hashlib.sha256(path.read_bytes()).hexdigest(),path.stat().st_size)
elif op=='put':path=Path(args[0]);assert not path.exists();path.write_bytes(sys.stdin.buffer.read());path.chmod(int(args[1],8))
elif op=='rm':Path(args[0]).unlink()
elif op=='install':
 dest=root/'apps';dest.mkdir(exist_ok=True)
 with tarfile.open(fileobj=sys.stdin.buffer,mode='r|') as t:
  for m in t:
   target=dest/m.name
   if m.isdir():target.mkdir(parents=True,exist_ok=True)
   else:target.write_bytes(t.extractfile(m).read());target.chmod(m.mode)
 p['app']=True
state.write_text(json.dumps(p))
'''%str(root))
 capture=guard.with_name('capture-player-ready.py');capture.write_text('''import json,time
from pathlib import Path
def capture_player_ready(launch,ready,sampler,arm,folder,**kwargs):
 root=Path(%r);(root/'process.json').write_text(json.dumps({'app':True,'live':True}));Path(folder).mkdir()
 old=time.time
 try:
  if %r=='expired-before-arm':time.time=lambda:old()+130
  kwargs['before_arm']()
 finally:time.time=old
 (root/'armed.json').write_text('once')
 return {'mode':'simulated app/panel; not physical proof'}
'''%(str(root),a.fault))
 bounded=guard.with_name('run-bounded-probe.py');bounded.write_text('''import os,subprocess
from pathlib import Path
def run_bounded(command,output,**kwargs):
 words=command[-1].split();mode=words[-1]
 if mode in ['verify','identity']:
  run=subprocess.run([%r,mode],env=dict(os.environ,ACCESS_TEST_PATH=%r),capture_output=True,timeout=35)
  output.write_bytes(run.stdout);return {'exit_code':run.returncode,'host_timeout':False,'output_cap_exceeded':len(run.stdout)>1024}
 pid=words[-2];lines=[f'compositor_identity_begin version=diag1 pid={pid} mode={mode}',*[f'compositor_identity_checkpoint stage={stage}' for stage in ['process_snapshot','task_port','task_info','dyld_header','image_paths']]]
 bad=(%r=='loaded-identity' and mode=='candidate') or (%r=='rollback-identity' and mode=='rollback')
 if bad:lines.append('compositor_identity_indeterminate stage=image_exclusion_counts code=0 images=570 proc_bytes=648 remaining=200000')
 else:
  counts='candidate_loaded=1 baseline_loaded=0' if mode=='candidate' else 'candidate_loaded=0 baseline_loaded=1'
  lines.append(f'compositor_identity_ok process=backboardd mode={mode} {counts} uuid_verified=1')
 output.write_text('\\n'.join(lines)+'\\n');return {'exit_code':21 if bad else 0,'host_timeout':False,'output_cap_exceeded':False}
'''%(str(actual/'access25-host'),str(remote/Path(ready['image']['renderer_path']).name),a.fault,a.fault))

 def fake_run(command,*args,**kwargs):
  if command[0]=='/opt/homebrew/bin/fastboot':
   if command[1:] == ['devices','-l']:out='ZY226HM8QB fastboot product:river\n'
   elif 'getvar' in command:out='product: river\n'
   else:
    assert 'boot' in command and 'flash' not in command
    backend['mode']='candidate' if command[-1]==image['image'] else 'rollback';backend['boot_seconds']=int(time.time());out='OKAY\n'
   kwargs['stdout'].write(out.encode());return subprocess.CompletedProcess(command,0)
  if command[0]!='ssh':return real_run(command,*args,**kwargs)
  text=command[-1];calls.append(text);state=json.loads((fp/'device-state.json').read_text());data=kwargs.get('input')
  def result(out='',rc=0):kwargs['stdout'].write(out.encode());return subprocess.CompletedProcess(command,rc)
  if text==state.get('identity'):
   fixture=(w/'candidate-plane-0370-20261122T021327861735Z/identity.txt').read_text();lines=[]
   for line in fixture.splitlines():
    if line.startswith('boot_arguments='):line='boot_arguments='+image['boot_arguments' if backend['mode']=='candidate' else 'old_boot_arguments']
    if line.startswith('boot_seconds='):line='boot_seconds='+str(backend['boot_seconds'])
    lines.append(line)
   return result('\n'.join(lines)+'\n')
  if text==state.get('contract'):return result('plane_dictionary=1 linear_number=1 linear_bytes=64 stride_absent=1 stride_default_bytes=64\n')
  if state.get('loaded') and text.startswith(state['loaded']+' '):
   return result('loaded identity verified\n',0 if text.endswith(backend['mode']) and not (a.fault=='loaded-identity' and backend['mode']=='candidate') else 21)
  if state.get('home') and text.startswith(state['home']+' '):
   mode=text.split()[-1];proc=json.loads((root/'process.json').read_text()) if (root/'process.json').exists() else {'app':False,'live':False}
   if mode=='status':return result('locked=0 home=1\n')
   if mode=='preflight':return result('',int(proc['app']))
   if mode=='log':return result(json.dumps({'token':app['token'],'event':'launch','pid':999})+'\n')
   if mode=='cleanup':
    assert not proc['live'];shutil.rmtree(root/'apps');(root/'process.json').write_text(json.dumps({'app':False,'live':False}));return result('cleaned\n')
  if state.get('rx') and text.startswith(state['rx']+' '):
   if a.fault=='corrupt-receive':data=bytes([data[0]^1])+data[1:]
   text=str(w/'renderer-nv12-v1/receiver-host-tests/receiver-normal')+' '+text.split(' ',1)[1]
  env=None
  if state.get('access') and text.startswith(state['access']+' '):
   text=str(w/'renderer-nv12-v1/onscreen-v1/host-tests/access-host')+' '+text.split(' ',1)[1];env=dict(os.environ,ACCESS_TEST_PATH=str(remote/'river-video-nv12-v1.dylib'))
  assert not text.startswith('/private/var/tmp/'),'Unmodeled native helper execution refused'
  text=text.replace('/private/var/tmp/',str(remote)+'/').replace('/usr/local/lib/sweetgl-p0340.dylib',str(remote/'systemrenderer')).replace('/System/Library/xpc/launchd.plist',str(remote/'launchd')).replace('/Applications/',str(root/'apps')+'/')
  for path,op in [('/usr/local/bin/psx','psx'),('/usr/local/bin/river-file-sha339','sha'),('/usr/local/bin/river-adsp-status','health'),('/usr/local/bin/river-wifi-state','wifi'),('/usr/local/bin/rput','put'),('/usr/local/bin/fops rm','rm'),('/usr/local/bin/appinstall --install','install')]:text=text.replace(path,shlex.quote(sys.executable)+' '+shlex.quote(str(model))+' '+op)
  return real_run(['/bin/sh','-c',text],stdout=kwargs.get('stdout'),stderr=kwargs.get('stderr'),timeout=kwargs.get('timeout'),env=env,**({'input':data} if data is not None else {'stdin':subprocess.DEVNULL}))
 all_phases=['boot-candidate','verify-candidate','playback','boot-rollback','verify-rollback','restore-cleanup']
 phases=all_phases if a.fault=='none' else all_phases[:{'loaded-identity':2,'access-failure':2,'lease-expired':3,'rollback-identity':5,'retained-hash':2,'file-changed':3,'expired-before-arm':3}[a.fault]];results=[]

 for index,phase in enumerate(phases):
  current=json.loads((fp/'device-state.json').read_text()) if (fp/'device-state.json').exists() else {};ready_hash=hashlib.sha256((fp/'ready-manifest.json').read_bytes()).hexdigest();issued=time.time()
  if a.fault=='file-changed' and phase=='playback':
   target=remote/Path(ready['image']['renderer_path']).name;target.write_bytes(target.read_bytes())
  if a.fault=='lease-expired' and phase=='playback':
   current['access_receipt']['expires_at']=issued-1;(fp/'device-state.json').write_text(json.dumps(current))
  common={'schema':1,'session_nonce':ready['session_nonce'],'ready_manifest_sha256':ready_hash,'operator_chat_id':'01a1fb1a-1451-7d41-880b-86d5de6b4bae','operator_ready':True,'issued_at_epoch':issued,'expires_epoch':issued+120,'candidate_image_sha256':image['image_sha256']}
  panel=fp/'panel.json';panel.write_text(json.dumps(dict(common,playback_nonce=ready['playback_nonce'],app_token=app['token'],candidate_boot_record_sha256=current.get('candidate_boot_record_sha256','not-yet-booted'),panel_observer_ready=True,fit_confirmed=True,touch_confirmed=True,left_edge_confirmed=True,right_edge_confirmed=True)))
  operator=fp/'operator.json';operator.write_text(json.dumps(dict(common,phase=phase,rollback_image_sha256=image['rollback_sha256'])))
  argv=[str(guard),'--execute','--phase',phase,'--authorization-token','offline-continuation-'+str(index),'--continuation-nonce',ready['session_nonce'],'--manifest-sha256',ready_hash,'--operator-record',str(operator),'--bootloader-confirmed','--panel-record',str(panel)]

  old=sys.argv;subprocess.run=fake_run;sys.argv=argv
  failed=False
  try:runpy.run_path(str(guard),run_name='__main__')
  except AssertionError:
   assert a.fault!='none' and phase==phases[-1];failed=True
  finally:sys.argv=old;subprocess.run=real_run
  state=json.loads((fp/'device-state.json').read_text());assert (lock/'milestone-device-owner/owner').exists()==(phase!='restore-cleanup')
  assert failed==(a.fault!='none' and phase==phases[-1])
  results.append({'phase':phase,'passed':True,'expected_failure':failed})
 if a.fault=='none':assert state['playback_attempted'] and state['restore-cleanup'] and state['rollback_identity_verified'] and not list(remote.iterdir())
 else:
  assert list(remote.iterdir()) and (lock/'milestone-device-owner/owner').exists() and not state.get('restore-cleanup')
  if a.fault in ['loaded-identity','access-failure','lease-expired','retained-hash','file-changed','expired-before-arm']:assert not (root/'armed.json').exists()
  if a.fault=='rollback-identity':assert not state.get('rollback_identity_verified') and state.get('boot-rollback')
 assert state.get('candidate_boot_record_sha256')!=json.loads((parent/'device-state.json').read_text())['candidate_boot_record_sha256']
 assert all('-a25 ' in x for x in calls if '/usr/local/bin/rput ' in x),'Inherited staging replayed'
report={'fault':a.fault,'passed':True,'guard_sha256':hashlib.sha256((repo/'tools/river-video/video-continuation.py').read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'phases':results,'retained_stage_reused_no_receiver_replay':True,'actual_access_hash_and_metadata':True,'boot_services_dyld_and_app_are_modeled':True,'physical_panel_not_tested':True,'device_access':False}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print('Full guard rehearsal passed:',a.fault,'; no device access')
