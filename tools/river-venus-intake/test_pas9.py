#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);f=Path(__file__).resolve().parent
c=r'''
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "pas9_policy.h"
static const enum v9_action path[]={V9_ACQUIRE,V9_STAGE_MDT,V9_INIT_IMAGE,V9_MEM_SETUP,V9_STAGE_SEGMENTS,V9_AUTH_RESET,V9_SHUTDOWN,V9_CONFIRM_ACCESS,V9_CLEAR_STAGING,V9_RELEASE_RESOURCES};
int main(void){unsigned cases=0;
 for(unsigned mask=0;mask<512;mask++){struct v9_state s={0};assert(v9_begin(&s,mask)==(mask==255));assert(s.consumed==(mask==255));cases++;}
 struct v9_state s={0};assert(v9_begin(&s,255));for(unsigned i=0;i<10;i++){assert(s.action==path[i]);assert(!v9_begin(&s,255));assert(v9_result(&s,path[i],V9_RETURNED,0,0));cases++;}assert(s.action==V9_COMPLETE&&!s.failed);assert(!v9_result(&s,V9_COMPLETE,V9_RETURNED,0,0));cases++;
 for(unsigned pos=0;pos<10;pos++)for(unsigned kind=0;kind<3;kind++){
  s=(struct v9_state){0};assert(v9_begin(&s,255));for(unsigned i=0;i<pos;i++)assert(v9_result(&s,path[i],V9_RETURNED,0,0));
  assert(v9_result(&s,path[pos],kind==2?V9_COMPLETION_UNKNOWN:V9_RETURNED,kind==0?-17:0,kind==1?99:0));
  assert(s.failed&&s.first_status==(kind==0?-17:0)&&s.first_secure_result==(kind==1?99:0));
  if(kind==2||pos>=6)assert(s.action==V9_QUARANTINE);
  else if(pos>=2)assert(s.action==V9_SHUTDOWN);
  else assert(s.action==(pos==1?V9_CLEAR_STAGING:V9_RELEASE_RESOURCES));
  struct v9_state saved=s;
  assert(!v9_begin(&s,255));if(s.action==V9_QUARANTINE)assert(!v9_result(&s,V9_SHUTDOWN,V9_RETURNED,0,0)&&!memcmp(&s,&saved,sizeof(s)));
  if(kind!=2&&pos<6){
   while(s.action!=V9_COMPLETE){enum v9_action current=s.action;assert(v9_result(&s,current,V9_RETURNED,0,0));}
   assert(s.first_status==saved.first_status&&s.first_secure_result==saved.first_secure_result);
  }cases++;
 }
 /* A later cleanup error cannot replace original failure or release resources. */
 s=(struct v9_state){0};assert(v9_begin(&s,255));assert(v9_result(&s,V9_ACQUIRE,V9_RETURNED,0,0));assert(v9_result(&s,V9_STAGE_MDT,V9_RETURNED,0,0));assert(v9_result(&s,V9_INIT_IMAGE,V9_RETURNED,0,7));assert(v9_result(&s,V9_SHUTDOWN,V9_RETURNED,-2,0));assert(s.action==V9_QUARANTINE&&s.first_secure_result==7&&s.first_status==0);cases++;
 /* Foreign/late result and invalid completion code leave the state unchanged. */
 s=(struct v9_state){0};assert(v9_begin(&s,255));struct v9_state saved=s;assert(!v9_result(&s,V9_AUTH_RESET,V9_RETURNED,0,0)&&!memcmp(&s,&saved,sizeof(s)));assert(!v9_result(&s,V9_ACQUIRE,(enum v9_completion)3,0,0)&&!memcmp(&s,&saved,sizeof(s)));cases+=2;
 printf("%u PAS9 lifecycle cases pass\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(f),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
report={'passed':True,'stdout':r.stdout.strip(),'scope':'unwired lifecycle decision policy only; no callbacks or hardware','device_access':False,'native_build':False,'PAS_called':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [f/'pas9_policy.h',Path(__file__)]}};(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
