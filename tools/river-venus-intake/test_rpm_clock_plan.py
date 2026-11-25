#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
source=a.source/'msm-bus/clock-rpm.c';stock=source.read_text();start=stock.index('static void to_active_sleep_khz(');end=stock.index('\nstatic int rpm_clk_prepare',start);function=stock[start:end]
c=r'''
#include <assert.h>
#include <stdio.h>
#include <limits.h>
#include "rpm_clock_plan.h"
#define DIV_ROUND_UP(n,d) (((n)+(d)-1)/(d))
struct rpm_clk {bool active_only;};
'''+function+r'''
struct mock {unsigned sends,polls;int mode;uint32_t id;};
static enum vrpm_send send(void*v,const uint8_t*p,size_t n){struct mock*m=v;assert(n==28);m->id=vrpm_get(p+4);m->sends++;return m->mode==1?VRPM_NOT_SENT:VRPM_SENT;}
static enum vrpm_receive poll(void*v,uint32_t id,uint8_t*p,size_t cap,size_t*n){struct mock*m=v;assert(id==m->id&&cap==128);m->polls++;if(m->mode==2)return VRPM_RX_ERROR;vrpm_put(p,0x01030004);vrpm_put(p+4,id);*n=8;return VRPM_FRAME;}
static void delay(void*v,unsigned us){(void)v;assert(us==1000);}
int main(void){unsigned cases=0;uint64_t seed=12;struct vrc_resource res={true,1,0x1234,2,0x5678};struct vrc_baseline base={true,0,0};
 for(unsigned n=0;n<100000;n++){seed=seed*6364136223846793005ULL+1;struct vrc_vote v[2]={{true,(n&1)!=0,(n&2)!=0,seed%100000000000ULL},{true,(n&4)!=0,(n&8)!=0,(seed>>1)%100000000000ULL}};base.active_khz=n%1000;base.sleep_khz=n%500;unsigned long ea=base.active_khz,es=base.sleep_khz;
  for(unsigned i=0;i<2;i++)if(v[i].enabled){struct rpm_clk clk={v[i].active_only};unsigned long active,sleep;to_active_sleep_khz(&clk,(unsigned long)v[i].hz,&active,&sleep);if(active>ea)ea=active;if(sleep>es)es=sleep;}
  struct vrc_plan plan;assert(vrc_plan_votes(res,base,v,2,&plan));assert(plan.active.value==ea&&plan.sleep.value==es&&plan.active.set==0&&plan.sleep.set==1);cases++;
 }
 struct vrc_vote v={true,true,false,1001};struct vrc_plan p;assert(vrc_plan_votes(res,(struct vrc_baseline){true,0,0},&v,1,&p)&&p.active.value==2&&p.sleep.value==2);cases++;
 v.hz=(uint64_t)UINT32_MAX*1000;assert(vrc_plan_votes(res,base,&v,1,&p)&&p.active.value==UINT32_MAX);v.hz++;assert(!vrc_plan_votes(res,base,&v,1,&p));cases++;
 v=(struct vrc_vote){false,false,false,0};assert(!vrc_plan_votes(res,base,&v,1,&p));v.known=true;base.qualified=false;assert(!vrc_plan_votes(res,base,&v,1,&p));base.qualified=true;res.qualified=false;assert(!vrc_plan_votes(res,base,&v,1,&p));res.qualified=true;cases+=3;
 for(int mode=0;mode<3;mode++){
  assert(vrc_plan_votes(res,base,&v,1,&p));struct mock m={.mode=mode};struct vrpm_transport t={.ctx=&m,.send=send,.poll_owned=poll,.delay_us=delay,.channel_owned=true,.format_verified=true,.ids_exclusive=true,.callbacks_bounded=true};struct vrpm_broker b={2,true,false};struct vrc_apply x={0};struct vrpm_sleep_slot slot={0};enum vrc_result want=mode==0?VRC_ACTIVE_ACK_DUAL_BUFFERED:mode==1?VRC_NOT_SENT:VRC_QUARANTINED;
  assert(vrc_apply_plan(&x,p,&slot,&b,&t)==want&&m.sends==1&&slot.occupied==(mode==0));assert(vrc_apply_plan(&x,p,&slot,&b,&t)==VRC_REFUSED&&m.sends==1);if(mode==0)assert(!slot.quarantined&&slot.command.set==1);cases++;
 }
 /* A mismatched local slot must reject before the active side effect. */
 struct mock m={0};struct vrpm_transport t={.ctx=&m,.send=send,.poll_owned=poll,.delay_us=delay,.channel_owned=true,.format_verified=true,.ids_exclusive=true,.callbacks_bounded=true};struct vrpm_broker b={2,true,false};struct vrc_apply x={0};struct vrpm_sleep_slot slot={.occupied=true,.command={1,1,99,2,3,4,5}};assert(vrc_apply_plan(&x,p,&slot,&b,&t)==VRC_REFUSED&&!m.sends);cases++;
 printf("%u RPM clock cases pass;100000 exact stock conversion/peer comparisons; mock transport only\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'native_transport':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [source,here/'rpm_command.h',here/'rpm_clock_plan.h',Path(__file__)]}},indent=2)+'\n')
