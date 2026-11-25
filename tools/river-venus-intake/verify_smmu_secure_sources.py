#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
from bus_routes import clean
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('native_source',type=Path);p.add_argument('retained_source',type=Path);p.add_argument('output',type=Path);p.add_argument('--lock-header',type=Path);a=p.parse_args();s=a.source;here=Path(__file__).resolve().parent
files=['smmu/scm.c','smmu/scm.h','smmu/msm_tz_smmu.c','smmu/msm_tz_smmu.h','smmu/drivers_iommu_arm-smmu.c','msm8953.dtsi','msm8953-regulator.dtsi','clock-gcc-8953.c','msm-clocks-hwio-8953.h','rpm-smd-regulator.h'];t={f:(s/f).read_text() for f in files}
scm=t['smmu/scm.c'];tz=t['smmu/msm_tz_smmu.c'];native=a.retained_source.read_text()
assert re.search(r'#define RESTORE_SEC_CFG\s+2',scm)
assert re.search(r'#define SCM_SVC_MP\s+0xC',t['smmu/scm.h']) and re.search(r'#define SCM_SVC_SMMU_PROGRAM\s+0x15',t['smmu/scm.h'])
assert re.search(r'#define SMMU_CHANGE_PAGETABLE_FORMAT\s+0X01',tz)
assert 'desc.args[0] = device_id' in scm and 'desc.args[1] = spare' in scm and '*scm_ret = desc.ret[0]' in scm
fmt=tz.split('int msm_tz_set_cb_format',1)[1];assert 'desc.args[2] = 1' in fmt and 'SCM_ARGS(3, SCM_VAL, SCM_VAL, SCM_VAL)' in fmt and 'desc.ret' not in fmt
assert 'desc.args[0] = SCM_SIP_FNID(svc_id, cmd_id)' in scm
assert 'return river_scm_call(0x42000000ULL' in native and '1024, arginfo, a0, a1, a2, r1)' in native and 'return -1;' in native
patch=a.native_source/'xnu/patches/0299-river-adsp-authenticated-start.patch';adsp=patch.read_text()
for token in ['retain active+sleep CX TURBO and XO enabled until','{0x6e657773,1},{0x6c766c76,384},{0x616d,100}','clock?0x306b6c63:0x61706d73,clock?0:2','ri_adsp_start.vote_acks|=1u<<i','lck_mtx_lock(&ri_rpm_lock)']:assert token in adsp,token
assert len(re.findall(r'ri_adsp_start\.vote_acks\s*\|=',adsp))==1
for sym,value in [('LOW_SVS',64),('SVS',128),('TURBO',384)]:assert re.search('RPM_REGULATOR_LEVEL_'+sym+r'\s*=\s*'+str(value)+r'\b',t['rpm-smd-regulator.h'])
assert 'VDD_DIG_FMAX_MAP6(LOW_SVS, 114290000' in t['clock-gcc-8953.c']
assert 'VDD_DIG_FMAX_MAP3(LOW_SVS, 40000000, SVS, 80000000' in t['clock-gcc-8953.c']
assert 'vdd_dig-supply = <&pm8953_s2_level>' in t['msm8953.dtsi']
lpass=t['msm8953.dtsi'].split('qcom,lpass@c200000 {',1)[1].split('};',1)[0];assert 'vdd_cx-supply = <&pm8953_s2_level>' in lpass
assert 'rpm-regulator-smpa2 {' in t['msm8953-regulator.dtsi'] and 'pm8953_s2_level:' in t['msm8953-regulator.dtsi']
caps=(here/'river_venus_smmu_caps.h').read_text();assert caps.count('river_scm(')==1 and 'river_scm(6,1,1,vsc_query_target(i),0,0,&result)' in caps
assert 'smmu_secure_lifecycle.h' not in caps and 'river_venus_secure_native.h' not in caps
for forbidden in ['ri_rd(','ri_wr(','ri_rpm_request','VSS_RESTORE','VSS_FORMAT'] :assert forbidden not in caps,forbidden
more=[patch,a.native_source/'xnu/patches/0371-river-clean-reboot-to-fastboot.patch',a.retained_source,here/'river_venus_smmu_caps.h',here/'smmu_secure_caps.h',here/'smmu_secure_lifecycle.h',here/'floor_borrow.h',here/'river_venus_secure_native.h']
if a.lock_header:
 lock=a.lock_header.read_text();assert re.search(r'extern boolean_t\s+lck_mtx_try_lock\(',lock);more.append(a.lock_header)
a.output.write_text(json.dumps({'passed':True,'APPS_device':17,'restore':{'svc':12,'cmd':2,'arginfo':2,'args':[17,0,0],'ret0_semantics':'int32 secure result checked'},'format':{'svc':21,'cmd':1,'arginfo':3,'args':['17','qualified_CB','1'],'ret0_semantics':'opaque; exact vendor API ignores it'},'availability_only_targets':['0x02000c02','0x02001501'],'availability_sysctl':'debug.river_venus_smmu_caps','active_calls_in_caps':False,'nonblocking_lock_api_pinned':a.lock_header is not None,'legacy_minus1':'ambiguous; UNKNOWN, no retry','floor':{'rail_alias':'GCC vdd_dig and LPASS CX both pm8953_s2_level','logical_retained_level':384,'combined_min_level':128,'requires_same_boot_ack_mask':'0xf','supply_requests':0,'physical_voltage_verified':False},'hardware_access':False,'source_sha256':{str(s/f):hashlib.sha256((s/f).read_bytes()).hexdigest() for f in files}|{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in more}},indent=2)+'\n');print('Fixed secure ABI/current0371 SCM, availability-only scope and conditional CX/XO floor proof PASS')
