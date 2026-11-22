#!/usr/bin/env python3
"""Offline by default. Each mutating phase needs a NEW main-coordinated authorization.
Reservation remains held across staged library, candidate boot, test and rollback.
"""
from pathlib import Path
from datetime import datetime,timezone
import argparse,ast,hashlib,importlib.util,json,os,re,subprocess,time
os.umask(0o077);w=Path(__file__).resolve().parents[3];repo=w/'ios-river';package=w/'renderer-nv12-v1/onscreen-v1'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def validate_panel(state,panel,now=None):
 now=time.time() if now is None else now
 assert panel and panel.get('fit_touch_confirmed') is True and panel.get('panel_observer_ready') is True
 assert panel.get('app_token')==state['app_token'] and panel.get('candidate_image_sha256')==state['candidate_image_sha256']
 assert now<panel.get('expires_epoch',0)<now+180,'Panel coordination expired/too broad'
def gate_phase(state,phase,panel=None,now=None):
 requirements={'boot-candidate':'staged','verify-candidate':'boot-candidate','playback':'verify-candidate','verify-rollback':'boot-rollback','restore-cleanup':'verify-rollback'}
 if phase in requirements:assert state.get(requirements[phase]),'Required earlier phase missing'
 if phase in ['boot-candidate','boot-rollback']:assert not state.get(phase),'Boot phase already consumed'
 if phase=='playback':
  assert not state.get('playback_consumed'),'Playback already consumed'
  validate_panel(state,panel,now)
 if phase=='boot-rollback':assert state.get('staged'),'No staged integration'
 if phase=='restore-cleanup':assert state.get('rollback_identity_verified'),'Rollback loaded identity missing'

def main():
 p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--phase',choices=['verify','stage','boot-candidate','verify-candidate','playback','boot-rollback','verify-rollback','restore-cleanup'],default='verify');p.add_argument('--authorization-token');p.add_argument('--boot-record',type=Path);p.add_argument('--panel-record',type=Path);p.add_argument('--bootloader-confirmed',action='store_true');a=p.parse_args()
 m=json.loads((package/'ready-manifest.json').read_text());image=json.loads((package/'manifest.json').read_text());app=json.loads((package/'player/manifest.json').read_text());rx=json.loads((w/'renderer-nv12-v1/receiver-v1/manifest.json').read_text())
 for path,record in m['files'].items():assert sha(path)==record['sha256'] and Path(path).stat().st_size==record['bytes'],path
 assert image['rollback_sha256']=='6654635aedfcee57fb0251ff41c03554c0e622d805dd5fc7fba8fae54725d787' and image['cmdline_bytes']==607 and image['image_bytes']<38000000
 assert image['renderer_sha256']=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
 assert sha(image['image'])==image['image_sha256'] and sha(image['rollback_image'])==image['rollback_sha256']
 assert sha(__file__)==m['guard_sha256'];assert rx['native_deadline_seconds']==90 and rx['host_deadline_seconds']==105
 for item in m['signed_paths']:subprocess.run(['codesign','--verify','--strict',item],check=True)
 print('Exact compositor image/0370 rollback, unchanged candidate, signed app/helpers and phase guard verified offline.',flush=True)
 if not a.execute:return
 assert a.phase!='verify' and a.authorization_token and re.fullmatch(r'[A-Za-z0-9_-]{12,80}',a.authorization_token)
 reservation=w.parents[1]/'ios-river-device-usability/work/milestone-device-owner';owner=reservation/'owner';statefile=package/'device-state.json'
 if a.phase=='stage':
  assert not statefile.exists(),'Integration already attempted; no retry'
  reservation.mkdir(mode=0o700);owner.write_text('River video milestone\n');state={'app_token':app['token'],'candidate_image_sha256':image['image_sha256'],'paths':[],'tag':'rvc'+datetime.now(timezone.utc).strftime('%H%M%S')}
 else:
  assert owner.read_text().strip()=='River video milestone';state=json.loads(statefile.read_text())
 panel=json.loads(a.panel_record.read_text()) if a.panel_record else None
 gate_phase(state,a.phase,panel)
 marker=package/('authorization-'+a.authorization_token+'.json')
 with marker.open('x') as f:json.dump({'phase':a.phase,'consumed':True},f)
 r=package/datetime.now(timezone.utc).strftime('evidence-%Y%m%dT%H%M%S%fZ');r.mkdir();state['last_evidence']=str(r);statefile.write_text(json.dumps(state,indent=2))
 tree=ast.parse((w/'route-0367-slot.py').read_text());ssh=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ssh' for t in n.targets));ssh[-1]='root@192.168.1.232'
 def run(command,name,data=None,timeout=20):
  assert owner.read_text().strip()=='River video milestone'
  with (r/(name+'.txt')).open('xb') as f:rc=subprocess.run([*ssh,command],stdout=f,stderr=subprocess.STDOUT,timeout=timeout,**({'input':data} if data is not None else {'stdin':subprocess.DEVNULL})).returncode
  assert rc==0,(name,rc)
  return (r/(name+'.txt')).read_text()
 def originals(label):
  text=run('/usr/local/bin/river-file-sha339 /usr/local/lib/sweetgl-p0340.dylib; /usr/local/bin/river-file-sha339 /System/Library/xpc/launchd.plist',label).splitlines()
  assert len(text)==2 and text[0].split()[0]=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc' and text[1].split()[0]=='f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0'
 def health(label):
  text=run('/usr/local/bin/psx backboardd; /usr/local/bin/psx SpringBoard; /usr/local/bin/psx mediaserverd; /usr/local/bin/river-adsp-status --ios-status; /usr/local/bin/river-wifi-state',label)
  assert 'enabled=1 worker=1 blocked=0 error=0' in text and 'state=4' in text and 'association_result=1' in text
  return {name:next(x.split()[0] for x in text.splitlines() if x.endswith(name)) for name in ['backboardd','SpringBoard','mediaserverd']}
 def home(label):assert 'locked=0 home=1' in run(state['home']+' status',label,timeout=10)
 def absence(paths):return 'set -e\n'+'\n'.join(f'test ! -e {q} && test ! -L {q}' for path in paths for q in [path,path+'.rput',path+'.rvz'])
 def stage(path,key,mode='0700'):
  data=path.read_bytes();digest=sha(path);remote='/private/var/tmp/'+state['tag']+'-'+key
  run(absence([remote]),'absent-'+key)
  assert not run('/usr/local/bin/psx rput','writer-before-'+key).strip()
  state['paths'].append({'path':remote,'sha256':digest,'bytes':len(data)});statefile.write_text(json.dumps(state,indent=2))
  run(f'/usr/local/bin/rput {remote} {mode} && set -- $(/usr/local/bin/river-file-sha339 {remote}); test "${{1:-none}}" = {digest} && test "${{2:-none}}" = {len(data)} && test ! -e {remote}.rput && test ! -L {remote}.rput','stage-'+key,data,30)
  assert not run('/usr/local/bin/psx rput','writer-after-'+key).strip()
  state[key]=remote;statefile.write_text(json.dumps(state,indent=2));return remote
 def verify_boot(mode,record):
  boot=json.loads(record.read_text());expected=image['image_sha256'] if mode=='candidate' else image['rollback_sha256']
  assert boot['accepted'] and boot['image_sha256']==expected
  text=run(state['identity'],'runtime-'+mode);actual=next(x.split('=',1)[1] for x in text.splitlines() if x.startswith('boot_arguments='));assert actual==(image['boot_arguments'] if mode=='candidate' else image['old_boot_arguments'])
  seconds=int(re.search(r'boot_seconds=(\d+)',text)[1]);assert boot['started']-10<=seconds<=boot['acceptedAt']+120
  current=health('health-'+mode);originals('originals-'+mode);home('home-'+mode)
  run(state['loaded']+' '+current['backboardd']+' '+mode,'loaded-'+mode,timeout=8)
  run(state['contract'],'contract-'+mode,timeout=8)
  if mode=='candidate':run(state['access']+' verify','access-candidate',timeout=8)
  return current
 try:
  if a.phase=='stage':
   assert a.boot_record is not None
   state['initial_services']=health('baseline');originals('initial-originals')
   stage(w/'river-video-baseline-0358','identity');stage(package/'player/river-player-control','home')
   # Current0370 identity before candidate bytes or app staging.
   boot=json.loads(a.boot_record.read_text());assert boot['accepted'] and boot['image_sha256']==image['rollback_sha256']
   text=run(state['identity'],'initial-identity');assert image['old_boot_arguments']==next(x.split('=',1)[1] for x in text.splitlines() if x.startswith('boot_arguments='))
   seconds=int(re.search(r'boot_seconds=(\d+)',text)[1]);assert boot['started']-10<=seconds<=boot['acceptedAt']+120;home('initial-home')
   stage(w/'river-video-display-contract','contract');run(state['contract'],'initial-contract',timeout=8)
   stage(Path(rx['path']),'rx');stage(package/'river-video-candidate-access','access');stage(package/'river-video-compositor-identity','loaded')
   dest=image['renderer_path'];run(absence([dest]),'absent-renderer');assert not run('/usr/local/bin/psx rput; /usr/local/bin/psx '+state['tag'],'before-receive').strip()
   state['paths'].append({'path':dest,'sha256':image['renderer_sha256'],'bytes':20091616});statefile.write_text(json.dumps(state,indent=2))
   text=run(state['rx']+' '+dest,'receive',Path(rx['compressed_path']).read_bytes(),105)
   assert text.strip()=='receiver_ok input_bytes=4370433 output_bytes=20091616 sha256='+image['renderer_sha256']
   assert run('/usr/local/bin/river-file-sha339 '+dest,'reconstructed').split()==[image['renderer_sha256'],'20091616']
   assert not run('/usr/local/bin/psx rput; /usr/local/bin/psx '+state['tag'],'after-receive').strip()
   run(state['access']+' prepare','grant-mobile-read',timeout=8);run(state['access']+' verify','verify-mobile-read',timeout=8)
   stage(package/'player/RiverPlayer.tar','archive','0600');stage(w/'river-video-sampler','sampler')
   home('staging-returned-home');originals('stage-originals');assert health('stage-post')==state['initial_services'];state['staged']=True
  elif a.phase in ['boot-candidate','boot-rollback']:
   assert a.bootloader_confirmed,'Separate main-coordinated bootloader readiness required'
   selected=image['image'] if a.phase=='boot-candidate' else image['rollback_image'];expected=image['image_sha256'] if a.phase=='boot-candidate' else image['rollback_sha256']
   def fast(name,words,timeout):
    assert owner.read_text().strip()=='River video milestone'
    with (r/(name+'.txt')).open('xb') as f:subprocess.run(['/opt/homebrew/bin/fastboot',*words],stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=timeout,check=True)
    return (r/(name+'.txt')).read_text()
   serial='ZY226HM8QB';assert any(x.split()[:2]==[serial,'fastboot'] for x in fast('devices',['devices','-l'],7).splitlines());assert re.search(r'(?m)^\s*(?:\(bootloader\)\s*)?product:\s*river\s*$',fast('product',['-s',serial,'getvar','product'],7))
   record={'image':selected,'image_sha256':expected,'started':time.time(),'accepted':False};(r/'boot-record.json').write_text(json.dumps(record,indent=2));fast('boot',['-s',serial,'boot',selected],48);record.update(accepted=True,acceptedAt=time.time());(r/'boot-record.json').write_text(json.dumps(record,indent=2));state[a.phase]=str(r/'boot-record.json')
  elif a.phase in ['verify-candidate','verify-rollback']:
   mode='candidate' if a.phase=='verify-candidate' else 'rollback';record=Path(state['boot-'+mode]);verify_boot(mode,record);state[a.phase]=True
   if mode=='rollback':state['rollback_identity_verified']=True
  elif a.phase=='playback':
   baseline=verify_boot('candidate',Path(state['boot-candidate']));run(state['home']+' preflight','app-preflight',timeout=10);assert not run('/usr/local/bin/psx RiverPlayer','app-process-before').strip()
   run('/usr/local/bin/appinstall --install < '+state['archive'],'install-app',timeout=30);state['app_owned']=True;statefile.write_text(json.dumps(state,indent=2))
   fields=run('/usr/local/bin/river-file-sha339 /Applications/RiverPlayer.app/RiverPlayer; /usr/local/bin/river-file-sha339 /Applications/RiverPlayer.app/clip.mp4','installed-app').splitlines();assert len(fields)==2 and fields[0].split()[0]==app['executable_sha256'] and fields[1].split()[0]==app['clip_sha256']
   assert health('before-playback')==baseline;state['playback_consumed']=True;statefile.write_text(json.dumps(state,indent=2))
   spec=importlib.util.spec_from_file_location('player_capture',repo/'tools/river-video/capture-player-ready.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
   try:module.capture_player_ready([*ssh,'/usr/local/bin/applaunch org.codex.river.player'],[*ssh,state['home']+' ready'],[*ssh,state['sampler']],[*ssh,state['home']+' arm'],r/'capture',before_arm=lambda:validate_panel(state,panel))
   finally:
    text=run(state['home']+' log','app-log',timeout=10);events=[]
    for line in text.splitlines():
     try:events.append(json.loads(line))
     except ValueError:pass
    launches=[e for e in events if e.get('event')=='launch' and e.get('token')==app['token']];assert len(launches)==1
    processes=run('/usr/local/bin/psx RiverPlayer','owned-app-processes').splitlines()
    if processes:
     assert len(processes)==1 and processes[0].split()[0]==str(launches[0]['pid']) and processes[0].endswith('RiverPlayer')
     run('/usr/local/bin/psx -k RiverPlayer','stop-owned-app')
    assert not run('/usr/local/bin/psx RiverPlayer','owned-app-gone').strip();run(state['home']+' cleanup','cleanup-app',timeout=12);home('playback-home');originals('playback-originals');assert health('playback-post')==baseline;state['app_owned']=False
   state['playback']=True;state['visible_success']='pending main panel observation; CPU IOSurface capture diagnostic only'
  elif a.phase=='restore-cleanup':
   baseline=verify_boot('rollback',Path(state['boot-rollback']));assert not state.get('app_owned'),'Owned app recovery required'
   run(state['home']+' preflight','rollback-no-app-or-gates',timeout=10)
   for i,item in enumerate(state['paths']):
    path=item['path'];assert run('/usr/local/bin/river-file-sha339 '+path,'owned-'+str(i)).split()==[item['sha256'],str(item['bytes'])]
   assert not run('/usr/local/bin/psx rput; /usr/local/bin/psx '+state['tag']+'; /usr/local/bin/psx RiverPlayer','quiet-cleanup').strip()
   command='set -e\n'+'\n'.join(f'test ! -L {x["path"]} && test ! -e {x["path"]}.rput && test ! -L {x["path"]}.rput && test ! -e {x["path"]}.rvz && test ! -L {x["path"]}.rvz && /usr/local/bin/fops rm {x["path"]}' for x in state['paths']);run(command,'remove-exact-owned')
   paths=[x['path'] for x in state['paths']];run(absence(paths),'absence-first');time.sleep(2);run(absence(paths),'absence-second');originals('restored-originals');assert health('restored-health')==baseline
   state['restore-cleanup']=True;owner.unlink();reservation.rmdir();print('Exact0370 rollback, loaded baseline, original hashes/Home/health and stable owned absence verified; released.',flush=True)
  statefile.write_text(json.dumps(state,indent=2))
  if a.phase!='restore-cleanup':print('Phase complete; reservation retained for separately authorized next phase.',flush=True)
 except BaseException as error:
  state['last_error']=type(error).__name__+': '+str(error);statefile.write_text(json.dumps(state,indent=2))
  # Failures never auto-boot, retry, delete staging or release. Attempt independent
  # bounded read-only evidence unless the device is in the bootloader phase.
  if a.phase not in ['boot-candidate','boot-rollback']:
   for name,action in [('failure-originals',lambda:originals('failure-originals')),('failure-health',lambda:health('failure-health')),('failure-home',lambda:home('failure-home'))]:
    try:action()
    except Exception:pass
  raise
if __name__=='__main__':main()
