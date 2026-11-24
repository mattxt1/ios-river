#!/usr/bin/env python3
from pathlib import Path
import argparse,copy,hashlib,importlib.util,json,subprocess,sys
p=argparse.ArgumentParser();p.add_argument('inputs',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);source=Path(__file__).with_name('verify.py');spec=importlib.util.spec_from_file_location('verify',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);inputs=json.loads(a.inputs.read_text());texts={k:Path(v['path']).read_text() for k,v in inputs['files'].items()};report=m.resolve(texts);assert report['pon']['stock_parent_gic_intid_candidate']==222 and report['touch']['parent_gic_intid']==240 and not report['suspend_ready'];plan=report['gic']['pon_candidate_read_plan'];assert plan['distributor_offsets']=={'group':0x98,'enable':0x118,'pending':0x218,'active':0x318,'target_word':0x8dc,'config':0xc34};count=1
obs={'intid':222,'same_boot_verified':True,'owner':'unregistered','registers':{k:0 for k in plan['distributor_offsets']}}
for bits in range(256):
 data=copy.deepcopy(obs);r=data['registers'];r['enable']=(bits&1)<<30;r['pending']=((bits>>1)&1)<<30;r['active']=((bits>>2)&1)<<30;r['group']=((bits>>3)&1)<<30;r['config']=((bits>>4)&3)<<28;r['target_word']=((bits>>6)&3)<<16;result=m.validate_readback(report,data);assert result['enabled']==bool(bits&1) and result['pending']==bool(bits&2) and result['active']==bool(bits&4) and result['trigger_bits']==((bits>>4)&3) and result['target_byte']==((bits>>6)&3) and not result['irq_delivery_proven'] and not result['suspend_ready'];count+=1
for changes in [{'intid':65},{'same_boot_verified':False},{'owner':'assumed-handler'}]:
 bad=dict(obs,**changes)
 try:m.validate_readback(report,bad)
 except AssertionError:count+=1
 else:raise AssertionError('bad readback accepted')
for registers in [{},dict(obs['registers'],enable=-1),dict(obs['registers'],active=1<<32),dict(obs['registers'],config=True),dict(obs['registers'],iar=0)]:
 try:m.validate_readback(report,dict(obs,registers=registers))
 except AssertionError:count+=1
 else:raise AssertionError('invalid register evidence accepted')
for key,old,new in [('stock_overlay','<&tlmm 65 0x2001>','<&tlmm 66 0x2001>'),('stock_soc','GIC_SPI 190 IRQ_TYPE_NONE','GIC_SPI 191 IRQ_TYPE_NONE'),('stock_soc','qcom,msm-qgic2','qcom,gic-v3'),('fiq','RIVER_IRQ_MAX\t288','RIVER_IRQ_MAX\t1024'),('sleh','river_irq_dispatch(intid)','unknown_dispatch(intid)')]:
 bad=dict(texts);assert old in bad[key];bad[key]=bad[key].replace(old,new)
 try:m.resolve(bad)
 except (AssertionError,ValueError):count+=1
 else:raise AssertionError('mutated source accepted')
for key,old,new in [('stock_pinctrl','GIC_SPI 208','GIC_SPI 209'),('stock_mpm','{27, 65}','{26, 65}'),('stock_mpm','{88, 222}','{89, 222}'),('stock_mpm','{27, 65}','{27, 65}, {28, 65}'),('stock_mpm','{27, 65}','{27, 65}, {27, 66}')]:
 bad=dict(texts);assert old in bad[key];bad[key]=bad[key].replace(old,new)
 try:m.resolve(bad)
 except (AssertionError,ValueError):count+=1
 else:raise AssertionError('mutated topology accepted')
for intid,config in [(203,(0x98,0x8c8,0xc30,1<<11,22,24)),(240,(0x9c,0x8f0,0xc3c,1<<16,0,0))]:
 p=m.read_plan(intid);group,target,cfg,mask,cshift,tshift=config
 assert p['distributor_offsets']['group']==group and p['distributor_offsets']['target_word']==target and p['distributor_offsets']['config']==cfg and p['bit_mask']==mask and p['config_shift']==cshift and p['target_shift']==tshift
 data=copy.deepcopy(obs);data['intid']=intid;data['registers']={k:0 for k in p['distributor_offsets']};data['registers']['enable']=mask;assert m.validate_readback(report,data)['enabled'];count+=1
bad=copy.deepcopy(inputs);bad['files']['fiq']['sha256']='0'*64;(a.output/'bad-inputs.json').write_text(json.dumps(bad));r=subprocess.run([sys.executable,str(source),'--inputs',str(a.output/'bad-inputs.json'),'--output',str(a.output/'must-not-exist.json')],capture_output=True);assert r.returncode!=0 and not (a.output/'must-not-exist.json').exists();count+=1
(a.output/'report.json').write_text(json.dumps({'passed':True,'cases':count,'hardware_access':False,'device_access':False,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'input_manifest_sha256':hashlib.sha256(a.inputs.read_bytes()).hexdigest()},indent=2));print(count,'source/register evidence cases passed; all keep suspend_ready false')
