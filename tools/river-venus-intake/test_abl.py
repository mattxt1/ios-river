#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,importlib.util,json,struct,subprocess,sys,ast
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('dtb',type=Path);p.add_argument('boot_image',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);f=Path(__file__).resolve().parent
sp=importlib.util.spec_from_file_location('prepare_qualification',f/'prepare_qualification.py');m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
data=a.boot_image.read_bytes();prepared,report=m.prepare(data);prepared2,report2=m.prepare(data);assert prepared==prepared2 and report==report2
assert not report['kernel_segments_changed'] and not report['bootargs_changed']
ao,asz=struct.unpack_from('<QQ',prepared,0x20);tree=prepared[ao:ao+asz];(a.output/'qualified-slot.adt').write_bytes(tree);(a.output/'payload-change-proof.json').write_text(json.dumps(report,indent=2)+'\n')
# Reuse independent synthetic FDT source fixtures; no hardware data fabricated.
source=(f/'test_reservation.py').read_text();tree_ast=ast.parse(source);fixture_node=next(n for n in tree_ast.body if isinstance(n,ast.FunctionDef) and n.name=='fixture');scope={'struct':struct};exec(compile(ast.Module(body=[fixture_node],type_ignores=[]),'<FDT fixtures>','exec'),scope)
fixture_paths=[]
for name,kwargs in [('clear',{}),('reg_collision',{'conflict':True}),('memreserve_collision',{'memreserve':True})]:
 path=a.output/(name+'.dtb');path.write_bytes(scope['fixture'](**kwargs));fixture_paths.append(path)
# Header-only portable probe, actual base FDT and actual0377 ADT with one slot.
c=r'''
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>
#include <string.h>
#include "abl_probe.h"
static unsigned char*readfile(const char*name,size_t*n){FILE*f=fopen(name,"rb");assert(f);assert(!fseek(f,0,SEEK_END));long s=ftell(f);assert(s>0&&s<RVP_LIMIT);rewind(f);unsigned char*d=malloc((size_t)s);assert(d&&fread(d,1,(size_t)s,f)==(size_t)s);fclose(f);*n=(size_t)s;return d;}
int main(int argc,char**argv){assert(argc==6);unsigned cases=0;size_t n,asz;unsigned char*d=readfile(argv[1],&n),*adt=readfile(argv[2],&asz);uint32_t r[16];
 rvp_probe(d,n,r);assert(r[0]==RVP_MAGIC&&r[1]==1&&r[2]==64&&r[3]==0&&r[13]==1&&r[5]==0&&r[7]==0&&r[14]==0&&r[15]==0);cases++;
 printf("base FDT: total=%u fixed=%u collisions=%u dynamic=%u tokens=%u RAMcovers=%u complete=%u geometry=%u reserved=%u\n",r[4],r[6],r[7],r[8],r[9],r[5],r[13],r[14],r[15]);
 for(size_t len=0;len<n;len++){rvp_probe(d,len,r);assert(!r[13]&&!r[14]);cases++;}
 for(int arg=3;arg<argc;arg++){size_t size;unsigned char*input=readfile(argv[arg],&size);rvp_probe(input,size,r);assert(r[13]&&r[5]&&r[15]==0);if(arg==3)assert(r[7]==0&&r[14]==1);else assert(r[7]>0&&r[14]==0);free(input);cases++;}
 rvp_probe(NULL,0,r);assert(!r[13]);cases++;
 unsigned char *copy=malloc(n);assert(copy);memcpy(copy,d,n);copy[8]=0xff;rvp_probe(copy,n,r);assert(!r[13]);cases++;
 memcpy(copy,d,n);memset(copy+12,0,4);rvp_probe(copy,n,r);assert(!r[13]);cases++;
 rvp_probe(d,n,r);unsigned char*original=malloc(asz);assert(original);memcpy(original,adt,asz);
 for(size_t len=0;len<asz;len++){unsigned char*x=malloc(asz);assert(x);memcpy(x,original,asz);assert(!rvp_patch_adt(x,(uint32_t)len,r)&&!memcmp(x,original,asz));free(x);cases++;}
 assert(rvp_patch_adt(adt,(uint32_t)asz,r));size_t changed=0;for(size_t i=0;i<asz;i++)if(adt[i]!=original[i])changed++;
 assert(changed>0&&changed<=64);unsigned char *saved=malloc(asz);assert(saved);memcpy(saved,adt,asz);assert(!rvp_patch_adt(adt,(uint32_t)asz,r)&&!memcmp(saved,adt,asz));cases+=2;
 assert(!rvp_patch_adt(NULL,(uint32_t)asz,r)&&!rvp_patch_adt(original,(uint32_t)asz,NULL));cases+=2;
 printf("%u actual-FDT/ADT probe cases pass\n",cases);
 free(d);free(copy);free(adt);free(original);free(saved);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(f),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test'),str(a.dtb),str(a.output/'qualified-slot.adt'),*[str(p) for p in fixture_paths]],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'result.txt').write_text(r.stdout)
manifest={'passed':True,'stdout':r.stdout.strip(),'sanitizers':['address','undefined'],'payload_change_proof':report,'native_build':False,'device_access':False,'proposed_RAM_access':False,'PAS_allowed':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [f/'abl_probe.h',f/'prepare_qualification.py',Path(__file__),a.dtb]}}
(a.output/'report.json').write_text(json.dumps(manifest,indent=2)+'\n')
