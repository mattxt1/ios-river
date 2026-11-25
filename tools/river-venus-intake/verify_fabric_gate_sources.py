#!/usr/bin/env python3
"""Pin RPM branch/domain records and execute only passive HAL read functions.
Arguments: VENDOR_SOURCE UNICORN_DIRECTORY OUTPUT_DIRECTORY.
"""
import hashlib,json,pathlib,re,struct,sys
from qualify_stock_rpm_dispatch import RPM,EXPECTED
from unicorn import UC_HOOK_MEM_WRITE

def block(text,name):
 a=text.index(name);a=text.index('{',a);b=a+1;n=1
 while n:n+=(text[b]=='{')-(text[b]=='}');b+=1
 return text[a:b]

def main():
 vendor,out=pathlib.Path(sys.argv[1]),pathlib.Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True)
 p=vendor/'stock-clock-handoff/rpm.mbn';d=p.read_bytes();assert hashlib.sha256(d).hexdigest()==EXPECTED;e=RPM(d)
 def voff(a):
  if 0<=a<0x20194:return a+0x3000
  if 0x90000<=a<0x97b00:return a-0x90000+0x23194
  raise ValueError('unbacked RPM address')
 def word(a):return struct.unpack_from('<I',d,voff(a))[0]
 def named(name):
  candidates=[]
  for match in re.finditer(re.escape(name.encode()+b'\0'),d):
   pos=match.start();va=pos-0x3000 if 0x3000<=pos<0x23194 else pos-0x23194+0x90000
   for q in range(0x23194,0x2ac94-28,4):
    if struct.unpack_from('<I',d,q)[0]==va:
     a=q-0x23194+0x90000
     if word(a+20)==0x93298:candidates.append(a)
  assert len(candidates)==1,(name,candidates);return candidates[0]
 def domain_for(node):
  found=[]
  for q in range(0x23194,0x2ac94-20,4):
   a=q-0x23194+0x90000
   if word(a+4)==node and 1<=word(a+8)<=8:
    ops=word(a+12)
    if 0x90000<=ops<0x97b00 and word(ops+4)==0x4f69:found.append(a)
  assert len(found)==1,found;return found[0]
 names=['gcc_sys_mm_noc_axi_clk','gcc_bimc_ddr_ch0_clk'];expected=[(0x937e0,0x93834,0x3d008,0x3d000),(0x933b4,0x933ec,0x32034,0x32024)];nodes={}
 for name,(wantnode,wantdomain,cbcr,cmd) in zip(names,expected):
  n=named(name);domain=domain_for(n);assert(n,domain,word(n+4),word(domain))==(wantnode,wantdomain,cbcr,cmd)
  assert word(n+12)==0 and word(n+16)==0 and word(word(n+20)+8)==0x4fff and word(word(n+20)+12)==0x5021
  nodes[name]={'RPM_branch':n,'RPM_domain':domain,'CBCR_offset':cbcr,'CMD_offset':cmd,'CFG_offset':cmd+4,'branch_ops':word(n+20),'domain_ops':word(domain+12),'mux_map':word(word(domain+12)+8)}
 # Independent AP-header anchors verify that the RPM offsets use this GCC
 # register layout, not a similarly named peripheral/register block.
 anchors={}
 for name,macro in [('gcc_prng_ahb_clk','PRNG_AHB_CBCR'),('gcc_qdss_dap_clk','QDSS_DAP_CBCR')]:
  n=named(name);src=(vendor/'msm-clocks-hwio-8953.h').read_text();m=re.search(r'^#define\s+'+macro+r'\s+(0x[0-9A-Fa-f]+)',src,re.M);assert m and word(n+4)==int(m[1],16);anchors[name]=word(n+4)
 dts=(vendor/'msm8953.dtsi').read_text();gcc=block(dts[dts.rindex('clock_gcc: qcom,gcc@1800000 {'):],'clock_gcc: qcom,gcc@1800000 {');assert re.search(r'reg\s*=\s*<0x1800000 0x80000>',gcc)
 bus=(vendor/'msm-bus/msm8953-bus.dtsi').read_text()
 for n in ['fab_snoc_mm:','fab_bimc:','mas_venus:','mas_snoc_bimc_2:']:
  b=block(bus,n);assert 'qcom,node-qos-clks' not in b and 'bus_qos_clk' not in b
 assert bus.count('qcom,node-qos-clks')==1 and 'qcom,node-qos-clks' in block(bus,'fab_pcnoc:')
 assert 'clk_sysmmnoc_msmbus_clk' in block(bus,'fab_snoc_mm:') and 'clk_bimc_msmbus_clk' in block(bus,'fab_bimc:')
 ap=(vendor/'clock-local2.c').read_text()
 for token in ['#define CMD_RCGR_ROOT_STATUS_BIT\tBIT(31)','#define CMD_RCGR_CONFIG_UPDATE_BIT\tBIT(0)','#define CBCR_BRANCH_OFF_BIT\t\tBIT(31)','#define CBCR_BRANCH_ENABLE_BIT\t\tBIT(0)','BRANCH_NOC_FSM_ON_VAL']:
  assert token in ap,token
 fabric=(vendor/'msm-bus/msm_bus_fabric_adhoc.c').read_text();assert 'clk_prepare_enable(nclk->clk)' in fabric and 'msm_bus_enable_node_qos_clk(node_dev)' in fabric
 # Fake emulated GCC window only; the original passive functions receive
 # records whose relative register offsets have been translated by DTS base.
 e.u.mem_map(0x1800000,0x80000);reads=[]
 def access(u,kind,address,size,value,data):
  if 0x1800000<=address<0x1880000:
   assert kind!=17,'emulated GCC write';reads.append(address)
 e.u.hook_add(UC_HOOK_MEM_WRITE,access)
 cases=0
 for name,x in nodes.items():
  node,domain=x['RPM_branch'],x['RPM_domain'];cbcr=0x1800000+x['CBCR_offset'];cmd=0x1800000+x['CMD_offset'];e.w(node+4,cbcr);e.w(domain,cmd)
  for v in [0,1,2,0x20000001,0x10000001,0x80000000,0x80000001,0xffffffff]:
   e.w(cbcr,v);reads.clear();assert e.call(0x5020,node)==(0 if v&0x80000000 else 1) and e.r(cbcr)==v;cases+=1
   reads.clear();assert e.call(0x4ffe,node)==(v&1) and e.r(cbcr)==v;cases+=1
  mp=x['mux_map'];mux={}
  for i in range(16):
   src,sel=word(mp+8*i),word(mp+8*i+4)
   if not src:break
   mux[sel]=src
  x['source_enum_by_mux']=mux
  e=RPM(d);e.u.mem_map(0x1800000,0x80000);e.w(domain,cmd);e.u.hook_add(UC_HOOK_MEM_WRITE,access)
  for sel in range(8):
   for hid in range(32):
    e.w(cmd+4,(sel<<8)|hid);reads.clear()
    try:e.call(0x4f68,domain,0xb0000)
    except Exception as exc:raise RuntimeError(f"{name} sel={sel} hid={hid} domain={domain:x}") from exc
    assert e.r(cmd+4)==(sel<<8)|hid and e.r(0xb0000)==mux.get(sel,0)
    assert e.r(0xb0004)==(hid+1 if sel in mux else 0);cases+=1
  x['physical_CMD']=cmd;x['physical_CFG']=cmd+4;x['physical_CBCR']=cbcr
 observer=pathlib.Path(__file__).with_name('river_venus_fabric_live_observer.h').read_text()
 for forbidden in ['ri_wr(', 'river_scm(', 'ri_rpm_request_locked(', 'delay(']:assert forbidden not in observer
 paths=[p,vendor/'msm8953.dtsi',vendor/'msm-clocks-hwio-8953.h',vendor/'clock-local2.c',vendor/'msm-bus/msm8953-bus.dtsi',vendor/'msm-bus/msm_bus_fabric_adhoc.c',pathlib.Path(__file__),pathlib.Path(__file__).with_name('river_venus_fabric_live_observer.h')]
 report={'passed':True,'passive_original_HAL_cases':cases,'nodes':nodes,'independent_AP_header_anchors':anchors,'extra_target_qos_clock_lease':False,'GCC_clock_enable_independent_reads_in_source':True,'all_suspend_states_access_claimed':False,'rate_Hz_inferred':False,'hardware_access':False,'emulated_GCC_writes':0,'hashes':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in paths}}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS',cases,'original passive HAL cases; two exact branch/domain links; GCC anchors; no hidden target QoS clocks')
if __name__=='__main__':main()
