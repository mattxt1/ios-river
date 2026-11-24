#!/usr/bin/env python3
"""Exhaustive differential checks against extracted exact stock C functions."""
from pathlib import Path
import argparse, copy, hashlib, importlib.util, json, re, subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
folder=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('convert',folder/'convert.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
common=(a.source/'qpnp-adc-common.c').read_text();dts=(a.source/'pmi632.dtsi').read_text();driver=(a.source/'qpnp-adc-voltage.c').read_text();header=(a.source/'qpnp-adc.h').read_text();qg=(a.source/'qg-util.c').read_text()
config=(a.source/'moto-sdm632-river.config').read_text()
assert 'CONFIG_BAT_TEMP_100K_PU_B4250K=y' in config
assert 'qpnp_vadc_read(chip->vadc_dev, VADC_BAT_THERM_PU2, &result)' in qg
assert 'VADC_BAT_THERM_PU2 = 0x4a' in header and 'ADC_HC_RATIO_CAL = 1' in header
assert '[SCALE_BATT_THERM_TEMP] = {qpnp_adc_batt_therm}' in driver
assert 'SCALE_PMI_CHG_TEMP = 16,\n\tSCALE_BATT_THERM_TEMP,' in header
assert '/* Note: Scaling functions for VADC_HC do not need offset/gain */' in driver
assert 'qcom,adc-vdd-reference = <1875>;' in dts and 'qcom,adc-full-scale-code = <0x70e4>;' in dts
channel=dts.split('chan@4a {')[1].split('};')[0]
for token in ['reg = <0x4a>','qcom,scale-function = <17>','qcom,pre-div-channel-scaling = <0>','qcom,calibration-type = "ratiometric"','qcom,cal-val = <0>', 'qcom,decimation = <2>', 'qcom,hw-settle-time = <0>', 'qcom,fast-avg-setup = <0>']:assert token in channel
block=common.split('#ifdef CONFIG_BAT_TEMP_100K_PU_B4250K\n')[1].split('#else')[0]
pts=[list(map(int,x)) for x in re.findall(r'\{\s*(-?\d+),\s*(-?\d+)\s*\}',block)]
table=json.loads((folder/'table.json').read_text());assert table==pts and len(table)==70

def function(signature):
 start=common.index(signature);brace=common.index('{',start);depth=0
 for i in range(brace,len(common)):
  depth+=(common[i]=='{')-(common[i]=='}')
  if depth==0:return common[start:i+1]

c='''#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <errno.h>
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define QPNP_VADC_HC_MAX_CODE 0x7FFF
#define div64_s64(x,y) ((x)/(y))
struct qpnp_vadc_map_pt {int32_t x,y;};
struct qpnp_vadc_chip {int unused;};
struct qpnp_adc_properties {int adc_hc,adc_vdd_reference,full_scale_code;};
struct qpnp_vadc_chan_properties {int offset_gain_numerator,offset_gain_denominator;};
struct qpnp_vadc_result {int64_t physical;};
'''+block+function('static int32_t qpnp_adc_map_voltage_temp(')+'\n'+function('int32_t qpnp_adc_batt_therm(struct')+'''
int main(void){struct qpnp_adc_properties p={1,1875,0x70e4};struct qpnp_vadc_chan_properties ch={1,1};struct qpnp_vadc_result r;
for(int n=0;n<=0x7fff;n++){int error=qpnp_adc_batt_therm(NULL,n,&p,&ch,&r);if(error)return 1;printf("%d %lld\\n",n,(long long)r.physical);}return 0;}
'''
(a.output/'stock-oracle.c').write_text(c)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-fsanitize=address,undefined','-Wall','-Wextra','-Wno-unused-parameter',str(a.output/'stock-oracle.c'),'-o',str(a.output/'stock-oracle')],check=True)
r=subprocess.run([str(a.output/'stock-oracle')],capture_output=True,text=True,check=True)
sample=dict(m.EXPECTED,transaction='fixture-only-1',raw_code=14000,qualification={k:{'status':'qualified','transaction':'fixture-only-1','evidence':'synthetic host fixture, not device evidence'} for k in m.QUALIFICATIONS})
assert m.convert(sample,table)['status']=='converted'
cases=0;converted=0
for line in r.stdout.splitlines():
 code,temp=map(int,line.split());s=dict(sample,raw_code=code);result=m.convert(s,table);mv=code*1875//0x70e4
 if table[-1][0]<=mv<=table[0][0]:assert result['temperature_decic']==temp and result['scaled_voltage_mv']==mv;converted+=1
 else:assert result['status']=='unavailable'
 assert result['charge_enable'] is False;cases+=1
for key in m.QUALIFICATIONS:
 for bad in [None,{}, {'status':'unavailable'}, {'status':'qualified','transaction':'other','evidence':'x'},{'status':'qualified','transaction':sample['transaction'],'evidence':''}]:
  s=copy.deepcopy(sample);s['qualification'][key]=bad;assert m.convert(s,table)['status']=='unavailable';cases+=1
for key in m.EXPECTED:
 for bad in [None,{},False,1.0,'unknown']:
  s=dict(sample);s[key]=bad;assert m.convert(s,table)['status']=='unavailable';cases+=1
for bad in [None,True,-1,0x8000,1.1,'14000']:
 assert m.convert(dict(sample,raw_code=bad),table)['status']=='unavailable';cases+=1
for bad in [None,'',False]:assert m.convert(dict(sample,transaction=bad),table)['status']=='unavailable';cases+=1
for bad in [None,[],[[1,2]],{'x':object()}]:assert m.convert(sample,bad)['status']=='unavailable';cases+=1
# Endpoint rows and every integer mV interpolation are covered by raw-code sweep.
report={'passed':True,'cases':cases,'raw_codes_compared':32768,'converted_codes':converted,'stock_table_points':70,'oracle':'exact stock table + map_voltage_temp + qpnp_adc_batt_therm, extracted unchanged','sanitizers':['address','undefined'],'hardware_access':False,'native_build':False,'real_temperature_observed':False,'first_unavailable':'No qualified completed channel0x4a conversion tied to actual hardware calibration/path evidence has been supplied.','files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [folder/'convert.py',folder/'table.json',Path(__file__)]+[a.source/n for n in ['qpnp-adc-common.c','qpnp-adc-voltage.c','qpnp-adc.h','pmi632.dtsi','qg-util.c','moto-sdm632-river.config']]}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({k:report[k] for k in ['passed','cases','raw_codes_compared','converted_codes']}))
