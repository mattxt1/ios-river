#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();s=a.source;here=Path(__file__).resolve().parent
files=['msm-bus/msm8953-bus.dtsi','msm-bus/msm_bus_noc_adhoc.c','msm-bus/msm_bus_bimc_adhoc.c','msm-bus/msm_bus_fabric_adhoc.c','msm-bus/clock-rpm.c','clock-gcc-8953.c','msm-clocks-hwio-8953.h'];t={f:(s/f).read_text() for f in files}
noc=t[files[1]];bimc=t[files[2]];rpm=t['msm-bus/clock-rpm.c'];gcc=t['clock-gcc-8953.c']
assert 'reg_val = readl_relaxed(NOC_QOS_MODEn_ADDR' in noc and 'old_val = readl_relaxed(M_BKE_EN_ADDR' in bimc
assert 'clk_rpmrs_handoff_smd' in rpm and 'r->c.rate = INT_MAX' in rpm and 'return !!r->c.prepare_count' in rpm
backend=rpm.split('struct clk_rpmrs_data clk_rpmrs_data_smd = {',1)[1].split('};',1)[0];assert '.get_rate_fn' not in backend
assert 'DEFINE_CLK_RPM_SMD(sysmmnoc_clk, sysmmnoc_a_clk, RPM_BUS_CLK_TYPE' in gcc
assert 'DEFINE_CLK_RPM_SMD(bimc_clk, bimc_a_clk, RPM_MEM_CLK_TYPE, BIMC_ID' in gcc
h=(here/'river_venus_fabric_observer.h').read_text()
assert re.findall(r'ri_map\((0x[0-9a-f]+)\)',h)==['0x0058f00c','0x00418300']
for forbidden in ['ri_wr(','river_scm(','ri_rpm_request_locked(','ri_venus_rpm_native_request_locked(','delay(']:assert forbidden not in h,forbidden
assert 'static const uint32_t minimum[2]={19000,38000}' in h and 'r->proof.mask!=15' in h
readback=h.split('static int river_venus_fabric_observer_sysctl',1)[1]
for forbidden in ['ri_venus_fabric_capture_locked(', 'ri_rd(', 'ri_map(']:assert forbidden not in readback
native=(here/'river_venus_rpm_native.h').read_text();assert '{0x316b6c63,2,0x007a484b,4},{0x326b6c63,0,0x007a484b,4}' in native
more=[here/'river_venus_fabric_observer.h',here/'river_venus_rpm_native.h',here/'vidc_fabric_plan.h']
a.output.write_text(json.dumps({'passed':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','fixed_reads':['0x0058f00c','0x00418300'],'max_maps':2,'max_reads':4,'register_writes':0,'clock_changes':0,'SCM_calls':0,'readback_cannot_trigger':True,'canonical_sufficient_floor_khz':{'SYSMMNOC_active':19000,'SYSMMNOC_dual':19000,'BIMC_active':38000,'BIMC_dual':38000},'silicon_minimum_access_frequency_claimed':False,'passive_SMD_rate_readback_in_this_backend':False,'alternative_owner_proof':'independently owned prepared/enabled configuration clocks held and protected against sleep/overwrite for entire capture; no such alternate native bridge installed','source_sha256':{str(s/f):hashlib.sha256((s/f).read_bytes()).hexdigest() for f in files}|{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in more}},indent=2)+'\n');print('Fixed ordinary reads, separate clock ownership and no-change observer scope PASS')
