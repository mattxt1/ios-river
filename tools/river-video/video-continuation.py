#!/usr/bin/env python3
"""Fresh one-attempt continuation. Never resets or imports completed parent gates."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,ast,hashlib,importlib.util,json,re,subprocess,time
w=Path(__file__).resolve().parents[3];repo=w/'ios-river';package=w/'renderer-nv12-v1/onscreen-v2/continuation-v1';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
g=module('base_video_gates',Path(__file__).with_name('compositor-slot640.py'))
def identity_record(line,prefix):
 fields=line.split();assert fields and fields[0]==prefix;values={}
 for field in fields[1:]:
  key,value=field.split('=',1);assert key not in values;values[key]=int(value,8 if key=='mode' else 10)
 assert set(values)=={'dev','ino','uid','mode','links','bytes','mtime_s','mtime_ns','ctime_s','ctime_ns'}
 assert values['uid']==0 and values['mode']==0o755 and values['links']==1 and values['bytes']==20091616
 assert values['dev']>=0 and values['ino']>0 and all(0<=values[x]<1000000000 for x in ['mtime_ns','ctime_ns'])
 return values
def valid_execution(execution):assert execution['exit_code']==0 and type(execution['exit_code']) is int and execution['host_timeout'] is False and execution['output_cap_exceeded'] is False
def access_output(output,execution,full):
 valid_execution(execution);assert len(output)<=1024;lines=output.decode('ascii').splitlines()
 if not full:assert len(lines)==1;return identity_record(lines[0],'candidate_identity_only')
 assert len(lines)==4 and lines[0]=='candidate_access_begin native_seconds=25 bytes_limit=20091616'
 record=identity_record(lines[1],'candidate_access_identity');match=re.fullmatch(r'candidate_access_hash_ok bytes=20091616 elapsed_ms=([0-9]+)',lines[2]);assert match and int(match[1])<25000
 assert lines[3]=='candidate_access_ok mode=0755 owner=root bytes=20091616 sha256=68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
 return record
def lease(state,receipt,now=None):
 now=time.time() if now is None else now
 for key in ['session_nonce','ready_manifest_sha256','candidate_boot_record_sha256']:assert receipt[key]==state[key]
 assert type(receipt['completed_at']) in (int,float) and type(receipt['expires_at']) in (int,float)
 assert receipt['completed_at']<=now<receipt['expires_at'] and 0<receipt['expires_at']-receipt['completed_at']<=300
 assert receipt['services']==state['candidate_services'] and receipt['full_hash_verified'] is True
 g.validate_proof(state,'candidate')
def phase_gate(state,phase,panel=None,now=None):
 g.gate_phase(state,phase,panel,now)
 if phase=='boot-candidate':assert not state.get('boot-rollback-attempted') and not state.get('boot-rollback'),'Return already attempted'
 if phase in ['verify-candidate','playback']:assert not state.get('boot-rollback-attempted'),'Return makes candidate proof stale'
 if phase=='verify-candidate':assert not state.get('verify-candidate') and not state.get('access_attempted'),'Completed/consumed full gate cannot replay'
def main():
 p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--phase',choices=['verify','boot-candidate','verify-candidate','playback','boot-rollback','verify-rollback','restore-cleanup'],default='verify');p.add_argument('--continuation-nonce');p.add_argument('--manifest-sha256');p.add_argument('--authorization-token');p.add_argument('--operator-record',type=Path);p.add_argument('--panel-record',type=Path);p.add_argument('--bootloader-confirmed',action='store_true');a=p.parse_args()
 m=json.loads((package/'ready-manifest.json').read_text());assert m['qualification_complete'] is True and m['parent_candidate_proof_reusable'] is False
 for path,item in m['files'].items():assert sha(path)==item['sha256'] and Path(path).stat().st_size==item['bytes'],path
 assert sha(__file__)==m['guard_sha256'] and m['access_native_seconds']==25 and m['access_host_seconds']==35 and m['identity_image_limit']==640
 for path in m['signed_paths']:subprocess.run(['codesign','--verify','--strict',path],check=True)
 image=m['image'];app=m['app'];print('Fresh continuation/retained stage, new access25 helper and exact original rollback verified offline.',flush=True)
 if not a.execute:return
 assert a.phase!='verify' and a.continuation_nonce==m['session_nonce'] and a.manifest_sha256==sha(package/'ready-manifest.json')
 assert a.authorization_token and re.fullmatch(r'[A-Za-z0-9_-]{12,80}',a.authorization_token)
 reservation=w.parents[1]/'ios-river-device-usability/work/milestone-device-owner';owner=reservation/'owner';assert owner.read_text().strip()=='River video milestone';statefile=package/'device-state.json'
 if statefile.exists():state=json.loads(statefile.read_text())
 else:
  assert a.phase in ['boot-candidate','boot-rollback'],'First continuation action must be an explicitly authorized boot'
  state=dict(m['inherited_stage']);state.update({'session_nonce':m['session_nonce'],'parent_session_nonce':m['parent_session_nonce'],'playback_nonce':m['playback_nonce'],'ready_manifest_sha256':a.manifest_sha256,'app_token':app['token'],'candidate_image_sha256':image['image_sha256'],'rollback_image_sha256':image['rollback_sha256'],'staged':True,'loaded_proofs':{}})
 assert state['session_nonce']==m['session_nonce'] and state['ready_manifest_sha256']==a.manifest_sha256
 operator=g.read_record(a.operator_record);panel=g.read_record(a.panel_record);g.validate_operator(state,operator,a.phase);phase_gate(state,a.phase,panel)
 marker=package/('authorization-'+a.authorization_token+'.json')
 with marker.open('x') as f:json.dump({'phase':a.phase,'operator':operator,'panel':panel,'consumed':True},f)
 r=package/datetime.now(timezone.utc).strftime('evidence-%Y%m%dT%H%M%S%fZ');r.mkdir();state['last_evidence']=str(r);statefile.write_text(json.dumps(state,indent=2))
 tree=ast.parse((w/'route-0367-slot.py').read_text());ssh=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ssh' for t in n.targets));ssh[-1]='root@192.168.1.232'
 bounded=module('continuation_bounds',repo/'tools/river-video/run-bounded-probe.py')
 def run(command,name,data=None,timeout=20):
  assert owner.read_text().strip()=='River video milestone'
  with (r/(name+'.txt')).open('xb') as out:rc=subprocess.run([*ssh,command],stdout=out,stderr=subprocess.STDOUT,timeout=timeout,**({'input':data} if data is not None else {'stdin':subprocess.DEVNULL})).returncode
  assert rc==0,(name,rc);return (r/(name+'.txt')).read_text()
 def status(name,quiet=False):
  text=run(('/usr/local/bin/psx '+state['tag']+'; /usr/local/bin/psx rput; /usr/local/bin/psx RiverPlayer; ' if quiet else '')+'/usr/local/bin/psx backboardd; /usr/local/bin/psx SpringBoard; /usr/local/bin/psx mediaserverd; /usr/local/bin/river-adsp-status --ios-status; /usr/local/bin/river-wifi-state',name)
  assert 'enabled=1 worker=1 blocked=0 error=0' in text and 'state=4' in text and 'association_result=1' in text
  if quiet:assert state['tag'] not in text and ' rput' not in text and 'RiverPlayer' not in text
  return {key:next(line.split()[0] for line in text.splitlines() if line.endswith(key)) for key in ['backboardd','SpringBoard','mediaserverd']}
 def processes(name):
  text=run('/usr/local/bin/psx backboardd; /usr/local/bin/psx SpringBoard; /usr/local/bin/psx mediaserverd',name,timeout=8);return {key:next(line.split()[0] for line in text.splitlines() if line.endswith(key)) for key in ['backboardd','SpringBoard','mediaserverd']}
 def home(name):assert 'locked=0 home=1' in run(state['home']+' status',name,timeout=10)
 def originals(name):
  lines=run('/usr/local/bin/river-file-sha339 /usr/local/lib/sweetgl-p0340.dylib; /usr/local/bin/river-file-sha339 /System/Library/xpc/launchd.plist',name).splitlines();assert len(lines)==2 and lines[0].split()[0]=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc' and lines[1].split()[0]=='f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0'
 def absent(paths):return 'set -e\n'+'\n'.join(f'test ! -e {q} && test ! -L {q}' for path in paths for q in [path,path+'.rput',path+'.rvz'])
 def runtime(mode,name):
  record=Path(state['boot-'+mode]);boot=json.loads(record.read_text());assert boot['accepted'] and boot['session_nonce']==state['session_nonce'] and boot['ready_manifest_sha256']==state['ready_manifest_sha256'] and boot['boot_mode']==mode and sha(record)==state[mode+'_boot_record_sha256']
  assert boot['image_sha256']==image['image_sha256' if mode=='candidate' else 'rollback_sha256']
  text=run(state['identity'],name);assert next(x.split('=',1)[1] for x in text.splitlines() if x.startswith('boot_arguments='))==image['boot_arguments' if mode=='candidate' else 'old_boot_arguments'];seconds=int(re.search(r'boot_seconds=(\d+)',text)[1]);assert boot['started']-10<=seconds<=boot['acceptedAt']+120
 def loaded(mode,pids):
  output=r/('loaded-'+mode+'.txt');execution=bounded.run_bounded([*ssh,state['loaded']+' '+pids['backboardd']+' '+mode],output,timeout=8,cap=1024);g.validate_loaded(output.read_bytes(),execution,pids['backboardd'],mode)
  state['loaded_proofs'][mode]={'boot_record_sha256':state[mode+'_boot_record_sha256'],'session_nonce':state['session_nonce'],'ready_manifest_sha256':state['ready_manifest_sha256'],'helper_sha256':m['identity_helper_sha256'],'image_limit':640,'evidence':str(output)}
 def access(full,name):
  output=r/(name+'.txt');execution=bounded.run_bounded([*ssh,state['access25']+(' verify' if full else ' identity')],output,timeout=35 if full else 8,cap=1024);return access_output(output.read_bytes(),execution,full)
 def verify(mode):
  # Every inherited exact file is freshly verified; candidate bytes are covered
  # by the single-fd25s hash gate instead of another whole-file read.
  for index,item in enumerate(m['inherited_stage']['paths']):
   if item['path']==image['renderer_path']:continue
   assert run('/usr/local/bin/river-file-sha339 '+item['path'],'inherited-hash-'+str(index)).split()==[item['sha256'],str(item['bytes'])]
  runtime(mode,'runtime-'+mode);pids=status('health-'+mode,True);home('home-'+mode);originals('originals-'+mode)
  loaded(mode,pids);run(state['contract'],'contract-'+mode,timeout=8)
  if mode=='candidate':
   assert not state.get('access_attempted'),'Full access gate already consumed'
   remote='/private/var/tmp/'+state['tag']+'-a25';run(absent([remote]),'new-helper-absent');assert status('new-helper-before',True)==pids
   item={'path':remote,'sha256':m['access_helper_sha256'],'bytes':m['access_helper_bytes']};state['paths'].append(item);state['access25']=remote;statefile.write_text(json.dumps(state,indent=2))
   run(f'/usr/local/bin/rput {remote} 0700 && set -- $(/usr/local/bin/river-file-sha339 {remote}); test "${{1:-none}}" = {item["sha256"]} && test "${{2:-none}}" = {item["bytes"]} && test ! -e {remote}.rput && test ! -L {remote}.rput','stage-access25',Path(m['access_helper_path']).read_bytes(),30)
   assert status('new-helper-quiescent',True)==pids;state['access_attempted']=True;statefile.write_text(json.dumps(state,indent=2));identity=access(True,'full-access25')
   runtime(mode,'runtime-post-access');assert status('health-post-access',True)==pids;home('home-post-access')
   now=time.time();receipt={'session_nonce':state['session_nonce'],'ready_manifest_sha256':state['ready_manifest_sha256'],'candidate_boot_record_sha256':state['candidate_boot_record_sha256'],'full_hash_verified':True,'identity':identity,'services':pids,'completed_at':now,'expires_at':now+300}
   state['candidate_services']=pids;state['access_receipt']=receipt;state['candidate_identity_verified']=True
  return pids
 def current_candidate(name):
  receipt=state['access_receipt'];lease(state,receipt);runtime('candidate',name+'-runtime');assert status(name+'-health',True)==receipt['services'];home(name+'-home');assert access(False,name+'-identity')==receipt['identity'];lease(state,receipt)
 try:
  if a.phase in ['boot-candidate','boot-rollback']:
   assert a.bootloader_confirmed
   def fast(name,args,timeout):
    with (r/(name+'.txt')).open('xb') as out:subprocess.run(['/opt/homebrew/bin/fastboot',*args],stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,timeout=timeout,check=True)
    return (r/(name+'.txt')).read_text()
   serial='ZY226HM8QB';assert any(line.split()[:2]==[serial,'fastboot'] for line in fast('devices',['devices','-l'],7).splitlines());assert re.search(r'(?m)^\s*(?:\(bootloader\)\s*)?product:\s*river\s*$',fast('product',['-s',serial,'getvar','product'],7))
   g.validate_operator(state,operator,a.phase,margin=55);state[a.phase+'-attempted']=True;statefile.write_text(json.dumps(state,indent=2));mode='candidate' if a.phase=='boot-candidate' else 'rollback';selected=image['image'] if mode=='candidate' else image['rollback_image'];record={'image':selected,'image_sha256':image['image_sha256' if mode=='candidate' else 'rollback_sha256'],'session_nonce':state['session_nonce'],'ready_manifest_sha256':state['ready_manifest_sha256'],'boot_mode':mode,'started':time.time(),'accepted':False};path=r/'boot-record.json';path.write_text(json.dumps(record,indent=2));fast('boot',['-s',serial,'boot',selected],48);record.update(accepted=True,acceptedAt=time.time());path.write_text(json.dumps(record,indent=2));state[a.phase]=str(path);state[mode+'_boot_record_sha256']=sha(path)
  elif a.phase in ['verify-candidate','verify-rollback']:
   mode='candidate' if a.phase=='verify-candidate' else 'rollback';verify(mode);state[a.phase]=True
   if mode=='rollback':state['rollback_identity_verified']=True;state['rollback_identity_image_limit']=640
  elif a.phase=='playback':
   lease(state,state['access_receipt']);state['playback_attempted']=True;state['consumed_playback_nonce']=m['playback_nonce'];statefile.write_text(json.dumps(state,indent=2));current_candidate('pre-playback');run(state['home']+' preflight','app-preflight',timeout=10)
   run('/usr/local/bin/appinstall --install < '+state['archive'],'install-app',timeout=30);state['app_owned']=True;statefile.write_text(json.dumps(state,indent=2));lines=run('/usr/local/bin/river-file-sha339 /Applications/RiverPlayer.app/RiverPlayer; /usr/local/bin/river-file-sha339 /Applications/RiverPlayer.app/clip.mp4','installed-app').splitlines();assert len(lines)==2 and lines[0].split()[0]==app['executable_sha256'] and lines[1].split()[0]==app['clip_sha256']
   capture=module('continuation_capture',repo/'tools/river-video/capture-player-ready.py')
   def before_arm():
    assert processes('pre-arm-processes')==state['candidate_services'];assert access(False,'pre-arm-file-identity')==state['access_receipt']['identity'];lease(state,state['access_receipt']);g.validate_operator(state,operator,'playback',margin=15);g.validate_panel(state,panel)
   try:capture.capture_player_ready([*ssh,'/usr/local/bin/applaunch org.codex.river.player'],[*ssh,state['home']+' ready'],[*ssh,state['sampler']],[*ssh,state['home']+' arm'],r/'capture',before_arm=before_arm)
   finally:
    text=run(state['home']+' log','app-log',timeout=10);events=[]
    for line in text.splitlines():
     try:events.append(json.loads(line))
     except ValueError:pass
    launches=[e for e in events if e.get('event')=='launch' and e.get('token')==app['token']];assert len(launches)==1
    processes=run('/usr/local/bin/psx RiverPlayer','owned-app-process').splitlines()
    if processes:assert len(processes)==1 and processes[0].split()[0]==str(launches[0]['pid']) and processes[0].endswith('RiverPlayer');run('/usr/local/bin/psx -k RiverPlayer','stop-owned-app')
    assert not run('/usr/local/bin/psx RiverPlayer','app-gone').strip();run(state['home']+' cleanup','cleanup-app',timeout=12);home('app-returned-home');assert status('app-post-health',True)==state['candidate_services'];state['app_owned']=False
   state['playback']=True;state['visible_success']='pending main human panel corroboration; CPU sampler diagnostic only'
  elif a.phase=='restore-cleanup':
   pids=verify('rollback');assert not state.get('app_owned');run(state['home']+' preflight','no-app-gates',timeout=10)
   for index,item in enumerate(state['paths']):assert run('/usr/local/bin/river-file-sha339 '+item['path'],'owned-current-'+str(index),timeout=35 if item['path']==image['renderer_path'] else 20).split()==[item['sha256'],str(item['bytes'])]
   assert status('cleanup-quiescent',True)==pids;run('set -e\n'+'\n'.join(f'test ! -L {x["path"]} && test ! -e {x["path"]}.rput && test ! -L {x["path"]}.rput && test ! -e {x["path"]}.rvz && test ! -L {x["path"]}.rvz && /usr/local/bin/fops rm {x["path"]}' for x in state['paths']),'remove-exact-owned');paths=[x['path'] for x in state['paths']];run(absent(paths),'absence-first');time.sleep(2);run(absent(paths),'absence-second');originals('restored-originals');assert status('restored-health',True)==pids;state['restore-cleanup']=True;owner.unlink();reservation.rmdir();print('Fresh continuation restored original0370, cleaned exact owned paths and released.',flush=True)
  statefile.write_text(json.dumps(state,indent=2))
  if a.phase!='restore-cleanup':print('Phase complete; reservation retained; no automatic next phase.',flush=True)
 except BaseException as error:
  state['last_error']=type(error).__name__+': '+str(error);statefile.write_text(json.dumps(state,indent=2))
  if a.phase not in ['boot-candidate','boot-rollback']:
   for action in [lambda:status('failure-health'),lambda:home('failure-home')]:
    try:action()
    except Exception:pass
  raise
if __name__=='__main__':main()
