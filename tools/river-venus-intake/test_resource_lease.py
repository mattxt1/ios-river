#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);f=Path(__file__).resolve().parent
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "resource_lease.h"
int main(void){unsigned cases=0;
 for(unsigned i=0;i<32;i++){
  uint32_t owner=1u<<i;struct vrl_resource r={0};assert(vrl_acquire(&r,owner,80)==VRL_REFUSED&&!r.owners);cases++;
  r.provider_contract=true;r.baseline_on=r.on=true;r.requirement=80;
  assert(vrl_acquire(&r,owner,80)==VRL_BORROW);assert(vrl_acquire(&r,owner,80)==VRL_REFUSED);assert(vrl_release(&r,owner,false)==VRL_NO_CHANGE&&r.on&&r.baseline_on);cases++;
  r=(struct vrl_resource){.provider_contract=true};assert(vrl_acquire(&r,owner,114)==VRL_ENABLE&&!r.owners);
  assert(vrl_complete(&r,VRL_ENABLE,true)&&r.on&&r.owners==owner);assert(vrl_release(&r,owner,false)==VRL_REFUSED);
  assert(vrl_release(&r,owner,true)==VRL_DISABLE);assert(vrl_complete(&r,VRL_DISABLE,true)&&!r.on&&!r.owners);cases++;
  r=(struct vrl_resource){.provider_contract=true};assert(vrl_acquire(&r,owner,114)==VRL_ENABLE);assert(vrl_complete(&r,VRL_ENABLE,false)&&r.poisoned);assert(vrl_acquire(&r,owner,114)==VRL_QUARANTINED);assert(!vrl_complete(&r,VRL_ENABLE,true));cases++;
 }
 /* VIDC + PIL alias the parent GDSC, not independent hardware enables. */
 for(unsigned first=0;first<2;first++){
  struct vrl_resource r={.provider_contract=true};assert(vrl_acquire(&r,1,0)==VRL_ENABLE&&vrl_complete(&r,VRL_ENABLE,true));
  assert(vrl_acquire(&r,2,0)==VRL_BORROW&&r.owners==3);assert(vrl_release(&r,first?2:1,true)==VRL_NO_CHANGE&&r.on);
  assert(vrl_release(&r,first?1:2,true)==VRL_DISABLE&&vrl_complete(&r,VRL_DISABLE,true)&&!r.on);cases++;
 }
 struct vrl_resource r={.provider_contract=true,.baseline_on=true,.on=true,.requirement=80},saved=r;
 assert(vrl_acquire(&r,1,160)==VRL_REFUSED&&!memcmp(&r,&saved,sizeof(r)));cases++;
 assert(vrl_acquire(&r,3,80)==VRL_REFUSED&&vrl_acquire(&r,0,80)==VRL_REFUSED);cases+=2;
 r=(struct vrl_resource){.provider_contract=true};assert(vrl_acquire(&r,1,0)==VRL_ENABLE);saved=r;assert(vrl_acquire(&r,2,0)==VRL_REFUSED&&!memcmp(&r,&saved,sizeof(r)));assert(vrl_release(&r,1,true)==VRL_REFUSED);cases+=2;
 assert(vrl_complete(&r,VRL_ENABLE,true));assert(vrl_release(&r,1,true)==VRL_DISABLE);assert(vrl_complete(&r,VRL_DISABLE,false)&&r.poisoned&&r.on&&r.owners==1);assert(vrl_complete(&r,VRL_ENABLE,true)==false);cases++;
 printf("%u resource-lease cases pass\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(f),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
report={'passed':True,'stdout':r.stdout.strip(),'scope':'serialized unwired resource-decision component only','hardware_access':False,'provider_registered_on_River':False,'native_build':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [f/'resource_lease.h',Path(__file__)]}};(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
