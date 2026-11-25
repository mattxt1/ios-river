#!/usr/bin/env python3
import argparse,hashlib,json,pathlib,re,struct,subprocess
from bus_routes import resolve
p=argparse.ArgumentParser();p.add_argument('vendor',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=pathlib.Path(__file__).resolve().parent
route=resolve(a.vendor)['mas_crypto'];assert [x['label'] for x in route]==['mas_crypto','pcnoc_int_1','slv_pcnoc_snoc','mas_pcnoc_snoc','slv_snoc_bimc_1','mas_snoc_bimc_1','slv_ebi']
d=(a.vendor/'stock-clock-handoff/rpm.mbn').read_bytes();assert hashlib.sha256(d).hexdigest()=='ea18f7828917aa6af10f58cf6e7999bea363bd35c0f1e5369e9f0db3108fb605'
def off(va):
 if 0<=va<0x20194:return va+0x3000
 if 0x90000<=va<0x97b00:return va-0x90000+0x23194
 raise ValueError(hex(va))
def word(va):return struct.unpack_from('<I',d,off(va))[0]
records=[]
for name,node,domain,cmd,cbcr,muxes in [('gcc_pcnoc_ahb_clk',0x93400,0x93534,0x27000,0x2701c,[0,1,2,3,4]),('gcc_sys_noc_axi_clk',0x93848,0x938b8,0x26004,0x26020,[0,1,2,3]),('gcc_bimc_ddr_ch0_clk',0x933b4,0x933ec,0x32024,0x32034,[0,1,3,4])]:
 text=d[off(word(node)):];assert text.startswith(name.encode()+b'\0')
 assert word(node+4)==cbcr and word(node+20)==0x93298 and word(domain)==cmd and word(domain+4)==node
 ops=word(domain+12);assert word(ops+4)==0x4f69;mp=word(ops+8);sels=[]
 for i in range(16):
  src,sel=word(mp+8*i),word(mp+8*i+4)
  if not src:break
  sels.append(sel)
 assert sorted(sels)==muxes
 records.append({'name':name,'branch':hex(node),'domain':hex(domain),'CMD':hex(0x1800000+cmd),'CFG':hex(0x1800004+cmd),'CBCR':hex(0x1800000+cbcr),'muxes':muxes})
source_files=['msm-clocks-hwio-8953.h','clock-gcc-8953.c','clock-local2.c','msm-bus/msm8953-bus.dtsi','msm-bus/msm_bus_noc_adhoc.c','msm-bus/msm_bus_bimc_adhoc.c','subsys-pil-tz.c']
sources={n:(a.vendor/n).read_text() for n in source_files};hw=sources['msm-clocks-hwio-8953.h']
for macro,value in [('CRYPTO_CMD_RCGR',0x16004),('CRYPTO_CBCR',0x1601c),('CRYPTO_AXI_CBCR',0x16020),('CRYPTO_AHB_CBCR',0x16024),('PCNOC_USB3_AXI_CBCR',0x3f038),('GPLL0_MODE',0x21000),('APCS_CLOCK_BRANCH_ENA_VOTE',0x45004),('APCS_GPLL_ENA_VOTE',0x45000)]:
 match=re.search(r'^#define\s+'+macro+r'\s+(0x\w+)',hw,re.M);assert match and int(match[1],16)==value,macro
assert 'gpll0_main_div2_src_val\t\t4' in hw
bus=sources['msm-bus/msm8953-bus.dtsi']
def block(label):
 m=re.search(r'\b'+label+r'\s*:\s*[^{}]+\{',bus);assert m;j=m.end();level=1
 while level:level+=(bus[j]=='{')-(bus[j]=='}');j+=1
 return bus[m.end():j-1]
for label,port in [('mas_crypto',0),('mas_pcnoc_snoc',5),('mas_snoc_bimc_1',5)]:assert re.search(r'qcom,qport\s*=\s*<'+str(port)+r'>',block(label))
assert 'qcom,ap-owned;' in block('mas_crypto') and 'qcom,prio1 = <1>' in block('mas_crypto') and 'qcom,prio0 = <1>' in block('mas_crypto')
assert 'clk_gcc_pcnoc_usb3_axi_clk' in block('fab_pcnoc')
for label in ['fab_pcnoc','fab_snoc']:
 assert re.search(r'qcom,base-offset\s*=\s*<0x7000>',block(label))
 assert re.search(r'qcom,qos-off\s*=\s*<0x1000>',block(label))
for base,size in [('500000','12080'),('580000','16080'),('400000','5A000')]:assert re.search(r'<0x'+base+r'\s+0x'+size+r'>',bus)
expected=[int(row[key],16) for row in records for key in ['CMD','CFG','CBCR']]
expected += [0x1816004,0x1816008,0x181601c,0x1816020,0x1816024,0x1845004,0x1821000,0x1845000,0x183f038]
expected += [0x500000+0x7000+8,0x500000+0x7000+12,0x580000+0x7000+5*0x1000+8,0x580000+0x7000+5*0x1000+12,0x400000+0x8000+5*0x4000+0x300]
initializer=re.search(r'vcp_pa\[VCP_COUNT\]\s*=\s*\{([^}]+)\}',(here/'scm_crypto_path.h').read_text())[1]
assert [int(x,16) for x in re.findall(r'0x[0-9a-f]+',initializer)]==expected
for f in ['scm_crypto_path.h','river_scm_crypto_path_xnu.h']:(a.output/f).write_bytes((here/f).read_bytes())
c=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include "scm_crypto_path.h"
static unsigned ri_adsp_lock,ri_rpm_lock;
#define LCK_MTX_ASSERT_OWNED 1
#define EINVAL 22
#define ENOENT 2
#define EBUSY 16
typedef uintptr_t vm_offset_t;
static unsigned reads,maps,fail_read,fail_map,owner_calls,deny_owner,change_read;
static uint32_t words[VCP_COUNT];
static void lck_mtx_assert(void*l,unsigned flag){assert((l==&ri_adsp_lock||l==&ri_rpm_lock)&&flag==1);}
static vm_offset_t ri_map(vm_offset_t pa){maps++;if(maps==fail_map)return 0;return pa;}
static uint32_t ri_rd(vm_offset_t base,unsigned offset){uint32_t pa=(uint32_t)base+offset;unsigned k;for(k=0;k<VCP_COUNT&&vcp_pa[k]!=pa;k++){}assert(k<VCP_COUNT);reads++;uint32_t v=words[k];return reads==change_read?v^0x10000u:v;}
#include "river_scm_crypto_path_xnu.h"
static bool held(void*p){(void)p;owner_calls++;return owner_calls!=deny_owner;}
static bool rd(void*p,enum vcp_register reg,uint32_t*out){(void)p;if(reads+1==fail_read){reads++;return false;}*out=ri_rd(vcp_pa[reg]&~0x3fffu,vcp_pa[reg]&0x3fffu);return true;}
static struct vcp_io io={NULL,held,rd};
static void reset(void){reads=maps=owner_calls=fail_read=fail_map=deny_owner=change_read=0;memset(words,0,sizeof(words));words[VCP_APVOTE]=7;words[VCP_PLL]=1u<<30;words[VCP_CCFG]=0x113;words[VCP_CPRIO]=5;words[VCP_BKE]=0xff0f0000;ri_vcp_state=0;memset(&ri_vcp_record,0,sizeof(ri_vcp_record));}
static struct vcp_record observe(void){struct vcp_record r=vcp_observe(&io);assert(r.reads==reads);return r;}
int main(void){unsigned cases=0;reset();struct vcp_record r=observe();assert(r.phase==VCP_BORROWABLE&&reads==46&&owner_calls==4);cases++;
 for(unsigned n=1;n<=46;n++){reset();fail_read=n;r=observe();assert(r.phase==VCP_READ_FAILED&&reads==n);cases++;}
 for(unsigned n=1;n<=4;n++){reset();deny_owner=n;r=observe();assert(r.phase==VCP_OWNER_GATED);if(n==1)assert(!reads);cases++;}
 for(unsigned k=0;k<18;k++){reset();words[k]=0xffffffff;r=observe();if(k==VCP_PLL||k==VCP_PLLVOTE||k==VCP_APVOTE)assert(r.phase==VCP_BORROWABLE);else assert(r.phase!=VCP_BORROWABLE&&reads==18);cases++;}
 for(unsigned mask=0;mask<7;mask++){reset();words[VCP_APVOTE]=mask;r=observe();assert(r.phase==VCP_CRYPTO_VOTE_MISSING&&r.missing_crypto_votes==((~mask)&7u));cases++;}
 for(unsigned cfg=0;cfg<4;cfg++){reset();const uint32_t valid[]={0x413,0x113,0x10f,0x109};words[VCP_CCFG]=valid[cfg];r=observe();assert(r.phase==VCP_BORROWABLE);cases++;}
 for(unsigned field=VCP_CMODE;field<=VCP_SMODE;field+=2)for(unsigned mode=0;mode<4;mode++){reset();words[field]=mode;r=observe();assert((r.phase==VCP_BORROWABLE)==(mode==0||mode==2));cases++;}
 reset();words[VCP_BKE]|=1;r=observe();assert(r.phase==VCP_BKE_ACTIVE);cases++;
 for(unsigned priority=0;priority<16;priority++){reset();words[VCP_CPRIO]=priority;words[VCP_SPRIO]=15-priority;r=observe();assert(r.phase==VCP_BORROWABLE);cases++;}
 for(unsigned n=24;n<=46;n++){reset();change_read=n;r=observe();assert(r.phase!=VCP_BORROWABLE);cases++;}
 for(unsigned failure=1;failure<=9;failure++){reset();fail_map=failure;struct ri_vcp_port port={.current_pas_window_locked=held};assert(ri_scm_crypto_path_capture_locked(&port)==VCP_READ_FAILED&&maps==failure);unsigned prior_reads=reads,prior_maps=maps;struct vcp_record saved;assert(!ri_scm_crypto_path_cached(&saved));assert(ri_scm_crypto_path_capture_locked(&port)==VCP_READ_FAILED&&reads==prior_reads&&maps==prior_maps);cases++;}
 reset();struct ri_vcp_port port={.current_pas_window_locked=held};assert(ri_scm_crypto_path_cached(&r)==ENOENT);assert(ri_scm_crypto_path_capture_locked(&port)==VCP_BORROWABLE&&maps==9&&reads==46);assert(!ri_scm_crypto_path_cached(&r)&&r.phase==VCP_BORROWABLE);words[VCP_APVOTE]=0;assert(ri_scm_crypto_path_capture_locked(&port)==VCP_BORROWABLE&&maps==9&&reads==46);assert(sizeof(r)<=512);cases++;
 printf("%u fixed crypto path cases PASS; 9maps/46reads/0writes; immutable record %zu bytes\n",cases,sizeof(r));
}
'''
(a.output/'test.c').write_text(c);flags=['-Wall','-Wextra','-Werror'];subprocess.run(['xcrun','clang','-std=c11','-O1','-g',*flags,'-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);stdout=subprocess.check_output([str(a.output/'test')],text=True);print(stdout.strip())
arm='''typedef unsigned int uint32_t;typedef unsigned long vm_offset_t;typedef _Bool bool;
#define true 1
#define false 0
#define KERNEL 1
#define EINVAL 22
#define ENOENT 2
#define EBUSY 16
#define LCK_MTX_ASSERT_OWNED 1
extern unsigned ri_adsp_lock,ri_rpm_lock;extern void lck_mtx_assert(void*,unsigned);extern vm_offset_t ri_map(vm_offset_t);extern uint32_t ri_rd(vm_offset_t,unsigned);
'''+(here/'scm_crypto_path.h').read_text()+(here/'river_scm_crypto_path_xnu.h').read_text()+'''\nint emit(struct ri_vcp_port*p){return ri_scm_crypto_path_capture_locked(p);}int result(struct vcp_record*r){return ri_scm_crypto_path_cached(r);}
''';(a.output/'arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1',*flags,'-c',str(a.output/'arm64.c'),'-o',str(a.output/'arm64.o')],check=True)
symbols=subprocess.check_output(['xcrun','nm','-u',str(a.output/'arm64.o')],text=True);assert '_ri_rd' in symbols and '_ri_map' in symbols
for name in ['ri_wr','river_scm','ri_rpm_request','delay']:assert name not in symbols
files=[a.vendor/n for n in source_files]+[a.vendor/'stock-clock-handoff/rpm.mbn',here/'scm_crypto_path.h',here/'river_scm_crypto_path_xnu.h',pathlib.Path(__file__)]
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':stdout.strip(),'strict_arm64_compile':True,'RPM_records':records,'route':route,'hardware_access':False,'native_build':False,'writes':0,'RPM_requests':0,'clock_Hz_claimed':False,'cache_is_live_lease':False,'source_sha256':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in files}},indent=2)+'\n');print('Pinned route/RPM gate metadata + strict arm64 read-only native symbols PASS')
