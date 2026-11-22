"""Offline by default. A new explicit main-chat slot is required for --execute."""
from pathlib import Path
from datetime import datetime,timezone
import argparse,ast,hashlib,importlib.util,json,os,re,struct,subprocess,time
os.umask(0o077);w=Path(__file__).resolve().parents[3]
p=argparse.ArgumentParser();p.add_argument('--execute',action='store_true');p.add_argument('--boot-record',type=Path);p.add_argument('--transport',choices=['usb','wifi'],default='wifi');p.add_argument('--slot-token');args=p.parse_args()
sha=lambda path:hashlib.sha256(Path(path).read_bytes()).hexdigest()
a=json.loads((w/'renderer-nv12-v1/offscreen-probe/manifest.json').read_text());candidate=json.loads((w/'renderer-nv12-v1/artifacts/manifest.json').read_text());m=json.loads((w/'video-0370-manifest.json').read_text())
assert sha(a['path'])==a['sha256']=='457ec128ab230cc391b0f82d1f1bd6c771c2c8ed331227acbf6398bee4e39edd'
assert sha(candidate['path'])==candidate['sha256']==a['renderer_sha256']=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
assert candidate['renderer_path']==a['renderer_path']=='/private/var/tmp/river-video-nv12-v1.dylib'
assert sha(candidate['rollback_path'])==candidate['rollback_sha256']=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc'
assert sha(w/'ios-river/mesa/candidates/river-video-nv12-v1.patch')==candidate['patch_sha256']
assert sha(w/'ios-river/phone-tools/river-video-plane-import.m')==a['source_sha256']
assert sha(w/'ios-river/phone-tools/river-video-plane-pattern.h')==a['pattern_header_sha256']
for name,digest in a['headers_sha256'].items():assert sha(w/'ios-river/phone-tools'/name)==digest
assert sha(m['image'])==m['image_sha256']=='6654635aedfcee57fb0251ff41c03554c0e622d805dd5fc7fba8fae54725d787'
receiver=json.loads((w/'renderer-nv12-v1/receiver-v1/manifest.json').read_text())
assert sha(receiver['path'])==receiver['sha256'] and sha(receiver['compressed_path'])==receiver['compressed_sha256']=='f739aa132cceed88eb0e0813987fa47fad0b342276472e842e8952f739a26b18'
assert receiver['output_sha256']==candidate['sha256'] and receiver['output_bytes']==20091616 and receiver['compressed_bytes']==4370433
assert receiver['native_deadline_seconds']==90 and receiver['host_deadline_seconds']==105
assert sha(w/'ios-river/phone-tools/river-video-compressed-receiver.c')==receiver['source_sha256']
assert sha(__file__)==receiver['guard_sha256']
assert sha(receiver['host_report_path'])==receiver['host_report_sha256']
assert sha(w/'player-layer-app-proof/river-player-control')=='2a888abb5564576cb8343a2d92dc8a4081f075a58a6aea75a8859b33ec6f8986'
for target in [a['path'],candidate['path'],candidate['rollback_path'],receiver['path']]:subprocess.run(['codesign','--verify','--strict',target],check=True)
print('Verified signed isolated candidate/probe, original rollback, source/header and exact0370; offline unless new main slot + --execute.',flush=True)
if not args.execute:raise SystemExit(0)
assert args.slot_token and re.fullmatch(r'[a-zA-Z0-9_-]{12,80}',args.slot_token),'Fresh coordinator slot token required; old authorization is consumed'
assert not (w/'renderer-nv12-v1'/('staging-attempt-'+args.slot_token+'.json')).exists(),'Slot staging already attempted; no retry'
assert not (w/'renderer-nv12-v1/offscreen-probe/consumed-slot.json').exists(),'This signed one-shot was consumed; no retry authorized'
assert args.boot_record is not None;boot=json.loads(args.boot_record.read_text());assert boot['accepted'] and boot['image_sha256']==m['image_sha256']
reservation=w.parents[1]/'ios-river-device-usability/work/milestone-device-owner';reservation.mkdir(mode=0o700)
owner=reservation/'owner';owner.write_text('River video milestone\n')
stamp=datetime.now(timezone.utc);r=w/stamp.strftime('candidate-plane-0370-%Y%m%dT%H%M%S%fZ');r.mkdir();tag='rvpi'+stamp.strftime('%H%M%S')
tree=ast.parse((w/'route-0367-slot.py').read_text());ssh=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='ssh' for t in n.targets))
ssh[-1]='root@192.168.1.232' if args.transport=='wifi' else 'root@192.168.7.2'
status='/usr/local/bin/psx SpringBoard; /usr/local/bin/psx mediaserverd; /usr/local/bin/river-adsp-status --ios-status; /usr/local/bin/river-wifi-state'
paths=[];baseline=None;control=None;started=False;probe=None;transfer_uncertain=False

def run(command,name,data=None,timeout=20):
 assert owner.read_text().strip()=='River video milestone'
 with (r/(name+'.txt')).open('xb') as output:
  return subprocess.run([*ssh,command],stdout=output,stderr=subprocess.STDOUT,timeout=timeout,**({'input':data} if data is not None else {'stdin':subprocess.DEVNULL})).returncode

def health(name):
 assert run(status,name)==0;text=(r/(name+'.txt')).read_text();assert 'enabled=1 worker=1 blocked=0 error=0' in text and 'state=4' in text and 'association_result=1' in text
 if baseline:
  for service in ['SpringBoard','mediaserverd']:
   assert next(line.split()[0] for line in baseline.splitlines() if line.endswith(service))==next(line.split()[0] for line in text.splitlines() if line.endswith(service)),'Service changed; retain recovery ownership'
 return text

def stage(path,digest,suffix,remote_path=None):
 global transfer_uncertain
 data=path.read_bytes();assert hashlib.sha256(data).hexdigest()==digest
 assert suffix!='renderer','Whole renderer rput is disabled'
 remote=remote_path or '/private/var/tmp/'+tag+'-'+suffix
 assert run(f'test ! -e {remote} && test ! -L {remote} && test ! -e {remote}.rput && test ! -L {remote}.rput && test ! -e {remote}.rvz && test ! -L {remote}.rvz','absent-'+suffix)==0,'Preexisting final/sidecar; never remove/overwrite it'
 assert run('/usr/local/bin/psx rput','writers-before-'+suffix)==0
 assert not (r/('writers-before-'+suffix+'.txt')).read_text().strip(),'Writer already present; stop'
 paths.append(remote)
 # SSH completion is required. Any exception/nonzero may leave a remote writer;
 # do not unlink, kill a generic rput, retry, or release ownership in that case.
 transfer_uncertain=True
 rc=run(f'/usr/local/bin/rput {remote} 0700 && set -- $(/usr/local/bin/river-file-sha339 {remote}); test "${{1:-none}}" = {digest} && test "${{2:-none}}" = {len(data)} && test ! -e {remote}.rput && test ! -L {remote}.rput','stage-'+suffix,data,30)
 assert rc==0,'Transfer uncertain; retain reservation for authorized recovery'
 assert run('/usr/local/bin/psx rput','writers-after-'+suffix)==0
 assert not (r/('writers-after-'+suffix+'.txt')).read_text().strip(),'Writer present after transfer; retain'
 transfer_uncertain=False
 return remote

def stage_renderer(receiver_remote):
 global transfer_uncertain
 remote=candidate['renderer_path']
 assert run(f'test ! -e {remote} && test ! -L {remote} && test ! -e {remote}.rput && test ! -L {remote}.rput && test ! -e {remote}.rvz && test ! -L {remote}.rvz','absent-renderer')==0,'Preexisting candidate/sidecar; refuse overwrite'
 assert run('/usr/local/bin/psx rput; /usr/local/bin/psx '+Path(receiver_remote).name,'writers-before-renderer')==0
 assert not (r/'writers-before-renderer.txt').read_text().strip(),'Receiver already present; stop'
 compressed=Path(receiver['compressed_path']).read_bytes()
 assert len(compressed)==receiver['compressed_bytes'] and hashlib.sha256(compressed).hexdigest()==receiver['compressed_sha256']
 paths.append(remote);transfer_uncertain=True
 assert run(receiver_remote+' '+remote,'compressed-renderer',compressed,receiver['host_deadline_seconds'])==0,'Receiver failed/uncertain; retain ownership'
 expected=f"receiver_ok input_bytes={receiver['compressed_bytes']} output_bytes={candidate['bytes']} sha256={candidate['sha256']}"
 assert (r/'compressed-renderer.txt').read_text().strip()==expected,'Receiver acknowledgment mismatch'
 assert run(f'/usr/local/bin/river-file-sha339 {remote}; test ! -e {remote}.rvz && test ! -L {remote}.rvz && test ! -e {remote}.rput && test ! -L {remote}.rput','compressed-renderer-hash')==0
 fields=(r/'compressed-renderer-hash.txt').read_text().split()
 assert fields==[candidate['sha256'],str(candidate['bytes'])],'Independent remote reconstruction hash/size mismatch'
 assert run('/usr/local/bin/psx '+Path(receiver_remote).name+'; /usr/local/bin/psx rput','writers-after-renderer')==0
 assert not (r/'writers-after-renderer.txt').read_text().strip(),'Writer remains; retain ownership'
 transfer_uncertain=False
 return remote

def module(name,filename):
 spec=importlib.util.spec_from_file_location(name,w/'ios-river/tools/river-video'/filename);obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

def finish():
 failures=[]
 def check(label,action):
  try:
   assert action(),label
   return True
  except Exception as error:
   failures.append({'check':label,'error':type(error).__name__+': '+str(error)})
   return False
 # Every path attempts these independently, including preflight/staging failures.
 def installed(label):
  assert run('/usr/local/bin/river-file-sha339 '+candidate['baseline_renderer_path']+'; /usr/local/bin/river-file-sha339 /System/Library/xpc/launchd.plist',label)==0
  lines=(r/(label+'.txt')).read_text().splitlines()
  return len(lines)==2 and lines[0].split()[0]==candidate['rollback_sha256'] and lines[1].split()[0]=='f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0'
 check('original renderer and launchd unchanged',lambda:installed('final-installed-hashes'))
 check('service/audio/Wi-Fi recovery',lambda: bool(health('final-health')) and baseline is not None)
 def home():
  return control is not None and run(control+' status','final-home',timeout=10)==0 and 'locked=0 home=1' in (r/'final-home.txt').read_text()
 check('unlocked Home',home)
 def quiet():
  assert run('/usr/local/bin/psx rput; /usr/local/bin/psx '+tag,'final-writers-and-probe')==0
  return not (r/'final-writers-and-probe.txt').read_text().strip()
 check('no receiver or probe process',quiet)
 # No generic process kill. Uncertain writer ownership needs main coordination.
 if transfer_uncertain:
  failures.append({'check':'transfer quiescence','error':'SSH transfer completion uncertain; exact files retained; no automatic cleanup/retry'})
 if not failures:
  def remove():
   command='set -e\n'+'\n'.join(f'test ! -e {path}.rput && test ! -L {path}.rput && test ! -e {path}.rvz && test ! -L {path}.rvz && test ! -L {path}; if test -e {path}; then /usr/local/bin/fops rm {path}; fi' for path in paths)
   return run(command,'remove-staged')==0
  check('remove exact completed owned files',remove)
  for index in range(2):
   if index:time.sleep(2)
   command='set -e\n'+'\n'.join(f'test ! -e {path} && test ! -L {path} && test ! -e {path}.rput && test ! -L {path}.rput && test ! -e {path}.rvz && test ! -L {path}.rvz' for path in paths)
   check('stable absence '+str(index),lambda command=command,index=index:run(command,'final-absence-'+str(index))==0)
 # Repeat read-only checks after cleanup even if a previous check failed.
 check('post-cleanup health',lambda: bool(health('post-cleanup-health')) and baseline is not None)
 check('post-cleanup originals unchanged',lambda:installed('post-cleanup-installed-hashes'))
 (r/'recovery-summary.json').write_text(json.dumps({'failures':failures,'transfer_uncertain':transfer_uncertain,'reservation_retained':bool(failures),'probe_invoked':started,'no_retry_or_boot':True},indent=2))
 if failures:
  print('Recovery checks incomplete; reservation retained for coordinator',failures,flush=True)
 else:
  owner.unlink();reservation.rmdir();print('Exact final/sidecar absence, unchanged originals, Home and health verified; reservation released',r.name,flush=True)

try:
 with (w/'renderer-nv12-v1'/('staging-attempt-'+args.slot_token+'.json')).open('x') as f:json.dump({'slot':args.slot_token,'evidence':str(r),'no_retry':True},f)
 baseline=health('baseline')
 identity=stage(w/'river-video-baseline-0358','536309a04f3119c9db0e83614f04f7111064c0291e3601ef2a069f65c2f84de5','id')
 assert run(identity,'identity')==0;text=(r/'identity.txt').read_text();seconds=int(re.search(r'boot_seconds=(\d+)',text)[1]);assert boot['started']-10<=seconds<=boot['acceptedAt']+120,'Off approved boot; stop'
 image=Path(m['image']).read_bytes();kernel,=struct.unpack_from('<I',image,8);page,=struct.unpack_from('<I',image,36);offset=page+(kernel+page-1)//page*page
 expected=image[offset+0x48:offset+0x2a8].split(b'\0')[0].decode();actual=next(line.split('=',1)[1] for line in text.splitlines() if line.startswith('boot_arguments='));assert actual.split()==expected.split(),'Off approved boot arguments; stop'
 control=stage(w/'player-layer-app-proof/river-player-control','2a888abb5564576cb8343a2d92dc8a4081f075a58a6aea75a8859b33ec6f8986','home')
 assert run(control+' status','unlocked-home',timeout=10)==0 and 'locked=0 home=1' in (r/'unlocked-home.txt').read_text(),'Locked/off Home; stop for coordinator'
 contract=stage(w/'river-video-display-contract','29c60ddccd4fe4973ab8916eb16412d2238ce77664bddb163f0e040717579c2c','contract')
 assert run(contract,'contract',timeout=8)==0
 assert run('/usr/local/bin/river-file-sha339 /System/Library/xpc/launchd.plist; /usr/local/bin/river-file-sha339 '+candidate['baseline_renderer_path'],'installed-baseline-hashes')==0
 lines=(r/'installed-baseline-hashes.txt').read_text().splitlines();assert len(lines)==2 and lines[0].split()[0]=='f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0' and lines[1].split()[0]==candidate['rollback_sha256']
 receiver_remote=stage(Path(receiver['path']),receiver['sha256'],'rx')
 stage_renderer(receiver_remote)
 probe=stage(Path(a['path']),a['sha256'],'p');health('before-probe')
 with (w/'renderer-nv12-v1/offscreen-probe/consumed-slot.json').open('x') as f:json.dump({'artifact_sha256':a['sha256'],'one_authorized_invocation_consumed':True,'evidence':str(r),'no_retry_authorized':True},f)
 started=True;execution=module('bounded','run-bounded-probe.py').run_bounded([*ssh,probe+' --run'],r/'probe.txt',timeout=20,cap=65536)
 verdict=module('analyzer','analyze-plane-import.py').analyze((r/'probe.txt').read_bytes(),a,execution['exit_code'])
 if execution['output_cap_exceeded'] or execution['host_timeout']:verdict={'result':'indeterminate','reason':'host_cap_or_deadline','exit':21}
 (r/'result.json').write_text(json.dumps({'execution':execution,'verdict':verdict},indent=2));print(verdict,flush=True)
 health('after-probe')
 assert run('/usr/local/bin/river-file-sha339 '+candidate['baseline_renderer_path']+'; /usr/local/bin/river-file-sha339 '+a['renderer_path'],'renderer-after')==0
 after=(r/'renderer-after.txt').read_text().splitlines();assert len(after)==2 and after[0].split()[0]==candidate['rollback_sha256'] and after[1].split()[0]==a['renderer_sha256']
finally:
 finish()
