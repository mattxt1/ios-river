#!/usr/bin/env python3
import argparse, copy, hashlib, importlib.util, json, sys
from pathlib import Path
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--stock',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
folder=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('comparison',folder/'analyze.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
pair=json.loads((folder/'reported-fastboot-pair.json').read_text());result=m.compare(*pair)
assert result['reported_indicator_relationship']=='different_reported'
assert result['controls']==dict(runtime='same_reported',boot_id='unknown',cable_id='unknown',device_port_id='unknown')
assert all(x['state']=='unavailable_or_indeterminate' for x in result['passive_comparisons'].values())
(a.output/'reported-fastboot-analysis.json').write_text(json.dumps(result,indent=2)+'\n');cases=1

def qualified():
 r=copy.deepcopy(pair[0]);r.update(runtime='xnu',boot_id='synthetic-boot',cable_id='synthetic-cable',device_port_id='synthetic-port')
 r['observation']={'kind':'unavailable','indicator':'unknown','reference':'synthetic fixture only'}
 r['passive_snapshot']={'schema':1,'context':{'identity':'verified','stable':True},'registers':{k:{'state':'reported','raw':0} for k in m._validator.REGISTERS}}
 r['passive_snapshot']['registers']['qg_status1']['raw']=1
 r['passive_snapshot']['registers']['typec_misc']['raw']=1
 r['passive_snapshot']['registers']['typec_snk']['raw']=8
 r['passive_snapshot']['registers']['apsd_status']['raw']=1
 return r

def check_limits(out):
 assert out['net_battery_current']=='unavailable' and out['usb_pd']=='not_established'
 assert not out['input_limit_is_measured_current'] and not out['bootloader_ui_is_net_current_measurement']
 assert not out['charge_enable_approved'] and not out['context_independently_verified']

for limit in range(256):
 l=qualified();r=qualified();r['passive_snapshot']['registers']['usb_icl_cfg']['raw']=limit
 out=m.compare(l,r);c=out['passive_comparisons']['icl_configured']
 if limit<=60:
  assert c['state']=='comparable_reported' and c['right']['limit_uA']==limit*50000
  assert c['relationship']==('equal' if limit==0 else 'different')
 else:assert c['state']=='unavailable_or_indeterminate'
 check_limits(out);cases+=1
for misc in [0,1,0x41,0x11]:
 for rp in range(16):
  l=qualified();r=qualified();r['passive_snapshot']['registers']['typec_misc']['raw']=misc;r['passive_snapshot']['registers']['typec_snk']['raw']=rp
  out=m.compare(l,r);check_limits(out);c=out['passive_comparisons']['typec']
  if misc&1 and not misc&0x40 and rp not in [1,2,4,8]:assert c['state']=='unavailable_or_indeterminate'
  cases+=1
for field in ['presence','typec','apsd','icl_configured','icl_settled','icl_maximum_status']:
 keys={'presence':'qg_status1','typec':'typec_misc','apsd':'apsd_status','icl_configured':'usb_icl_cfg','icl_settled':'icl_status','icl_maximum_status':'icl_max_status'}
 for state in ['unavailable','indeterminate']:
  l=qualified();r=qualified();r['passive_snapshot']['registers'][keys[field]]={'state':state,'reason':'not_collected'}
  out=m.compare(l,r);assert out['passive_comparisons'][field]['state']=='unavailable_or_indeterminate';cases+=1
for ctx in [{'identity':'unavailable','stable':True},{'identity':'verified','stable':False},{'identity':'verified','stable':None}]:
 l=qualified();r=qualified();r['passive_snapshot']['context']=ctx
 assert all(c['state']=='unavailable_or_indeterminate' for c in m.compare(l,r)['passive_comparisons'].values());cases+=1
l=qualified();r=qualified();r['passive_snapshot']['registers']['qg_status1']['raw']=0
assert m.compare(l,r)['passive_comparisons']['presence']['state']=='unavailable_or_indeterminate';cases+=1
for key in ['runtime','boot_id','cable_id','device_port_id']:
 l=qualified();r=qualified();r[key]='fastboot' if key=='runtime' else 'different'
 out=m.compare(l,r);assert out['controls'][key]=='different_reported';check_limits(out);cases+=1
for key in m.FIELDS:
 bad=copy.deepcopy(pair[0]);bad.pop(key)
 try:m.compare(bad,pair[1]);raise AssertionError('accepted missing record field')
 except ValueError:cases+=1
# Importing a log instead of a user report cannot confer measured-current status.
l=qualified();r=qualified();r['observation']={'kind':'imported_log','indicator':'charging_indication','reference':'synthetic log fixture'}
check_limits(m.compare(l,r));cases+=1
source_files=[]
if a.stock:
 stock=a.stock/'qpnp-smb5.c';source_files=[stock];text=stock.read_text()
 block=text.split('case PMI632_SUBTYPE:',1)[1].split('break;',1)[0]
 assert 'chg->pd_not_supported = true;' in block and 'PMI632 does not support PD' in block
 cases+=1
report={'passed':True,'cases':cases,'hardware_access':False,'native_build':False,'current_measured':False,'stock_pd_branch_checked':bool(a.stock),'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [folder/'analyze.py',Path(__file__),folder/'reported-fastboot-pair.json',folder.parent/'river-charge-prerequisites/validate.py']+source_files}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'passed':True,'cases':cases}))
