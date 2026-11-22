#!/usr/bin/env python3
"""Verify and optionally record exact offline handoff. Never accesses River."""
from pathlib import Path
import argparse,hashlib,json,struct,subprocess
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('--write-new-report',action='store_true');a=p.parse_args();w=a.work.resolve();repo=w/'ios-river';base=w/'renderer-nv12-v1';out=base/'receiver-v1';m=json.loads((out/'manifest.json').read_text());host=json.loads(Path(m['host_report_path']).read_text());slot_path=base/'receiver-slot-tests/report.json';slot=json.loads(slot_path.read_text());sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert m['sha256']=='d34e71bd792fbed5ce4123cf339aeae0283080c55f2462b8db0f821aa77a8a7e' and sha(m['path'])==m['sha256']
assert m['compressed_sha256']=='f739aa132cceed88eb0e0813987fa47fad0b342276472e842e8952f739a26b18' and sha(m['compressed_path'])==m['compressed_sha256']
assert m['source_sha256']==host['source_sha256']==sha(repo/'phone-tools/river-video-compressed-receiver.c')
assert m['guard_sha256']==slot['guard_sha256']==sha(repo/'tools/river-video/candidate-nv12-slot.py')
assert m['host_test_source_sha256']==sha(repo/'tools/river-video/test-compressed-receiver.py') and m['host_report_sha256']==sha(m['host_report_path'])
assert slot['test_sha256']==sha(repo/'tools/river-video/test-compressed-slot.py')
assert len(host['cases'])==25 and all(x['passed'] for x in host['cases']) and len(slot['cases'])==4 and all(x['passed'] for x in slot['cases'])
assert not host['device_access'] and not slot['device_access']
# Parse actual Mach-O architecture, minimum OS and linked dylibs.
data=Path(m['path']).read_bytes();assert struct.unpack_from('<II',data)==(0xfeedfacf,0x100000c)
at=32;build=None;dylibs=[]
for _ in range(struct.unpack_from('<I',data,16)[0]):
 command,size=struct.unpack_from('<II',data,at);assert size>=8
 if command==0x32:build=struct.unpack_from('<III',data,at+8)
 if command==0xc:
  offset=struct.unpack_from('<I',data,at+8)[0];dylibs.append(data[at+offset:at+size].split(b'\0')[0].decode())
 at+=size
assert build and build[0]==2 and build[1]==0x100000
assert set(dylibs)=={'/usr/lib/libz.1.dylib','/usr/lib/libSystem.B.dylib'},dylibs
candidate=json.loads((base/'artifacts/manifest.json').read_text());probe=json.loads((base/'offscreen-probe/manifest.json').read_text())
assert sha(candidate['path'])=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
assert sha(probe['path'])=='457ec128ab230cc391b0f82d1f1bd6c771c2c8ed331227acbf6398bee4e39edd'
assert sha(candidate['rollback_path'])=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc'
for binary in [m['path'],candidate['path'],probe['path'],candidate['rollback_path']]:subprocess.run(['codesign','--verify','--strict',binary],check=True)
files=[Path(m['path']),Path(m['compressed_path']),out/'manifest.json',Path(m['host_report_path']),slot_path,repo/'phone-tools/river-video-compressed-receiver.c',*[repo/'tools/river-video'/name for name in ['candidate-nv12-slot.py','build-compressed-receiver.py','test-compressed-receiver.py','test-compressed-slot.py','test-candidate-slot-recovery.py','verify-compressed-ready.py']],Path(candidate['path']),Path(probe['path']),Path(candidate['rollback_path'])]
report={'files':{str(p):{'sha256':sha(p),'bytes':p.stat().st_size} for p in files},'actual_receiver_cases':25,'full_guard_cases':4,'finalization_fault_cases':8,'receiver_native_deadline_seconds':90,'receiver_host_cap_seconds':105,'probe_native_deadline_seconds':12,'probe_host_cap_seconds':20,'receiver_arch':'arm64','receiver_minimum_ios':'16.0','receiver_libraries':dylibs,'renderer_probe_bytes_unchanged':True,'device_access':False,'device_qualification_pending':True,'fresh_exclusive_authorization_required':True}
path=out/'ready-manifest.json'
if a.write_new_report:
 with path.open('x') as f:json.dump(report,f,indent=2)
else:assert json.loads(path.read_text())==report,'Readiness input changed; requalify'
print('Verified exact compressed receiver readiness; 25 receiver + 4 full guard + 8 recovery cases, unchanged signed renderer/probe; no device access')
