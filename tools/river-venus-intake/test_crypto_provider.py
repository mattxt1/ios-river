#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "crypto_vote_provider.h"
struct mock {uint32_t vote,cmd,cfg,branch[3];unsigned calls,writes,delays;int fail_at,unknown_at;bool ignore_write;};
static bool rd(void *v,uint32_t off,uint32_t *out){struct mock*m=v;m->calls++;if((int)m->calls==m->fail_at)return false;switch(off){case 0x45004:*out=m->vote;break;case 0x16004:*out=m->cmd;break;case 0x16008:*out=m->cfg;break;case 0x16024:*out=m->branch[0];break;case 0x16020:*out=m->branch[1];break;case 0x1601c:*out=m->branch[2];break;default:assert(0);}return true;}
static enum vcp_write_result wr(void*v,uint32_t off,uint32_t val){struct mock*m=v;assert(off==0x45004);m->calls++;m->writes++;assert((val&~7u)==(m->vote&~7u));if(!m->ignore_write)m->vote=val;return (int)m->calls==m->unknown_at?VCP_WRITE_UNKNOWN:VCP_WRITE_CONFIRMED;}
static void delay(void*v,unsigned us){struct mock*m=v;assert(us==1);m->delays++;}
static struct vcp_contract good={true,true,true,true};
static void init(struct vcp_provider*p,struct mock*m,struct vcp_io*io,uint32_t baseline){*p=(struct vcp_provider){0};*m=(struct mock){.vote=0x1e400|baseline,.cfg=0x113,.branch={0x20008000,0,0x4ff0}};*io=(struct vcp_io){m,rd,wr,delay};assert(vcp_register(p,io,good)==VCP_OK);}
int main(void){unsigned cases=0;struct vcp_provider p;struct mock m;struct vcp_io io;
 for(unsigned b=0;b<8;b++)for(unsigned n=0;n<32;n++){uint32_t owner=1u<<n;init(&p,&m,&io,b);assert(vcp_acquire(&p,&io,owner)==VCP_OK&&p.owners==owner&&(m.vote&7)==7);assert(m.writes==(b==7?0u:1u));assert(vcp_acquire(&p,&io,owner)==VCP_REFUSED);assert(vcp_release(&p,&io,owner,false)==VCP_REFUSED);assert(vcp_release(&p,&io,owner,true)==VCP_OK&&!p.owners&&(m.vote&7)==b);assert(m.writes==(b==7?0u:2u));cases++;}
 for(unsigned bits=0;bits<16;bits++){init(&p,&m,&io,7);p=(struct vcp_provider){0};struct vcp_contract c={(bits&1)!=0,(bits&2)!=0,(bits&4)!=0,(bits&8)!=0};m.calls=0;assert(vcp_register(&p,&io,c)==(bits==15?VCP_OK:VCP_REFUSED));if(bits!=15)assert(!m.calls);cases++;}
 init(&p,&m,&io,0);assert(vcp_acquire(&p,&io,1)==VCP_OK);assert(vcp_acquire(&p,&io,2)==VCP_OK);unsigned before=m.calls;assert(vcp_release(&p,&io,1,true)==VCP_OK&&p.owners==2&&m.calls==before);assert(vcp_release(&p,&io,2,true)==VCP_OK&&!p.owners);cases++;
 for(unsigned fail=1;fail<=8;fail++){init(&p,&m,&io,0);m.calls=0;m.fail_at=(int)fail;m.unknown_at=(int)fail;enum vcp_result r=vcp_acquire(&p,&io,1);assert(r==VCP_QUARANTINED&&p.poisoned);before=m.calls;assert(vcp_acquire(&p,&io,2)==VCP_QUARANTINED&&m.calls==before);cases++;}
 for(unsigned fail=1;fail<=5;fail++){init(&p,&m,&io,0);assert(vcp_acquire(&p,&io,1)==VCP_OK);m.calls=0;m.fail_at=(int)fail;m.unknown_at=(int)fail;assert(vcp_release(&p,&io,1,true)==VCP_QUARANTINED&&p.owners==1);before=m.calls;assert(vcp_release(&p,&io,1,true)==VCP_QUARANTINED&&m.calls==before);cases++;}
 for(unsigned b=0;b<3;b++){init(&p,&m,&io,0);m.branch[b]=0x80000000;assert(vcp_acquire(&p,&io,1)==VCP_QUARANTINED&&m.delays==500&&(m.vote&7)==7);cases++;}
 init(&p,&m,&io,0);m.ignore_write=true;assert(vcp_acquire(&p,&io,1)==VCP_QUARANTINED);cases++;
 init(&p,&m,&io,7);m.vote^=1;assert(vcp_acquire(&p,&io,1)==VCP_QUARANTINED&&!m.writes);cases++;
 for(unsigned bit=0;bit<32;bit++){init(&p,&m,&io,7);p=(struct vcp_provider){0};m.cfg^=1u<<bit;bool significant=((1u<<bit)&0x371f)!=0;assert(vcp_register(&p,&io,good)==(significant?VCP_REFUSED:VCP_OK));assert(!m.writes);cases++;}
 for(unsigned bit=0;bit<32;bit++){init(&p,&m,&io,7);p=(struct vcp_provider){0};m.cmd=1u<<bit;assert(vcp_register(&p,&io,good)==(((1u<<bit)&0xf1)?VCP_REFUSED:VCP_OK));cases++;}
 init(&p,&m,&io,7);before=m.calls;assert(vcp_acquire(&p,&io,0)==VCP_REFUSED&&vcp_acquire(&p,&io,3)==VCP_REFUSED&&m.calls==before);cases++;
 printf("%u crypto provider cases pass; mock I/O only; no native adapter\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'hardware_access':False,'native_adapter':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [here/'crypto_vote_provider.h',Path(__file__)]}},indent=2)+'\n')
