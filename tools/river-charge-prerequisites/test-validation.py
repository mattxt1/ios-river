from pathlib import Path
import copy,importlib.util,sys,json,argparse
p=argparse.ArgumentParser();p.add_argument('report',type=Path);a=p.parse_args();source=Path(__file__).with_name('validate.py');spec=importlib.util.spec_from_file_location('prereq_validation',source);m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m)
def sample():
 d=m.missing_sample();d['context']={'identity':'verified','stable':True};d['registers']={k:{'state':'reported','raw':0} for k in m.REGISTERS};d['registers']['qg_status1']['raw']=1;d['registers']['typec_misc']['raw']=1;d['registers']['typec_snk']['raw']=8;d['registers']['apsd_status']['raw']=1;return d
count=0
for key in m.REGISTERS:
 for raw in range(256):
  d=sample();d['registers'][key]['raw']=raw;r=m.validate(d);assert not r['charge_enable_approved'];assert 'unavailable' in r['actual_pack_temperature'] and 'unavailable' in r['actual_input_current'];count+=1
 for state,reason in [('unavailable','not_collected'),('indeterminate','read_failed'),('indeterminate','stale'),('indeterminate','changed_during_sample')]:
  d=sample();d['registers'][key]={'state':state,'reason':reason};r=m.validate(d);assert not r['charge_enable_approved'];count+=1
for state,stable in [('unavailable',None),('indeterminate',True),('verified',False),('verified',None)]:
 d=sample();d['context']={'identity':state,'stable':stable};r=m.validate(d);assert r['presence']['state']=='indeterminate' and r['input_limits']['configured']['state']=='indeterminate';count+=1
for qg,bat,expected in [(1,0,'present'),(0,0x10,'absent'),(1,0x10,None),(0,0,None)]:
 d=sample();d['registers']['qg_status1']['raw']=qg;d['registers']['batif_rt']['raw']=bat;r=m.validate(d)['presence'];assert r.get('agreement')==expected
 if expected is None:assert r['state']=='indeterminate'
 count+=1
for config,settle,relationship in [(0,0,'equal'),(60,10,'different'),(10,60,'different'),(61,0,'indeterminate'),(0,255,'indeterminate')]:
 d=sample();d['registers']['usb_icl_cfg']['raw']=config;d['registers']['icl_status']['raw']=settle;r=m.validate(d);assert r['configured_vs_settled']==relationship;count+=1
bad=[]
d=sample();d['schema']=True;bad.append(d)
d=sample();d['context']['stable']=1;bad.append(d)
d=sample();d['registers']['adc_temperature']={'state':'reported','raw':25};bad.append(d)
for value in [True,-1,256,None,'1']:
 d=sample();d['registers']['qg_status1']['raw']=value;bad.append(d)
for reading in [{'state':'unavailable','raw':0},{'state':'reported','raw':1,'reason':'not_collected'},{'state':'reported'},{'state':'unavailable','reason':'guessed'},{'state':'valid','raw':1}]:
 d=sample();d['registers']['qg_status1']=reading;bad.append(d)
for d in bad:
 try:m.validate(d)
 except ValueError:count+=1
 else:raise AssertionError('Malformed evidence accepted')
r=m.validate(m.missing_sample());assert r['presence']['state']=='unavailable';count+=1
report={'passed':True,'cases':count,'hardware_access':False,'build':False,'candidate_modified':False,'source':str(source),'no_temperature_current_budget_or_charge_approval':True};a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,indent=2));print(count,'pure validation fixtures pass, including unavailable/indeterminate/conflicts and malformed input')
