#!/usr/bin/env python3
"""Pin narrow passive register provenance; does not infer active ownership."""
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
files=['msm8953.dtsi','msm8953-vidc.dtsi','msm-clocks-hwio-8953.h','clock-gcc-8953.c','clock-local2.c','clock-local2.h','msm-gdsc-8916.dtsi','gdsc.c','subsys-pil-tz.c','vidc_3x/venus_hfi.c']
s={f:(a.source/f).read_text() for f in files}
regs={'VCODEC0_CMD_RCGR':0x4c000,'VCODEC0_CFG_RCGR':0x4c004,'VCODEC0_M':0x4c008,'VCODEC0_N':0x4c00c,'VCODEC0_D':0x4c010,'VENUS0_VCODEC0_CBCR':0x4c01c,'VENUS0_CORE0_VCODEC0_CBCR':0x4c02c,'VENUS0_AHB_CBCR':0x4c020,'VENUS0_AXI_CBCR':0x4c024,'CRYPTO_CMD_RCGR':0x16004,'CRYPTO_CFG_RCGR':0x16008,'CRYPTO_CBCR':0x1601c,'CRYPTO_AHB_CBCR':0x16024,'CRYPTO_AXI_CBCR':0x16020,'APCS_CLOCK_BRANCH_ENA_VOTE':0x45004}
for name,value in regs.items():
 m=re.search(r'^#define\s+'+name+r'\s+(0x[0-9A-Fa-f]+)',s['msm-clocks-hwio-8953.h'],re.M);assert m and int(m[1],16)==value,name
for macro in ['CMD_RCGR_REG(rcg)','CFG_RCGR_REG(rcg)','M_REG(rcg)','N_REG(rcg)','D_REG(rcg)','CBCR_REG(branch)','VOTE_REG(vclk)']:
 assert 'readl_relaxed('+macro+')' in s['clock-local2.c'],macro
assert 'reg = <0x1800000 0x80000>' in s['msm8953.dtsi']
for token in ['VCODEC0_CMD_RCGR','VENUS0_VCODEC0_CBCR','VENUS0_CORE0_VCODEC0_CBCR','VENUS0_AHB_CBCR','VENUS0_AXI_CBCR','CRYPTO_CMD_RCGR','APCS_CLOCK_BRANCH_ENA_VOTE']:
 assert token in s['clock-gcc-8953.c'],token
assert '&gdsc_venus {' in s['msm8953.dtsi'] and '&gdsc_venus_core0 {' in s['msm8953.dtsi']
assert 'gdsc_venus: qcom,gdsc@184c018' in s['msm-gdsc-8916.dtsi']
assert 'gdsc_venus_core0: qcom,gdsc@184c028' in s['msm-gdsc-8916.dtsi']
a.output.write_text(json.dumps({'passed':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','gcc_base':'0x01800000','passive_offsets':{k:hex(v) for k,v in regs.items()},'snapshot_registers':15,'snapshot_max_reads':30,'snapshot_maps':3,'snapshot_writes':0,'GDSC_known_but_not_sampled':{'parent':'0x0184c018','core0':'0x0184c028'},'ownership_verified':False,'bus_verified':False,'reset_verified':False,'source_sha256':{f:hashlib.sha256((a.source/f).read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('15 passive GCC register offsets and plain-read paths verified')
