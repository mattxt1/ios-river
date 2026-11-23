#!/usr/bin/env python3
from pathlib import Path
import argparse,copy,hashlib,importlib.util,json
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);source=Path(__file__).with_name('video-continuation.py');spec=importlib.util.spec_from_file_location('continuation_gates',source);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
execution={'exit_code':0,'host_timeout':False,'output_cap_exceeded':False};identity='dev=1 ino=2 uid=0 mode=0755 links=1 bytes=20091616 mtime_s=3 mtime_ns=4 ctime_s=5 ctime_ns=6'
full=('candidate_access_begin native_seconds=25 bytes_limit=20091616\ncandidate_access_identity '+identity+'\ncandidate_access_hash_ok bytes=20091616 elapsed_ms=123\ncandidate_access_ok mode=0755 owner=root bytes=20091616 sha256=68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715\n').encode();metadata=('candidate_identity_only '+identity+'\n').encode();assert g.access_output(full,execution,True)==g.access_output(metadata,execution,False)
count=0
def reject(fn):
 global count
 try:fn()
 except (AssertionError,KeyError,ValueError,UnicodeDecodeError):count+=1;return
 raise AssertionError('unsafe continuation accepted')
for old,new in [('uid=0','uid=1'),('mode=0755','mode=0700'),('links=1','links=2'),('bytes=20091616','bytes=1'),('mtime_ns=4','mtime_ns=1000000000'),('ino=2','ino=0')]:reject(lambda old=old,new=new:g.access_output(full.replace(old.encode(),new.encode()),execution,True))
for bad in [metadata,full+full,full+b'junk\n',full.replace(b'elapsed_ms=123',b'elapsed_ms=25000'),full.replace(b'sha256=68',b'sha256=ff'),b'\xff'+full,b'candidate_access_timeout\n']:
 reject(lambda bad=bad:g.access_output(bad,execution,True))
for change in [{'exit_code':124},{'exit_code':21},{'exit_code':False},{'host_timeout':True},{'output_cap_exceeded':True}]:reject(lambda change=change:g.access_output(full,dict(execution,**change),True))
s={'session_nonce':'a'*32,'ready_manifest_sha256':'b'*64,'candidate_boot_record_sha256':'c'*64,'candidate_services':{'backboardd':'61'},'loaded_proofs':{'candidate':{'session_nonce':'a'*32,'ready_manifest_sha256':'b'*64,'boot_record_sha256':'c'*64,'image_limit':640,'helper_sha256':'870d60ee9adf64e5dd81b1b00407bbe37ebf81d9b046ca3ab0ffcde4632a33d5'}}};r={'session_nonce':s['session_nonce'],'ready_manifest_sha256':s['ready_manifest_sha256'],'candidate_boot_record_sha256':s['candidate_boot_record_sha256'],'completed_at':100,'expires_at':400,'services':s['candidate_services'],'full_hash_verified':True};g.lease(s,r,101)
for change in [{'session_nonce':'old'},{'ready_manifest_sha256':'old'},{'candidate_boot_record_sha256':'old'},{'completed_at':102},{'expires_at':100},{'expires_at':401},{'full_hash_verified':False},{'services':{'backboardd':'62'}}]:reject(lambda change=change:g.lease(s,dict(r,**change),101))
reject(lambda:g.lease(s,r,400));bad=copy.deepcopy(s);bad['loaded_proofs']['candidate']['session_nonce']='parent';reject(lambda:g.lease(bad,r,101))
for state,phase in [({'staged':True,'boot-rollback-attempted':True},'boot-candidate'),({'staged':True,'boot-candidate':'record','boot-rollback-attempted':True},'verify-candidate'),({'staged':True,'boot-candidate':'record','access_attempted':True},'verify-candidate'),({'staged':True,'boot-candidate':'record','verify-candidate':True},'verify-candidate')]:reject(lambda state=state,phase=phase:g.phase_gate(state,phase))
(a.output/'report.json').write_text(json.dumps({'fault':'gates','guard_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'rejected_cases':count,'passed':True,'device_access':False},indent=2));print(count,'continuation access/identity/proof/lease rejections passed; no device access')
