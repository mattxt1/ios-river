#!/usr/bin/env python3
"""Strict workflow records and exact bounded loaded protocol; no device access."""
from pathlib import Path
import argparse,copy,importlib.util,json
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
source=Path(__file__).with_name('compositor-slot640.py');spec=importlib.util.spec_from_file_location('gate',source);g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
s={'session_nonce':'a'*32,'playback_nonce':'b'*32,'ready_manifest_sha256':'c'*64,'app_token':'d'*16,'candidate_image_sha256':'e'*64,'rollback_image_sha256':'f'*64,'candidate_boot_record_sha256':'1'*64,'rollback_boot_record_sha256':'2'*64,'staged':True,'boot-candidate':'record','verify-candidate':True,'candidate_identity_verified':True}
proof=lambda mode:{'session_nonce':s['session_nonce'],'ready_manifest_sha256':s['ready_manifest_sha256'],'boot_record_sha256':s[mode+'_boot_record_sha256'],'image_limit':640,'helper_sha256':'870d60ee9adf64e5dd81b1b00407bbe37ebf81d9b046ca3ab0ffcde4632a33d5'}
s['loaded_proofs']={mode:proof(mode) for mode in ['candidate','rollback']}
op={'schema':1,'session_nonce':s['session_nonce'],'ready_manifest_sha256':s['ready_manifest_sha256'],'phase':'playback','operator_chat_id':g.OPERATOR_CHAT,'operator_ready':True,'issued_at_epoch':90,'expires_epoch':200,'candidate_image_sha256':s['candidate_image_sha256'],'rollback_image_sha256':s['rollback_image_sha256']}
panel={'schema':1,**{k:s[k] for k in ['session_nonce','playback_nonce','ready_manifest_sha256','app_token','candidate_image_sha256','candidate_boot_record_sha256']},'operator_chat_id':g.OPERATOR_CHAT,'operator_ready':True,'panel_observer_ready':True,'fit_confirmed':True,'touch_confirmed':True,'left_edge_confirmed':True,'right_edge_confirmed':True,'issued_at_epoch':90,'expires_epoch':200}
count=0
def reject(fn):
 global count
 try:fn()
 except (AssertionError,KeyError,ValueError):count+=1;return
 raise AssertionError('Unsafe input accepted')
g.validate_operator(s,op,'playback',100);g.validate_panel(s,panel,100);g.gate_phase(s,'playback',panel,100)
for record,validate in [(op,lambda r:g.validate_operator(s,r,'playback',100)),(panel,lambda r:g.validate_panel(s,r,100))]:
 for change in [{'schema':True},{'session_nonce':'old'},{'ready_manifest_sha256':'old'},{'candidate_image_sha256':'old'},{'operator_chat_id':'wrong'},{'operator_ready':False},{'operator_ready':1},{'issued_at_epoch':101},{'issued_at_epoch':39},{'issued_at_epoch':True},{'issued_at_epoch':float('nan')},{'expires_epoch':float('inf')},{'expires_epoch':100},{'expires_epoch':211}]:reject(lambda record=record,change=change,validate=validate:validate(dict(record,**change)))
 for key in record:
  bad=dict(record);bad.pop(key);reject(lambda bad=bad,validate=validate:validate(bad))
 reject(lambda record=record,validate=validate:validate(dict(record,unexpected=True)))
for change in [{'phase':'stage'},{'rollback_image_sha256':'wrong'}]:reject(lambda change=change:g.validate_operator(s,dict(op,**change),'playback',100))
reject(lambda:g.validate_operator(s,dict(op,expires_epoch=155),'playback',100,55))
for key in ['playback_nonce','app_token','candidate_boot_record_sha256']:reject(lambda key=key:g.validate_panel(s,dict(panel,**{key:'wrong'}),100))
for key in ['panel_observer_ready','fit_confirmed','touch_confirmed','left_edge_confirmed','right_edge_confirmed']:
 for value in [False,1]:reject(lambda key=key,value=value:g.validate_panel(s,dict(panel,**{key:value}),100))
reject(lambda:g.validate_panel(s,dict(panel,expires_epoch=115),100))
for key in ['playback_attempted','playback_consumed','consumed_playback_nonce','boot-rollback','restore-cleanup']:reject(lambda key=key:g.gate_phase(dict(s,**{key:True}),'playback',panel,100))
reject(lambda:g.gate_phase(dict(s,candidate_identity_verified=False),'playback',panel,100))
for key,value in [('session_nonce','old'),('ready_manifest_sha256','old'),('boot_record_sha256','old'),('helper_sha256','old'),('image_limit',512)]:
 bad=copy.deepcopy(s);bad['loaded_proofs']['candidate'][key]=value;reject(lambda bad=bad:g.gate_phase(bad,'playback',panel,100))
base=copy.deepcopy(s);base.update({'boot-rollback':'record','verify-rollback':True,'rollback_identity_verified':True,'rollback_identity_image_limit':640})
g.gate_phase(base,'restore-cleanup')
for change in [{'verify-rollback':False},{'rollback_identity_verified':False},{'rollback_identity_image_limit':512},{'restore-cleanup':True}]:reject(lambda change=change:g.gate_phase(dict(base,**change),'restore-cleanup'))
for key,value in [('session_nonce','old'),('ready_manifest_sha256','old'),('boot_record_sha256','old'),('helper_sha256','old'),('image_limit',512)]:
 bad=copy.deepcopy(base);bad['loaded_proofs']['rollback'][key]=value;reject(lambda bad=bad:g.gate_phase(bad,'restore-cleanup'))
for mode in ['candidate','rollback']:
 phase='boot-'+mode;test={'staged':True};g.gate_phase(test,phase)
 reject(lambda phase=phase:g.gate_phase({'staged':True,phase+'-attempted':True},phase))
 reject(lambda phase=phase:g.gate_phase({'staged':True,phase:'old-record'},phase))
 execution={'exit_code':0,'host_timeout':False,'output_cap_exceeded':False}
for mode in ['candidate','rollback']:
 counts='candidate_loaded=1 baseline_loaded=0' if mode=='candidate' else 'candidate_loaded=0 baseline_loaded=1'
 lines=[f'compositor_identity_begin version=diag1 pid=61 mode={mode}',*[f'compositor_identity_checkpoint stage={stage}' for stage in ['process_snapshot','task_port','task_info','dyld_header','image_paths']],f'compositor_identity_ok process=backboardd mode={mode} {counts} uuid_verified=1'];output=('\n'.join(lines)+'\n').encode();g.validate_loaded(output,execution,'61',mode)
 for bad in [output.replace(b'pid=61',b'pid=62'),output.replace(b'uuid_verified=1',b'uuid_verified=0'),output.replace(counts.encode(),b'candidate_loaded=1 baseline_loaded=1'),output+output,output+b'\n',b'junk\n'+output,b'\xff'+output,output*10,output.replace(b'stage=task_port',b'stage=unknown'),b'\n'.join(output.splitlines()[:-1])]:reject(lambda bad=bad,mode=mode:g.validate_loaded(bad,execution,'61',mode))
 for change in [{'exit_code':21},{'exit_code':False},{'host_timeout':True},{'host_timeout':0},{'output_cap_exceeded':True}]:reject(lambda change=change,output=output,mode=mode:g.validate_loaded(output,dict(execution,**change),'61',mode))
import hashlib
records=a.output/'records';records.mkdir(exist_ok=True);valid=records/'valid.json';valid.write_text(json.dumps(op));assert g.read_record(valid)==op
for name,content in [('list.json','[]'),('oversize.json','x'*5000),('malformed.json','{')]:
 path=records/name;path.write_text(content);reject(lambda path=path:g.read_record(path))
link=records/'symlink.json'
if link.is_symlink():link.unlink()
link.symlink_to(valid.resolve());reject(lambda:g.read_record(link))
(a.output/'report.json').write_text(json.dumps({'guard_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'rejected_unsafe_cases':count,'positive_operator_panel_identity_rollback_cases':True,'device_access':False},indent=2));print(count,'strict nonce/expiry/operator/fit/touch/edge/replay/loaded/rollback rejections passed; no device access')
