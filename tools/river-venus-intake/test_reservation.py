#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,importlib.util,json,struct,subprocess,sys
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('base_dtb',type=Path);p.add_argument('boot_image',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
f=Path(__file__).resolve().parent;repo=f.parents[1];spec=importlib.util.spec_from_file_location('reservation',f/'reservation.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
base=a.base_dtb.read_bytes();assert hashlib.sha256(base).hexdigest()=='565413f7e12b5d00e4a97da6fe3a5f4656c22b8ca6592637a9b2047a0587a061'
r=m.compare(base);assert not r['declared_RAM_covers_proposal'] and not r['reservation_established'] and not r['fixed_reservation_collisions'];assert r['live_ABL_overlay_still_required'];cases=1
# Deterministic saved output, including exact unchanged0377 payload geometry.
boot=a.boot_image.read_bytes();g=m.payload_geometry(boot);assert g['input_sha256']=='7d1d76f1abc47a8e2cdab7aafaa956a84a44fc7f3b4cbf7c751211af4a31da65' and g['source_geometry_clear'] and g['top_of_kernel_data']==0x1b624000
r['payload_comparison']=g;encoded=json.dumps(r,sort_keys=True,indent=2)+'\n';assert encoded==json.dumps(dict(m.compare(base),payload_comparison=m.payload_geometry(boot)),sort_keys=True,indent=2)+'\n';(a.output/'comparison.json').write_text(encoded);cases+=1
# Minimal well-formed FDT fixtures with explicit memory and reserved range.
def fixture(conflict=False,memreserve=False,cell=2):
 strings=b'';offsets={}
 def prop(name,value):
  nonlocal strings
  if name not in offsets:offsets[name]=len(strings);strings+=name.encode()+b'\0'
  return struct.pack('>III',3,len(value),offsets[name])+value+b'\0'*((-len(value))%4)
 def node(name,body):
  n=name.encode()+b'\0';return struct.pack('>I',1)+n+b'\0'*((-len(n))%4)+body+struct.pack('>I',2)
 reg=lambda a,b:struct.pack('>QQ',a,b)
 memory=node('memory',prop('device_type',b'memory\0')+prop('reg',reg(0x10000000,0xf0000000)))
 fixed=node('existing',prop('reg',reg(0x80000000 if conflict else 0x81800000,0x100000))+prop('no-map',b''))
 dynamic=node('venus_region@0',prop('size',struct.pack('>Q',0x800000)))
 reserved=node('reserved-memory',prop('#address-cells',struct.pack('>I',cell))+prop('#size-cells',struct.pack('>I',2))+prop('ranges',b'')+fixed+dynamic)
 structure=node('',prop('#address-cells',struct.pack('>I',2))+prop('#size-cells',struct.pack('>I',2))+memory+reserved)+struct.pack('>I',9)
 reserve=(reg(0x80000000,0x1000) if memreserve else b'')+b'\0'*16;os=40+len(reserve);ot=os+len(structure);total=ot+len(strings)
 return struct.pack('>10I',0xd00dfeed,total,os,ot,40,17,16,0,len(strings),len(structure))+reserve+structure+strings
for conflict,memreserve in [(False,False),(True,False),(False,True)]:
 d=fixture(conflict,memreserve);result=m.compare(d);assert result['declared_RAM_covers_proposal'];assert bool(result['fixed_reservation_collisions'])==(conflict or memreserve);assert not result['PAS_allowed'];cases+=1
for i in range(len(fixture())):
 try:m.compare(fixture()[:i]);raise AssertionError('accepted truncated FDT')
 except ValueError:cases+=1
try:m.compare(fixture(cell=3));raise AssertionError('unsupported cells accepted')
except ValueError:cases+=1
# Zero-fuzz both inactive patches, without editing either source/build tree.
target=a.output/'source';(target/'shim-river').mkdir(parents=True);(target/'osfmk/arm64').mkdir(parents=True)
(target/'shim-river/loader.c').write_bytes((repo/'shim-river/loader.c').read_bytes())
part=(repo/'xnu/patches/0205-river-ram-around-carveouts.patch').read_text().split('+++ b/osfmk/arm64/river_phys.h\n')[1].split('diff --git')[0];old=''.join(x[1:] for x in part.splitlines(True) if x.startswith('+'))
(target/'osfmk/arm64/river_phys.h').write_text(old);(a.output/'old_phys.h').write_text(old)
for patch in [f/'shim-reservation.patch',repo/'xnu/candidates/river-venus-explicit-ram-reservation.patch']:
 subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(target)],input=patch.read_text(),text=True,capture_output=True,check=True)
shim=(target/'shim-river/loader.c').read_text();kernel=(target/'osfmk/arm64/river_phys.h').read_text()
assert '#define RIVER_PHYS_HOLES 3' in kernel and '{ 0x80000000ULL, 0x80800000ULL }' in kernel
assert 'rv_payload_range' in shim and shim.index('return "reserved payload destination"')<shim.index('copy64(dst,')
# Compile actual patched shim preflight prefix, ending before any physical copy/jump.
cut=shim.index('\n\tfor (uint32_t i = 0; i < p->nsegs; i++) {\n\t\tconst struct payload_seg *s = &p->segs[i];\n\t\tuintptr_t dst =')
prefix=shim[:cut]+'\n return 0;\n}\n'
# Replace declarations/includes only; actual loader validation code is unchanged.
prefix=prefix.replace('#include "console.h"','').replace('#include "../shim/fdt.h"','').replace('#include "loader.h"','').replace('#include "venus_reservation.h"','#include "reservation.h"')
stubs='''#include <stddef.h>\n#include <assert.h>\n#include <stdio.h>\n#include <string.h>\n#include <stdint.h>\n#include <stdlib.h>\nstatic int fdt_chosen_u64(uintptr_t a,const char*b,uint64_t*c){return 0;}\nstatic void con_hex2(const char*a,const char*b,uint32_t c,const char*d,uint32_t e){}\nstatic void con_hex(const char*a,uint64_t b){}\n'''
main=r'''
#define RIVER 1
#define river_phys_hole old_hole
#define river_phys_holes old_holes
#include "old_phys.h"
#undef river_phys_hole
#undef river_phys_holes
#undef _ARM64_RIVER_PHYS_H_
#undef RIVER_PHYS_HOLES
#include "source/osfmk/arm64/river_phys.h"
int main(int argc,char**argv){unsigned cases=0;
 uint64_t points[]={0,0x17ffffff,0x18000000,0x7fffffff,0x80000000,0x807fffff,0x80800000,0x817fffff,0x81800000,0x913fffff,0x91400000,0xeefa0000,0xef0c0000,0xffffffff,UINT64_MAX};
 uint64_t sizes[]={0,1,4,8,0x4000,0x800000,0x10000000,UINT64_MAX};
 for(unsigned a=0;a<sizeof(points)/8;a++)for(unsigned b=0;b<sizeof(sizes)/8;b++){
  __uint128_t end=(__uint128_t)points[a]+sizes[b];bool valid=sizes[b]&&points[a]>=0x18000000&&end<=0x100000000ULL;
  uint64_t holes[][2]={{0x80000000,0x80800000},{0x81800000,0x91400000},{0xeefa0000,0xef0c0000}};
  for(unsigned i=0;i<3;i++)if(points[a]<holes[i][1]&&end>holes[i][0])valid=false;
  assert(rv_payload_range(points[a],sizes[b])==valid);cases++;
 }
 for(uint64_t pa=0x80000000;pa<0x80800000;pa+=0x4000){assert(!old_hole(pa)&&river_phys_hole(pa));cases++;}
 assert(!river_phys_hole(0x7fffffff)&&!river_phys_hole(0x80800000)&&river_phys_hole(0x81800000));cases++;
 union{uint64_t alignment;unsigned char data[1024];} b={0};struct payload*p=(struct payload*)b.data;
 memcpy(p->magic,"SWEETXNU",8);p->version=1;p->nsegs=1;p->virt_base=0x100000000ULL;p->entry_va=p->virt_base;p->kernel_end=p->virt_base+0x4000;p->phys_base=0x18000000;p->mem_size=0xe8000000;p->adt_off=768;p->adt_size=32;p->segs[0]=(struct payload_seg){p->virt_base,0x4000,736,8};
 assert(!loader_boot((uintptr_t)b.data,(uintptr_t)b.data+1024));cases++;
 p->segs[0].vmaddr=p->virt_base+(RV_VENUS_BASE-p->phys_base);assert(loader_boot((uintptr_t)b.data,(uintptr_t)b.data+1024));cases++;
 p->segs[0].vmaddr=p->virt_base;p->segs[0].file_off=1024;assert(loader_boot((uintptr_t)b.data,(uintptr_t)b.data+1024));cases++;
 p->segs[0].file_off=736;assert(loader_boot((uintptr_t)b.data,(uintptr_t)b.data+16));cases++;
 p->kernel_end=p->virt_base+RV_VENUS_BASE-p->phys_base;assert(loader_boot((uintptr_t)b.data,(uintptr_t)b.data+1024));cases++;
 if(argc==2){FILE*in=fopen(argv[1],"rb");assert(in);assert(!fseek(in,0,SEEK_END));long length=ftell(in);assert(length>48&&length<38*1024*1024);rewind(in);unsigned char*blob=malloc((size_t)length);assert(blob&&fread(blob,1,(size_t)length,in)==(size_t)length);fclose(in);uint32_t ks,rs,page;memcpy(&ks,blob+8,4);memcpy(&rs,blob+16,4);memcpy(&page,blob+36,4);assert(page>=2048&&page<=65536);size_t off=page+((ks+page-1)&~(page-1));assert(off+rs<=(size_t)length);assert(!loader_boot((uintptr_t)(blob+off),(uintptr_t)(blob+off+rs)));free(blob);cases++;}
 printf("%u actual-shim-preflight/reservation cases pass\n",cases);
}
'''
(a.output/'test.c').write_text(stubs+prefix+main)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(f),'-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
cresult=subprocess.run([str(a.output/'test'),str(a.boot_image)],capture_output=True,text=True,check=True);print(cresult.stdout.strip());print(cases,'FDT/source cases pass')
report={'passed':True,'FDT_source_cases':cases,'C_stdout':cresult.stdout.strip(),'C_oracle':'actual patched shim loader_boot preflight, truncated before physical writes; actual old/new river_phys.h','sanitizers':['address','undefined'],'native_build':False,'device_access':False,'PAS_allowed':False,'live_ABL_FDT_verified':False,'repeatable_comparison_sha256':hashlib.sha256(encoded.encode()).hexdigest(),'patch_fuzz':0,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [f/'reservation.h',f/'reservation.py',f/'shim-reservation.patch',f/'build_reservation_candidates.py',Path(__file__),repo/'xnu/candidates/river-venus-explicit-ram-reservation.patch',repo/'shim-river/loader.c',a.base_dtb]}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
