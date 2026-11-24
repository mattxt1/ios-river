from pathlib import Path
import importlib.util,copy
spec=importlib.util.spec_from_file_location('evidence',Path(__file__).with_name('evidence.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);base={k:0 for k in m.FIELDS};base['qg_status1']=1;count=0
for byte in range(256):
 for key in sorted(m.FIELDS):
  sample=dict(base,**{key:byte});r=m.decode(sample);assert not r['actual_pack_temperature_verified'] and not r['actual_input_current_verified'] and not r['usable_input_budget_verified'] and not r['safe_to_enable_charging'];count+=1
for bits in [0x10,0x20,0x30]:
 r=m.decode(dict(base,batif_rt=bits));assert not r['presence_consistent'] and not r['presence_agreement'];count+=1
for misc,snk,expected in [(1,8,'default'),(1,4,'1.5A advertisement'),(1,2,'3A advertisement'),(1,1,'short/non-compliant'),(1,3,'unresolved'),(0,2,'not-qualified-for-sink-Rp'),(0x41,2,'not-qualified-for-sink-Rp')]:
 assert m.decode(dict(base,typec_misc=misc,typec_snk=snk))['raw_rp_class']==expected;count+=1
for bad in [dict(base,batif_rt=-1),dict(base,qg_status1=True),dict(base,icl_status=256),dict(base,adc_temperature=25),{}]:
 try:m.decode(bad)
 except AssertionError:count+=1
 else:raise AssertionError('Invalid passive evidence accepted')
print(count,'passive prerequisite fixtures passed; no temperature/current/budget approval')
