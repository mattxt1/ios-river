#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
source=a.source/'smmu/io-pgtable-arm.c';stock=source.read_text()
def extract(name):
 m=re.search(r'^static (?:int|arm_lpae_iopte) '+name+r'\(',stock,re.M);assert m,name
 start=m.start();brace=stock.index('{',start);depth=1;i=brace+1
 while depth:depth+=(stock[i]=='{')-(stock[i]=='}');i+=1
 return stock[start:i]+'\n'
names=['ARM_LPAE_MAX_ADDR_BITS','ARM_LPAE_MAX_LEVELS','ARM_LPAE_PTE_nG','ARM_LPAE_PTE_AP_PRIV_RW','ARM_LPAE_PTE_AP_RW','ARM_LPAE_PTE_AP_PRIV_RO','ARM_LPAE_PTE_AP_RO','ARM_LPAE_PTE_ATTRINDX_SHIFT','ARM_LPAE_MAIR_ATTR_IDX_DEV','ARM_LPAE_MAIR_ATTR_IDX_CACHE','ARM_LPAE_MAIR_ATTR_IDX_UPSTREAM','ARM_LPAE_PTE_HAP_FAULT','ARM_LPAE_PTE_HAP_READ','ARM_LPAE_PTE_HAP_WRITE','ARM_LPAE_PTE_MEMATTR_DEV','ARM_LPAE_PTE_MEMATTR_OIWB','ARM_LPAE_PTE_MEMATTR_NC','ARM_LPAE_PTE_XN','ARM_LPAE_PTE_VALID','ARM_LPAE_PTE_NS','ARM_LPAE_PTE_TYPE_PAGE','ARM_LPAE_PTE_TYPE_BLOCK','ARM_LPAE_PTE_AF','ARM_LPAE_PTE_SH_OS']
constants='\n'.join(next(l for l in stock.splitlines() if re.match(r'#define\s+'+n+r'\s',l)) for n in names)+'\n'
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include "ns_dma_plan.h"
typedef uint64_t arm_lpae_iopte;typedef uint64_t phys_addr_t;
/* Distinct mock Linux permission flag values exercise the exact named branches. */
enum {IOMMU_READ=1,IOMMU_WRITE=2,IOMMU_PRIV=4,IOMMU_MMIO=8,IOMMU_CACHE=16,IOMMU_USE_UPSTREAM_HINT=32,IOMMU_NOEXEC=64};
enum {ARM_64_LPAE_S1,ARM_32_LPAE_S1};
#define IO_PGTABLE_QUIRK_ARM_NS 1
#define BUG_ON(c) assert(!(c))
static const bool suppress_map_failures=true;
struct io_pgtable_cfg {unsigned quirks;};struct io_pgtable {int fmt;struct io_pgtable_cfg cfg;};
struct arm_lpae_io_pgtable {struct io_pgtable iop;unsigned pg_shift;};
#define pfn_to_iopte(pfn,d) (((pfn)<<(d)->pg_shift)&((1ULL<<ARM_LPAE_MAX_ADDR_BITS)-1))
static void __arm_lpae_set_pte(arm_lpae_iopte*p,arm_lpae_iopte v,struct io_pgtable_cfg*c){(void)p;(void)v;(void)c;assert(0);}
static void iopte_tblcnt_add(arm_lpae_iopte*p,unsigned n){(void)p;(void)n;assert(0);}
'''+constants+extract('arm_lpae_prot_to_pte')+extract('arm_lpae_init_pte')+r'''
static struct vnd_contract good(void){return (struct vnd_contract){true,true,true,true,true,true,true,1u<<12,40};}
int main(void){unsigned cases=0;uint64_t seed=45;struct vns_result candidate={.status=VNS_CANDIDATE,.cb=3,.selected_count=7};struct vnd_plan p;
 for(unsigned n=0;n<100000;n++){
  seed=seed*6364136223846793005ULL+1;uint64_t pa=(seed&((1ULL<<40)-1))&~4095ULL,bytes=(1+(n%64))*4096ULL;if(pa+bytes>(1ULL<<40))pa-=bytes;
  struct vnd_request q={.iova=0x79000000+((seed>>32)%65536)*4096,.pa=pa,.bytes=bytes,.backing_start=pa,.backing_bytes=bytes,.writable=n&1,.cacheable=n&2,.privileged=n&4};assert(vnd_make_plan(candidate,good(),q,&p)&&!p.installed&&p.cb==3&&p.pages==bytes/4096);
  struct arm_lpae_io_pgtable data={.iop={.fmt=ARM_64_LPAE_S1},.pg_shift=12};int flags=IOMMU_READ|IOMMU_NOEXEC|(q.writable?IOMMU_WRITE:0)|(q.cacheable?IOMMU_CACHE:0)|(q.privileged?IOMMU_PRIV:0);arm_lpae_iopte prot=arm_lpae_prot_to_pte(&data,flags);
  for(unsigned j=0;j<2;j++){uint64_t idx=j?p.pages-1:0,ours=0,ref=0;assert(vnd_leaf(&p,idx,&ours));assert(!arm_lpae_init_pte(&data,(unsigned long)(q.iova+idx*4096),q.pa+idx*4096,prot,3,&ref,NULL,false));assert(ours==ref);}
  cases++;
 }
 struct vnd_request q={0x79000000,0x40000000,4096,0x40000000,4096,true,true,false};
 for(unsigned mask=0;mask<128;mask++){struct vnd_contract c=good();c.context_owned=mask&1;c.ns_aarch64_s1_4k_39_qualified=mask&2;c.cache_tlb_contract=mask&4;c.dma_quiesced=mask&8;c.iova_allocator_exclusive=mask&16;c.backing_pages_owned=mask&32;c.pte_attributes_qualified=mask&64;assert(vnd_make_plan(candidate,c,q,&p)==(mask==127));cases++;}
 struct vnd_request edge=q;edge.iova=0xa0fff000;assert(vnd_make_plan(candidate,good(),edge,&p));edge.pa=(1ULL<<40)-4096;edge.backing_start=edge.pa;assert(vnd_make_plan(candidate,good(),edge,&p));cases+=2;
 struct vnd_plan saved;memset(&p,0xa5,sizeof(p));memcpy(&saved,&p,sizeof(p));
 struct vnd_request bad=q;bad.iova=0x78fff000;assert(!vnd_make_plan(candidate,good(),bad,&p)&&!memcmp(&p,&saved,sizeof(p)));bad=q;bad.iova=0xa1000000;assert(!vnd_make_plan(candidate,good(),bad,&p));bad=q;bad.iova=0xa0fff000;bad.bytes=8192;bad.backing_bytes=8192;assert(!vnd_make_plan(candidate,good(),bad,&p));cases+=3;
 bad=q;bad.pa++;assert(!vnd_make_plan(candidate,good(),bad,&p));bad=q;bad.bytes=0;assert(!vnd_make_plan(candidate,good(),bad,&p));bad=q;bad.bytes=8192;assert(!vnd_make_plan(candidate,good(),bad,&p));bad=q;bad.pa=(1ULL<<40)-4096;bad.bytes=8192;bad.backing_start=bad.pa;bad.backing_bytes=8192;assert(!vnd_make_plan(candidate,good(),bad,&p));cases+=4;
 struct vnd_contract c=good();c.id2=0;assert(!vnd_make_plan(candidate,c,q,&p));c=good();c.pa_bits=49;assert(!vnd_make_plan(candidate,c,q,&p));candidate.status=VNS_UNAVAILABLE;assert(!vnd_make_plan(candidate,good(),q,&p));candidate.status=VNS_CANDIDATE;cases+=3;
 assert(vnd_make_plan(candidate,good(),q,&p));uint64_t leaf=123;assert(!vnd_leaf(&p,p.pages,&leaf)&&leaf==123);p.installed=true;assert(!vnd_leaf(&p,0,&leaf));cases+=2;
 printf("%u NS DMA cases pass;200000 exact stock leaf comparisons; no mapping or hardware\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'installed_mapping':False,'hardware_access':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [source,here/'ns_dma_plan.h',here/'ns_stream_select.h',Path(__file__)]}},indent=2)+'\n')
