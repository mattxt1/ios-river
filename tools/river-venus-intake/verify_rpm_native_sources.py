#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
from bus_routes import resolve
p=argparse.ArgumentParser();p.add_argument('vendor',type=Path);p.add_argument('native_source',type=Path);p.add_argument('evidence',type=Path);p.add_argument('output',type=Path);a=p.parse_args();here=Path(__file__).resolve().parent
clock=(a.vendor/'msm-bus/clock-rpm.h').read_text();hwio=(a.vendor/'msm-clocks-hwio-8953.h').read_text();board=(a.vendor/'msm-bus/msm-bus-board.h').read_text();native=(here/'river_venus_rpm_native.h').read_text()
for text,name,value in [(clock,'RPM_SMD_KEY_RATE',0x7a484b),(hwio,'RPM_BUS_CLK_TYPE',0x316b6c63),(hwio,'RPM_MEM_CLK_TYPE',0x326b6c63),(hwio,'PCNOC_ID',0),(hwio,'SNOC_ID',1),(hwio,'SYSMMNOC_ID',2),(hwio,'BIMC_ID',0),(board,'RPM_BUS_MASTER_REQ',0x73616d62),(board,'RPM_BUS_SLAVE_REQ',0x766c7362)]:
 m=re.search(r'#define\s+'+name+r'\s+(0x[\da-fA-F]+|\d+)',text);assert m and int(m[1],0)==value,name
for name in ['RPM_MASTER_FIELD_BW','RPM_SLAVE_FIELD_BW']:assert re.search(name+r'\s*=\s*0x00007762',board)
expected={(0x316b6c63,i,0x7a484b,4) for i in range(3)}|{(0x326b6c63,0,0x7a484b,4)}
routes=resolve(a.vendor)
for path in routes.values():
 for n in path:
  if n['ap_owned']:continue
  for field,kind in [('mas_rpm_id',0x73616d62),('slv_rpm_id',0x766c7362)]:
   if n[field] is not None:expected.add((kind,n[field],0x7762,8))
table=native.split('ri_venus_rpm_targets[RI_VRPM_TARGETS]=',1)[1].split('};',1)[0]
actual={tuple(int(v,0) for v in m) for m in re.findall(r'\{\s*(0x[\da-fA-F]+),\s*(\d+),\s*(0x[\da-fA-F]+),\s*(\d+)\s*\}',table)};assert actual==expected,(actual,expected)
log=a.evidence.read_text()
for line in ['RPM request L19 vddrfa msg_id 1380515841 result 1 (exact ACK=1)','RPM request L9 vddpa msg_id 1380515842 result 1 (exact ACK=1)','RIVER RPM: shared transport ready 1 boot ACK mask 0x3']:assert line in log,line
patches=[a.native_source/'xnu/patches'/n for n in ['0294-river-rpm-exact-replies.patch','0298-river-rpm-shared-transport.patch','0299-river-adsp-authenticated-start.patch']]
assert '0x2367736du' in patches[0].read_text() and '0x00716572u' in patches[0].read_text()
assert 'lck_mtx_lock(&ri_rpm_lock)' in patches[1].read_text() and 'lck_mtx_lock(&ri_rpm_lock)' in patches[2].read_text()
files=[a.vendor/'msm-bus/clock-rpm.h',a.vendor/'msm-clocks-hwio-8953.h',a.vendor/'msm-bus/msm-bus-board.h',a.vendor/'msm-bus/clock-rpm.c',a.vendor/'msm-bus/msm8953-bus.dtsi',a.evidence,*patches,here/'river_venus_rpm_native.h']
a.output.write_text(json.dumps({'passed':True,'fixed_targets':len(actual),'v0_envelope_and_shared_transport':'existing0294/0298 with retained exact ACK boot evidence','physical_dual_example':'0299 sends set i&1 under shared lock','new_channel_or_allocator':False,'hardware_access':False,'full_native_build':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('11 fixed native targets/source constants and retained exact ACK evidence PASS')
