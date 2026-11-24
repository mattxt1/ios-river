#!/usr/bin/env python3
from pathlib import Path
import argparse, hashlib, importlib.util, json, threading, subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
import sys
sys.dont_write_bytecode=True
folder=Path(__file__).resolve().parent;spec=importlib.util.spec_from_file_location('model',folder/'model.py');m=importlib.util.module_from_spec(spec);sys.modules['model']=m;spec.loader.exec_module(m)
s=(a.source/'qpnp-adc-voltage.c').read_text()
def fn(sig):
 start=s.index(sig);b=s.index('{',start);depth=0
 for i in range(b,len(s)):
  depth+=(s[i]=='{')-(s[i]=='}')
  if depth==0:return s[start:i+1]
configure=fn('static int qpnp_vadc_hc_configure(');read=fn('int32_t qpnp_vadc_hc_read(');data=fn('static int qpnp_vadc_hc_read_data(');status=fn('static int qpnp_vadc_hc_check_conversion_status(');debug=fn('static int32_t qpnp_vadc_status_debug(');wait=fn('static int qpnp_vadc_wait_for_eoc(')
for token in ['buf, 6','buf[2] = amux_prop->amux_channel','buf[3] &= (u8) ~QPNP_VADC_HC1_DELAY_CTL_MASK','buf[4] |= QPNP_VADC_HC1_ADC_EN','buf[5] |= QPNP_VADC_HC1_CONV_REQ_START','reinit_completion']:assert token in configure
assert 'mutex_lock(&vadc->adc->adc_lock)' in read and 'mutex_unlock(&vadc->adc->adc_lock)' in read
assert 'if (!vadc->adc->adc_prop->is_pmic_5)' in read
assert 'QPNP_VADC_HC1_DATA0' in data and 'QPNP_VADC_HC1_DATA1' in data and 'qpnp_vadc_enable(vadc, false)' in data
assert data.index('QPNP_VADC_HC1_DATA_CHECK_USR')<data.index('qpnp_vadc_enable(vadc, false)')
assert 'count > QPNP_VADC_HC1_ERR_COUNT' in status and 'qpnp_vadc_status_debug' in status
assert 'QPNP_ADC_COMPLETION_TIMEOUT' in wait and 'if (!ret)' in wait
assert debug.index('return rc;')<debug.index('qpnp_vadc_enable(vadc, false)')
for body in [configure,read,data,status,wait]:assert 'PERH_RESET' not in body
# Definite evidence the River controller gate cannot exclude another EE.
repo=folder.parents[1];gate=repo/'xnu/patches/0264-river-spmi-transaction-gate.patch';assert 'It does not exclude firmware or another execution environment' in gate.read_text()
# Differential configuration oracle: execute the unchanged stock C functions.
macros = """
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
typedef uint8_t u8;
#define BIT(x) (1u<<(x))
#define pr_debug(...)
#define pr_err(...)
"""
for line in s.splitlines():
 if line.startswith('#define QPNP_VADC_HC1_') and any(name in line.split()[1] for name in ['ADC_DIG_PARAM','CAL_VAL','CAL_SEL','DEC_RATIO','FAST_AVG_SAMPLES','DELAY_CTL_MASK','ADC_EN','CONV_REQ_START']):macros+=line+'\n'
c=macros+"""
struct qpnp_adc_amux_properties {int cal_val,calib_type,decimation,fast_avg_setup,amux_channel,hw_settle_time;};
struct adc {int adc_rslt_completion;};
struct qpnp_vadc_chip {struct adc *adc;bool vadc_poll_eoc;};
static u8 existing;
static int qpnp_vadc_read_reg(struct qpnp_vadc_chip*v,int reg,u8*buf,int n){for(int i=0;i<n;i++)buf[i]=existing;return 0;}
static int qpnp_vadc_write_reg(struct qpnp_vadc_chip*v,int reg,u8*buf,int n){for(int i=0;i<n;i++)printf("%u ",buf[i]);puts("");return 0;}
static void reinit_completion(int*x){}
"""+fn('static void qpnp_vadc_hc_update_adc_dig_param(')+'\n'+configure+"""
int main(void){struct adc a;struct qpnp_vadc_chip v={&a,false};struct qpnp_adc_amux_properties p={0,1,2,0,0x4a,0};
for(int i=0;i<256;i++){existing=i;if(qpnp_vadc_hc_configure(&v,&p))return 1;}return 0;}
"""
(a.output/'configure-oracle.c').write_text(c)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-fsanitize=address,undefined','-Wno-unused-parameter',str(a.output/'configure-oracle.c'),'-o',str(a.output/'configure-oracle')],check=True)
oracle=subprocess.run([str(a.output/'configure-oracle')],capture_output=True,text=True,check=True)
rows=[tuple(map(int,line.split())) for line in oracle.stdout.splitlines()];assert len(rows)==256
cases=0
# Every possible existing digital byte must preserve unrelated bits.
for n in range(256):
 mock=m.MockADC(registers={0x42+i:n for i in range(6)});r=m.simulate(mock)
 write=next(e for e in mock.trace if e[0]=='write');assert write[2]==rows[n];assert write==('write',0x42,((n&0x83)|0x18,n&0xf8,0x4a,n&0xf0,n|0x80,n|0x80))
 assert r['raw_code']==0x1234 and r['disabled'] and not r['freshness_proven'];cases+=1
# Failure at every baseline I/O/semantic boundary never invents rollback.
for poll in [False,True]:
 base=m.MockADC();r=m.simulate(base,poll=poll);assert r['status']=='mock_completed'
 for i in range(1,len(base.trace)+1):
  mock=m.MockADC(fail_at=i);r=m.simulate(mock,poll=poll);assert r['status']=='stock_error' and r['raw_code'] is None
  assert not mock.gate.locked() and r['rollback']=='none_defined';cases+=1
# Status uses masked3==1; pending/EOC+pending do not qualify completion.
for status_value in range(256):
 mock=m.MockADC(statuses=(status_value,1));r=m.simulate(mock,poll=True)
 assert r['status']=='mock_completed';assert mock._status_index==(1 if status_value&3==1 else 2);cases+=1
# IRQ completion path lacks an extra status read; timeout falls back to status.
mock=m.MockADC(irq_completed=True,statuses=(2,));assert m.simulate(mock)['status']=='mock_completed';assert not mock._status_index;cases+=1
mock=m.MockADC(irq_completed=False,statuses=(2,1));assert m.simulate(mock)['status']=='mock_completed' and mock._status_index==2;cases+=1
# Timeout and each dump failure/disable failure. Stock returns EINVAL regardless.
for debug_count in [0,3]:
 base=m.MockADC(statuses=(2,),debug_count=debug_count);r=m.simulate(base,poll=True)
 assert r['error']=='stock_EINVAL_timeout' and r['disabled'] and base._status_index==1601
 assert len([e for e in base.trace if e[0]=='sleep_us'])==1601;cases+=1
 start=next(i for i,e in enumerate(base.trace,1) if (e[0]=='read' and e[2]==8) or (e[0]=='write' and e[1]==0x46))
 for i in range(start,len(base.trace)+1):
  mock=m.MockADC(statuses=(2,),debug_count=debug_count,fail_at=i);r=m.simulate(mock,poll=True)
  assert r['error']=='stock_EINVAL_timeout' and not r['disabled'] and r['raw_code'] is None;cases+=1
# Sentinel returns without disable. Stock accepts other16-bit values; conversion gates later.
for raw in [0,0x1234,0x7fff,0x8000,0xffff]:
 mock=m.MockADC(data=(raw&255,raw>>8));r=m.simulate(mock)
 assert r['disabled']==(raw!=0x8000);assert (r['raw_code'] is None)==(raw==0x8000);cases+=1
# Stale/foreign/tearing cannot be detected by stock's bare data pair or completion.
for data in [(0x34,0x12),(0x34,0x56)]:
 r=m.simulate(m.MockADC(data=data));assert not r['freshness_proven'] and r['temperature']=='unavailable';cases+=1
# Real thread holds local mock gate; caller refuses without touching mock registers.
mock=m.MockADC();held=threading.Event();release=threading.Event()
def owner():
 with mock.gate:held.set();release.wait()
t=threading.Thread(target=owner);t.start();held.wait()
assert m.simulate(mock)['status']=='busy' and not mock.trace;release.set();t.join();cases+=1
class Adapter:
 def __getattr__(self,name):raise AssertionError('adapter access forbidden')
try:m.simulate(Adapter());raise AssertionError('accepted foreign adapter')
except TypeError:cases+=1
assert m.operational_request(Adapter(),qualified=True)['hardware_access'] is False;cases+=1
report={'passed':True,'cases':cases,'stock_c_configuration_comparisons':256,'oracle_sanitizers':['address','undefined'],'mock_only':True,'native_build':False,'hardware_access':False,'ownership_proven':False,'rollback_proven':False,'freshness_proven':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [folder/'model.py',Path(__file__),gate,a.source/'qpnp-adc-voltage.c',a.source/'pmi632.dtsi']}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
