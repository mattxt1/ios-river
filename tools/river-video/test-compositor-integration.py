#!/usr/bin/env python3
"""Actual image/access/UUID code and phase gates; offline, no River access."""
from pathlib import Path
import argparse,importlib.util,json,os,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('output',type=Path);a=p.parse_args();w=a.work.resolve();repo=w/'ios-river';a.output.mkdir(parents=True,exist_ok=True)
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
builder=module('image',Path(__file__).with_name('prepare-compositor-image.py'));guard=module('slot',Path(__file__).with_name('compositor-slot.py'))
base=(w/'river-video-alignment-0370.img').read_bytes();actual,metadata=builder.prepare(base);assert actual==(w/'renderer-nv12-v1/onscreen-v1/river-video-nv12-compositor.img').read_bytes() and metadata['cmdline_bytes']==607
try:builder.prepare(base[:-1]+bytes([base[-1]^1]))
except AssertionError:pass
else:raise AssertionError('changed base accepted')
access=a.output/'access-host';subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-DACCESS_HOST_TEST','-fsanitize=address,undefined',str(repo/'phone-tools/river-video-candidate-access.c'),'-o',str(access)],check=True)
original=(w/'renderer-nv12-v1/artifacts/sweetgl-video-nv12-v1.dylib').read_bytes();cases=[]
for name in ['grant-and-verify','corrupt','short','symlink','hardlink','bad-mode']:
 with tempfile.TemporaryDirectory(dir=a.output) as d:
  path=Path(d)/'candidate';path.write_bytes(original);path.chmod(0o700);chosen=path
  if name=='corrupt':path.write_bytes(bytes([original[0]^1])+original[1:])
  if name=='short':path.write_bytes(original[:100])
  if name=='symlink':chosen=Path(d)/'link';chosen.symlink_to(path)
  if name=='hardlink':os.link(path,Path(d)/'link')
  if name=='bad-mode':path.chmod(0o777)
  env=dict(os.environ,ACCESS_TEST_PATH=str(chosen));result=subprocess.run([str(access.resolve()),'prepare'],env=env,capture_output=True,timeout=8)
  assert result.returncode==(0 if name=='grant-and-verify' else 21) and not result.stderr
  if name=='grant-and-verify':
   assert path.read_bytes()==original and path.stat().st_mode&0o777==0o755
   assert subprocess.run([str(access.resolve()),'verify'],env=env,capture_output=True,timeout=8).returncode==0
  else:assert path.stat().st_mode&0o777==(0o777 if name=='bad-mode' else 0o700)
  cases.append(name)
harness=a.output/'identity-host.c';harness.write_text('#define main device_identity_main\n#include '+json.dumps(str(repo/'phone-tools/river-video-compositor-identity.c'))+'''\n#undef main
int main(void){
 struct {struct mach_header_64 h;struct uuid_command u;struct uuid_command second;} blob={0};unsigned char out[16];
 blob.h.magic=MH_MAGIC_64;blob.h.cputype=CPU_TYPE_ARM64;blob.h.ncmds=1;blob.h.sizeofcmds=24;blob.u.cmd=LC_UUID;blob.u.cmdsize=24;memset(blob.u.uuid,0x5a,16);
 if(!image_uuid(mach_task_self(),(uint64_t)&blob,out) || memcmp(out,blob.u.uuid,16))return 1;
 blob.u.cmdsize=0;if(image_uuid(mach_task_self(),(uint64_t)&blob,out))return 2;blob.u.cmdsize=24;
 blob.h.ncmds=2;blob.h.sizeofcmds=48;blob.second=blob.u;if(image_uuid(mach_task_self(),(uint64_t)&blob,out))return 3;
 blob.h.sizeofcmds=65537;if(image_uuid(mach_task_self(),(uint64_t)&blob,out))return 4;
 read_budget=0;if(image_uuid(mach_task_self(),(uint64_t)&blob,out))return 5;
 return 0;
}
''');binary=a.output/'identity-host';subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(harness),'-o',str(binary)],check=True);subprocess.run([str(binary.resolve())],check=True,timeout=8)
state={'app_token':'unique','candidate_image_sha256':'image'};panel={'app_token':'unique','candidate_image_sha256':'image','fit_touch_confirmed':True,'panel_observer_ready':True,'expires_epoch':150}
def refused(st,phase,pn=panel):
 try:guard.gate_phase(st,phase,pn,100)
 except AssertionError:return
 raise AssertionError('unsafe phase accepted: '+phase)
refused(state,'boot-candidate');refused(state,'playback');refused(state,'restore-cleanup');state['staged']=True;guard.gate_phase(state,'boot-candidate');state['boot-candidate']='record';refused(state,'boot-candidate');guard.gate_phase(state,'verify-candidate');state['verify-candidate']=True;guard.gate_phase(state,'playback',panel,100)
for change in [{'expires_epoch':99},{'expires_epoch':281},{'app_token':'wrong'},{'candidate_image_sha256':'wrong'},{'fit_touch_confirmed':False},{'panel_observer_ready':False}]:refused(state,'playback',dict(panel,**change))
state['playback_consumed']=True;refused(state,'playback');guard.gate_phase(state,'boot-rollback');state['boot-rollback']='record';refused(state,'boot-rollback');state['verify-rollback']=True;refused(state,'restore-cleanup');state['rollback_identity_verified']=True;guard.gate_phase(state,'restore-cleanup')
report={'actual_image_exact_delta':True,'access_cases':cases,'actual_UUID_parser_cases':5,'phase_order_replay_panel_expiry_identity_gates_passed':True,'sanitizers':'address,undefined','device_access':False,'scope':'actual image builder/access/UUID parser and phase gates; process dyld and on-device orchestration not qualified'}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print('Exact image, 6 access cases, 5 actual UUID parser cases and phase/panel/replay gates passed; no device access')
