#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
from bus_routes import clean
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();s=a.source;here=Path(__file__).resolve().parent
files=['msm8953-vidc.dtsi','vidc_3x/msm_vidc_res_parse.c','smmu/arch_arm64_boot_dts_qcom_msm-arm-smmu-8953.dtsi','smmu/drivers_iommu_arm-smmu.c','smmu/Documentation_devicetree_bindings_iommu_arm,smmu.txt','smmu/io-pgtable-arm.c','smmu/io-pgtable.h','clock-gcc-8953.c','msm-clocks-hwio-8953.h'];t={f:(s/f).read_text() for f in files}
def body(text,start):
 text=clean(text);m=re.search(start+r'\s*\{',text);assert m;depth=1;i=m.end();j=i
 while depth:depth+=(text[j]=='{')-(text[j]=='}');j+=1
 return text[i:j-1]
ns=body(t['msm8953-vidc.dtsi'],'non_secure_cb');pairs=[tuple(int(v,0) for v in x) for x in re.findall(r'<&apps_iommu\s+(0x[\da-fA-F]+)\s+(0x[\da-fA-F]+)>',ns)];assert pairs==[(0x800,1),(0x807,0),(0x808,7),(0x810,1),(0x828,1),(0x82c,1),(0x821,0x10)]
ids=sorted({sid for sid in range(32768) for value,mask in pairs if not((sid^value)&~mask)})
header=(here/'ns_stream_select.h').read_text();line=header.split('vns_ids[VNS_SIDS]=',1)[1].split(';',1)[0];assert [int(x,16) for x in re.findall(r'0x[\da-fA-F]+',line)]==ids and len(ids)==19
pool=re.search(r'virtual-addr-pool\s*=\s*<([^>]+)>',ns)[1].split();assert [int(x,0) for x in pool]==[0x79000000,0x28000000,0xa1000000,0xc9000000]
parser=t['vidc_3x/msm_vidc_res_parse.c'];assert re.search(r'of_property_read_u32_array\(np, "virtual-addr-pool",\s*\(u32 \*\)&cb->addr_range, 2\)',parser)
apps=body(t['smmu/arch_arm64_boot_dts_qcom_msm-arm-smmu-8953.dtsi'],r'apps_iommu:\s*qcom,iommu@1e00000')
for token in ['"qcom,qsmmu-v500"','<0x1e00000 0x40000>','<0x1ee2000 0x20>','qcom,skip-init;','qcom,enable-static-cb;','qcom,use-3-lvl-tables;','qcom,disable-atos;','"iface_clk", "core_clk"']:assert token in apps,token
assert 'dma-coherent' not in apps
arm=t['smmu/drivers_iommu_arm-smmu.c'];assert re.search(r'arm_smmu_device_cfg_probe.*?arm_smmu_restore_sec_cfg\(smmu, 0\).*?readl_relaxed\(gr0_base \+ ARM_SMMU_GR0_ID0\)',arm,re.S)
for token in ['smmu->options & ARM_SMMU_OPT_STATIC_CB','msm_tz_set_cb_format(smmu->sec_id, cfg->cbndx)','if (s2cr.type != S2CR_TYPE_TRANS)','if (cb < 0 && !arm_smmu_is_static_cb(smmu))']:assert token in arm
for name,value in [('SMMU_CFG_CBCR',0x12038),('APSS_TCU_ASYNC_CBCR',0x12018),('VENUS_TBU_CBCR',0x12014),('APCS_SMMU_CLOCK_BRANCH_ENA_VOTE',0x4500c)]:
 m=re.search(r'#define\s+'+name+r'\s+(0x[\da-fA-F]+)',t['msm-clocks-hwio-8953.h']);assert m and int(m[1],0)==value
extras=list((s/'smmu').glob('*impl-defs*'));includes_complete=bool(extras);files.extend(str(x.relative_to(s)) for x in extras)
for extra in extras:
 impl=clean(extra.read_text());assert '&kgsl_smmu' in impl and '&apps_iommu' not in impl and 'qsmmuv500-tbu' not in impl
a.output.write_text(json.dumps({'passed':True,'vendor_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','source_NS_pairs':[[hex(x),hex(y)] for x,y in pairs],'source_NS_SIDs':[hex(x) for x in ids],'VIDC_3x_pool':{'start':'0x79000000','bytes':'0x28000000','end':'0xa1000000','consumed_cells':2,'trailing_cells_ignored_by_this_driver':pool[2:]},'APPS_SMMU':{'base':'0x01e00000','bytes':'0x40000','tcu_base':'0x01ee2000','skip_init':True,'static_cb':True,'dma_coherent_in_source':False,'implementation_include_present':includes_complete},'native_observer':False,'ownership_verified':False,'source_sha256':{f:hashlib.sha256((s/f).read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('Exact NS19 SID set, first-pair pool, static-CB and secure restore dependencies PASS')
