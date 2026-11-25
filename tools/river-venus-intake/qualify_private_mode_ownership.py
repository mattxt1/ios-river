#!/usr/bin/env python3
"""Reproduce a source-profile qualification, never a runtime ownership grant."""
import argparse, hashlib, json, re
from pathlib import Path

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def clean(s): return re.sub(r'/\*.*?\*/|//[^\n]*', '', s, flags=re.S)
def topology(text):
    s=clean(text)
    nodes={}
    for m in re.finditer(r'(\w+)\s*:\s*[^{}]+\{',s):
        j=m.end();level=1
        while level:
            level+=(s[j]=='{')-(s[j]=='}');j+=1
        nodes[m[1]]=s[m.end():j-1]
    names=re.search(r'reg-names\s*=\s*([^;]+);',s)
    regs=re.search(r'\breg\s*=\s*([^;]+);',s)
    names=re.findall(r'"([^"]+)"',names[1])
    regs=[[int(x,0) for x in group.split()] for group in re.findall(r'<([^>]+)>',regs[1])]
    assert len(names)==len(regs)
    resources=dict(zip(names,regs)); ports=[]
    def prop(body,name):
        m=re.search(re.escape(name)+r'\s*=\s*<([^>]+)>',body)
        assert m,name
        return m[1].split()
    for name,body in nodes.items():
        if '{' in body or 'qcom,qport' not in body: continue
        fabric=prop(body,'qcom,bus-dev')[0].removeprefix('&')
        f=nodes[fabric]
        if prop(f,'qcom,bus-type')!=['1']: continue # BIMC has different register formula
        resource=re.search(r'qcom,base-name\s*=\s*"([^"]+)"',f)[1]
        base,size=resources[resource]
        offset=int(prop(f,'qcom,base-offset')[0],0)
        stride=int(prop(f,'qcom,qos-off')[0],0)
        for port in prop(body,'qcom,qport'):
            pa=base+offset+int(port,0)*stride+12
            assert base<=pa<base+size
            ports.append({'node':name,'fabric':fabric,'resource':resource,'qport':int(port,0),'MODE_pa':hex(pa),'ap_owned':'qcom,ap-owned;' in body})
    owners=[p for p in ports if p['MODE_pa']==hex(0x58f00c)]
    assert len(owners)==1 and owners[0]['node']=='mas_venus' and owners[0]['ap_owned'],owners
    return ports

def fixtures(source):
    assert topology(source)
    # SNOC and MMSS share a physical base; both must be checked.
    for fabric in ['fab_snoc_mm','fab_snoc']:
        extra='test_alias: test-alias {qcom,qport=<8>;qcom,bus-dev=<&'+fabric+'>;};'
        try: topology(source+'\n'+extra)
        except AssertionError: pass
        else: raise AssertionError('physical alias admitted')
    match=re.search(r'mas_venus:.*?\{([^{}]*)\}',source,re.S)
    assert match and 'qcom,ap-owned;' in match[1]
    bad=source[:match.start(1)]+match[1].replace('qcom,ap-owned;', '')+source[match.end(1):]
    try: topology(bad)
    except AssertionError: pass
    else: raise AssertionError('missing AP attribution admitted')

p=argparse.ArgumentParser();p.add_argument('vendor',type=Path);p.add_argument('xnu',type=Path);p.add_argument('build_manifest',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
manifest=json.loads(a.build_manifest.read_text())
assert manifest['exit']==0 and manifest['source_commit']=='ed9bcded59a0ed1eae1f3b82020e3babc45355aa'
for rel,sha in manifest['changed_source_sha256'].items(): assert digest(a.xnu/rel)==sha,rel
assert digest(Path(manifest['kernel']))==manifest['kernel_sha256']
stock=a.vendor/'msm-bus/msm8953-bus.dtsi';ports=topology(stock.read_text());fixtures(stock.read_text())
review={
 'bsd/dev/sweet_keys.c':['ml_io_map_unmappable(pa & ~0x3fffULL, 0x4000, VM_WIMG_IO)','*(volatile uint32_t *)(base + off) = v;'],
 'bsd/dev/river_venus_fabric_test.h':['lck_mtx_assert(&ri_adsp_lock','lck_mtx_assert(&ri_rpm_lock','ri_venus_test_fabric_owns_window = false','ri_map(0x0058f00c)','ri_map(0x00418300)'],
 'bsd/dev/river_venus_power_test.h':['ri_map(0x0184c000)','static const unsigned offsets[RI_VENUS_BRANCHES] = {0x1c, 0x2c, 0x20, 0x24}','.writeMasked = ri_venus_gcc_domain_set','.write = ri_venus_gcc_clock_write','.branch = ri_venus_early_branch'],
 'bsd/dev/river_gpu.c':['#define GPU_PA\t\t0x01c00000','#define GPU_SIZE\t0x40000','*(volatile uint32_t *)(gr + reg * 4) = v;','ml_io_map_unmappable(GPU_PA, GPU_SIZE, VM_WIMG_IO)'],
 'iokit/Kernel/arm/SweetFramebuffer.cpp':['#if defined(RIVER)','fPhys = SWEET_EARLY_FB_PA;','#else\n\tPE_Video video;\n\ttopaz_modem_init();'],
 'iokit/Kernel/arm/SweetSurface.cpp':['IOMemoryDescriptor::withPhysicalAddress(phys, s->allocSize, kIODirectionInOut)'],
 'iokit/Kernel/arm/TopazModem.cpp':['map_phys(uint64_t pa, uint64_t size, bool wc)','uint64_t pa = ph[i].p_paddr & ~0x3fffull'],
 'bsd/dev/mem.c':['case 0:\n\t\t\treturn ENODEV;'],
}
evidence={}
for rel,needles in review.items():
    file=a.xnu/rel;t=file.read_text()
    for needle in needles: assert needle in t,(rel,needle)
    evidence[rel]={'sha256':digest(file),'anchors':[{'line':t[:t.index(n)].count('\n')+1,'text':n} for n in needles]}
for rel in ['iokit/Kernel/arm/RiverGPU.cpp','pexpert/pexpert/arm64/SWEET.h','bsd/conf/files','iokit/conf/files.arm64','osfmk/conf/files.arm64']:
    evidence[rel]={'sha256':digest(a.xnu/rel)}
# Inventory is evidence for human data-flow review, NOT a static alias analysis.
inventory=[]
for rel in review:
    for i,line in enumerate((a.xnu/rel).read_text().splitlines(),1):
        if re.search(r'\b(?:ri_map|ri_wr|g_wr|map_phys|ml_io_map\w*|withPhysicalAddress)\s*\(',line): inventory.append({'file':rel,'line':i,'text':line.strip()})
a.output.mkdir(parents=True,exist_ok=False)
(a.output/'mmio-review.json').write_text(json.dumps(inventory,indent=2)+'\n')
result={'passed_scoped_source_checks':True,'runtime_ownership_granted':False,'hardware_access':False,'native_build':False,'kernel_sha256':manifest['kernel_sha256'],'build_manifest_sha256':digest(a.build_manifest),'vendor_dts_sha256':digest(stock),'noc_ports':ports,'physically_unique_venus_mode':True,'negative_fixtures':['same-MMSS-port alias','cross-SNOC physical alias','missing AP attribution'],'reviewed_source':evidence,'limits':['DT AP-owned is stock Linux programming responsibility, not TZ/RPM exclusive ownership attestation.','Fixed GCC callback review excludes normal installed Venus provider as a MODE writer. Generic mapping primitives are not restricted capabilities.','No whole-program pointer/alias proof or privileged/GPU command containment proof. Mapping inventory requires human data-flow review.','Historical readback/ACK does not establish a current grant, no-DMA interval or writer serialization.','No trigger or authority binder is installed by this qualification.']}
(a.output/'report.json').write_text(json.dumps(result,indent=2)+'\n')
print('Exact manifest/kernel hash, physical NoC namespace and scoped indirect-writer anchors PASS; no runtime ownership granted')
