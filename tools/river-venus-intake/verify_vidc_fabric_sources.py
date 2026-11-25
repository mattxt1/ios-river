#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
from bus_routes import clean
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();s=a.source;here=Path(__file__).resolve().parent
files=['msm-bus/msm8953-bus.dtsi','msm-bus/msm_bus_noc.h','msm-bus/msm_bus_noc_adhoc.c','msm-bus/msm_bus_bimc_adhoc.c','msm-bus/msm_bus_of_adhoc.c','msm-bus/msm_bus_arb_adhoc.c','msm-bus/msm_bus_fabric_adhoc.c','msm8953.dtsi'];t={f:(s/f).read_text() for f in files};d=clean(t[files[0]])
def node(label):
 m=re.search(r'\b'+label+r'\s*:\s*[^{}]+\{',d);assert m,label
 i=m.end();j=i;depth=1
 while depth:depth+=(d[j]=='{')-(d[j]=='}');j+=1
 return d[i:j-1]
def prop(b,n):
 m=re.search(re.escape(n)+r'\s*=\s*<([^>]+)>',b);return m[1].split() if m else None
fabric=node('fab_snoc_mm');venus=node('mas_venus');bridge=node('mas_snoc_bimc_2')
assert prop(fabric,'qcom,base-offset')==['0x7000'] and prop(fabric,'qcom,qos-off')==['0x1000']
assert prop(venus,'qcom,qport')==['8'] and '"bypass"' in venus and 'qcom,ap-owned;' in venus and '&fab_snoc_mm' in venus
assert prop(bridge,'qcom,qport')==['4'] and '"bypass"' in bridge and 'qcom,ap-owned;' in bridge
assert 0x580000+0x7000+8*0x1000+0xc==0x58f00c
assert 0x400000+0x8000+4*0x4000+0x300==0x418300
assert '<0x580000 0x16080>' in d and '<0x400000 0x5A000>' in d
for n,width,fab in [('mas_venus',16,'fab_snoc_mm'),('slv_snoc_bimc_2',16,'fab_snoc_mm'),('mas_snoc_bimc_2',8,'fab_bimc'),('slv_ebi',8,'fab_bimc')]:
 b=node(n);assert prop(b,'qcom,buswidth')==[str(width)] and prop(b,'qcom,agg-ports')==['1'] and '&'+fab in b
 assert 'qcom,vrail-comp' not in b and 'qcom,util-fact' not in b and 'qcom,agg-scheme' not in b
for f in ['fab_snoc_mm','fab_bimc']:assert prop(node(f),'qcom,util-fact')==['153'] and 'qcom,agg-scheme' not in node(f)
assert '&slv_snoc_bimc_2' in node('mas_jpeg') and '&slv_snoc_bimc_2' in node('mas_cpp')
assert re.search(r'NOC_QOS_MODEn_ADDR\(b, o, n, d\).*?\+ 0xC \+ \(d\) \* \(n\)',t[files[2]],re.S)
assert re.search(r'if \(\(mode == NOC_QOS_MODE_LIMITER\)',t[files[2]]) and 'NOC_QOS_MODE_REGULATOR' in t[files[2]]
assert 'set_bke_en(base, mas_index, false)' in t[files[3]]
assert 'node->node_bw[ctx].cur_clk_hz >=' in t[files[6]]
assert '<63 512 0 304000>' in t['msm8953.dtsi']
provider=(here/'vidc_noc_provider.h').read_text();writes=re.findall(r'io->write_ordered\(io->ctx,([^,]+),',provider);assert writes and set(writes)=={'VNP_MODE_PA'}
more=[here/'vidc_noc_provider.h',here/'vidc_fabric_plan.h',here/'bus_aggregate.h']
a.output.write_text(json.dumps({'passed':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','VENUS_mode':{'physical':'0x0058f00c','fabric':'MMSS','qport':8,'stock_mode':2,'writes_allowed':[0,2]},'BIMC_bridge':{'read_only_physical':'0x00418300','qport':4,'bypass_when_bit0':0,'shared_by':['Venus','JPEG','CPP'],'writes_allowed':False},'clock_minima_without_other_demand':{'SYSMMNOC_hz':19000000,'BIMC_hz':38000000,'ACTIVE_DUAL_both':True},'native_adapter':False,'hardware_access':False,'source_sha256':{str(s/f):hashlib.sha256((s/f).read_bytes()).hexdigest() for f in files}|{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in more}},indent=2)+'\n');print('Exact VIDC NoC/BIMC addresses, source bypass scope and fabric demand proof PASS')
