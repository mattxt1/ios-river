#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();s=a.source
files=['clock-local2.c','clock-gcc-8953.c','msm8953.dtsi','subsys-pil-tz.c','msm-bus/msm-bus-ids.h','msm-bus/msm_bus_arb_adhoc.c','msm-bus/msm_bus_of_adhoc.c','msm-bus/msm_bus_fabric_adhoc.c','msm-bus/msm8953-bus.dtsi'];t={f:(s/f).read_text() for f in files}
clock=t['clock-local2.c'];gcc=t['clock-gcc-8953.c'];ids=t['msm-bus/msm-bus-ids.h']
for regex in [r'#define HALT_CHECK_MAX_LOOPS\s+500',r'#define BRANCH_CHECK_MASK\s+BM\(31, 28\)',r'#define BRANCH_ON_VAL\s+BVAL\(31, 28, 0x0\)',r'#define BRANCH_NOC_FSM_ON_VAL\s+BVAL\(31, 28, 0x2\)',r'#define CMD_RCGR_CONFIG_DIRTY_MASK\s+BM\(7, 4\)',r'#define CFG_RCGR_DIV_MASK\s+BM\(4, 0\)',r'#define CFG_RCGR_SRC_SEL_MASK\s+BM\(10, 8\)',r'#define MND_MODE_MASK\s+BM\(13, 12\)']:
 assert re.search(regex,clock),regex
for symbol,cbcr,bit in [('ahb','AHB',0),('axi','AXI',1),('','',2)]:
 name='gcc_crypto'+('_'+symbol if symbol else '')+'_clk';start=gcc.index('static struct local_vote_clk '+name+' =');body=gcc[start:gcc.index('};',start)]
 assert '.cbcr_reg = CRYPTO'+('_'+cbcr if cbcr else '')+'_CBCR' in body and '.en_mask = BIT('+str(bit)+')' in body and 'APCS_CLOCK_BRANCH_ENA_VOTE' in body
assert re.search(r'F\(\s*80000000,\s*gpll0,\s*10,\s*0,\s*0\)',gcc)
for symbol,value in [('MSM_BUS_MASTER_VIDEO_P0',63),('MSM_BUS_MASTER_CRYPTO_CORE0',55),('MSM_BUS_SLAVE_EBI_CH0',512)]:assert re.search(r'#define\s+'+symbol+r'\s+'+str(value)+r'\b',ids)
assert '<63 512 0 304000>' in t['msm8953.dtsi']
assert '.ib = 492 * 8 * 1000000UL' in t['subsys-pil-tz.c'] and '.ab = 492 * 8 *  100000UL' in t['subsys-pil-tz.c']
a.output.write_text(json.dumps({'passed':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','crypto_poll_budget_per_branch':500,'crypto_vote_mask':7,'crypto_rate_writes':0,'native_backend':False,'source_sha256':{f:hashlib.sha256((s/f).read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('Exact crypto field/branch and bus request semantics source checks PASS')
