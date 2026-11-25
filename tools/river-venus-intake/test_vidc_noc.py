#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
source=a.source/'msm-bus/msm_bus_noc_adhoc.c';stock=source.read_text();bimc=(a.source/'msm-bus/msm_bus_bimc_adhoc.c').read_text();h=(a.source/'msm-bus/msm_bus_noc.h').read_text()
def extract(name,text=None):
 text=stock if text is None else text
 m=re.search(r'^static (?:void|int|bool) '+name+r'\(',text,re.M);assert m,name
 brace=text.index('{',m.end());depth=1;i=brace+1
 while depth:depth+=(text[i]=='{')-(text[i]=='}');i+=1
 return text[m.start():i]+'\n'
enums=h[h.index('enum msm_bus_noc_qos_mode_type {'):h.index('};',h.index('enum msm_bus_noc_qos_mode_type {'))+2]
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "vidc_noc_provider.h"
#define __iomem
#define MSM_BUS_DBG(...) ((void)0)
#define NOC_QOS_MODEn_ADDR(b,o,n,d) ((b)+(o)+0xc+(d)*(n))
#define M_BKE_EN_ADDR(b,n) ((b)+0x8000+0x4000*(n)+0x300)
#define M_BKE_EN_RMSK 1u
#define M_BKE_EN_EN_BMSK 1u
#define M_BKE_EN_EN_SHFT 0
#define NOC_QOS_MODEn_RMSK 3u
#define NOC_QOS_MODEn_MODE_BMSK 3u
struct mock {uint32_t mode,bke;unsigned reads,writes,barriers;int fail_read,change_read;bool unknown,ignore;};
static struct mock*stock_mock;
static uint32_t readl_relaxed(void*p){assert((uintptr_t)p==VNP_MODE_PA||(uintptr_t)p==VNP_BIMC_BKE_PA);return (uintptr_t)p==VNP_MODE_PA?stock_mock->mode:stock_mock->bke;}
static void writel_relaxed(uint32_t v,void*p){assert((uintptr_t)p==VNP_MODE_PA||(uintptr_t)p==VNP_BIMC_BKE_PA);if((uintptr_t)p==VNP_MODE_PA)stock_mock->mode=v;else stock_mock->bke=v;stock_mock->writes++;}
static void wmb(void){stock_mock->barriers++;}
struct msm_bus_noc_qos_priority {uint32_t p1,p0;};struct msm_bus_noc_qos_bw{uint32_t ws;uint64_t bw;};
static void noc_set_qos_priority(void*b,uint32_t o,uint32_t p,uint32_t d,struct msm_bus_noc_qos_priority*q){(void)b;(void)o;(void)p;(void)d;(void)q;assert(0);}
static void msm_bus_noc_set_qos_bw(void*b,uint32_t o,uint32_t f,uint32_t p,uint32_t d,uint8_t mode,struct msm_bus_noc_qos_bw*q){(void)b;(void)o;(void)f;(void)p;(void)d;(void)mode;(void)q;assert(0);}
struct qos{uint32_t prio1,prio0,ws;int mode;};struct info{unsigned*qport;int num_qports;struct qos qos_params;};struct msm_bus_node_device_type{struct info*node_info;};
'''+enums+'\n'+extract('noc_set_qos_mode')+extract('msm_bus_noc_update_bw_reg')+extract('msm_bus_noc_qos_init')+extract('set_bke_en',bimc)+r'''
static bool rd(void*v,uint32_t pa,uint32_t*out){struct mock*m=v;assert(pa==VNP_MODE_PA||pa==VNP_BIMC_BKE_PA);m->reads++;if((int)m->reads==m->fail_read)return false;*out=pa==VNP_MODE_PA?m->mode:m->bke;if((int)m->reads==m->change_read)*out^=2;return true;}
static enum vnp_write wr(void*v,uint32_t pa,uint32_t value){struct mock*m=v;assert(pa==VNP_MODE_PA&&(value==0||value==2));m->writes++;m->barriers++;if(!m->ignore)m->mode=value;return m->unknown?VNP_WRITE_UNKNOWN:VNP_WRITE_CONFIRMED;}
static void init(struct vnp_state*s,struct vnp_io*io,struct mock*m,uint32_t mode){*s=(struct vnp_state){0};*m=(struct mock){.mode=mode};*io=(struct vnp_io){m,rd,wr};}
int main(void){unsigned cases=0;struct vnp_state s;struct vnp_io io;struct mock m;struct vnp_admission good={true,true,true,true,true};
 unsigned port=8;struct info node_info={&port,1,{.mode=NOC_QOS_MODE_BYPASS}};struct msm_bus_node_device_type node={&node_info};
 for(unsigned mode=0;mode<4;mode++){struct mock ref={.mode=mode};stock_mock=&ref;assert(!msm_bus_noc_qos_init(&node,(void*)0x580000,0x7000,0x1000,19200));assert(ref.mode==2&&ref.writes==1&&ref.barriers==1&&!msm_bus_noc_update_bw_reg(NOC_QOS_MODE_BYPASS));cases++;}
 for(unsigned bke=0;bke<4;bke++){struct mock ref={.bke=bke};stock_mock=&ref;set_bke_en((void*)0x400000,4,false);assert(ref.bke==(bke&~1u)&&ref.writes==(bke&1));cases++;}
 for(unsigned flags=0;flags<32;flags++){init(&s,&io,&m,0);struct vnp_admission a={flags&1,flags&2,flags&4,flags&8,flags&16};assert(vnp_acquire(&s,&io,a)==(flags==31?VNP_APPLIED:VNP_REFUSED));if(flags!=31)assert(!m.reads&&!m.writes);cases++;}
 for(unsigned mode=0;mode<4;mode++)for(unsigned bke=0;bke<2;bke++){init(&s,&io,&m,mode);m.bke=bke;enum vnp_result expect=bke?VNP_SHARED_BIMC_OWNER_NEEDED:mode==0?VNP_APPLIED:mode==2?VNP_BORROWED:VNP_UNSUPPORTED_MODE;assert(vnp_acquire(&s,&io,good)==expect);unsigned reads=m.reads,writes=m.writes;assert(vnp_acquire(&s,&io,good)==expect&&m.reads==reads&&m.writes==writes);if(s.held){assert(vnp_release(&s,&io,false)==VNP_REFUSED);assert(vnp_release(&s,&io,true)==(mode==2?VNP_BORROWED:VNP_RESTORED));assert(m.mode==mode&&!s.held);reads=m.reads;writes=m.writes;assert(vnp_release(&s,&io,true)==(mode==2?VNP_BORROWED:VNP_RESTORED)&&m.reads==reads&&m.writes==writes);assert(vnp_acquire(&s,&io,good)==VNP_REFUSED);}else assert(!m.writes);cases++;}
 for(unsigned bit=2;bit<32;bit++){init(&s,&io,&m,1u<<bit);assert(vnp_acquire(&s,&io,good)==VNP_UNSUPPORTED_MODE&&!m.writes);cases++;}
 for(int fail=1;fail<=6;fail++){init(&s,&io,&m,0);m.fail_read=fail;assert(vnp_acquire(&s,&io,good)==(fail<=4?VNP_READ_FAILED:VNP_QUARANTINED));unsigned reads=m.reads,writes=m.writes;assert(vnp_acquire(&s,&io,good)==(fail<=4?VNP_READ_FAILED:VNP_QUARANTINED)&&m.reads==reads&&m.writes==writes);cases++;}
 for(int fail=1;fail<=4;fail++){init(&s,&io,&m,0);assert(vnp_acquire(&s,&io,good)==VNP_APPLIED);m.reads=0;m.fail_read=fail;assert(vnp_release(&s,&io,true)==VNP_QUARANTINED&&s.held);cases++;}
 init(&s,&io,&m,0);m.unknown=true;assert(vnp_acquire(&s,&io,good)==VNP_QUARANTINED&&m.writes==1&&vnp_retain_dependencies(&s));unsigned reads=m.reads;assert(vnp_release(&s,&io,true)==VNP_QUARANTINED&&m.reads==reads&&m.writes==1);cases++;
 init(&s,&io,&m,0);m.ignore=true;assert(vnp_acquire(&s,&io,good)==VNP_QUARANTINED);cases++;
 init(&s,&io,&m,0);m.change_read=3;assert(vnp_acquire(&s,&io,good)==VNP_CHANGED_CLEAN&&!m.writes);cases++;
 init(&s,&io,&m,0);assert(vnp_acquire(&s,&io,good)==VNP_APPLIED);m.bke=1;assert(vnp_release(&s,&io,true)==VNP_QUARANTINED&&s.held&&m.writes==1);cases++;
 /* All high BKE bits remain untouched; no BKE write callback is possible. */
 uint64_t seed=1;for(unsigned n=0;n<100000;n++){seed=seed*6364136223846793005ULL+1;init(&s,&io,&m,n&1?2:0);m.bke=(uint32_t)seed&~1u;uint32_t bke=m.bke;assert(vnp_acquire(&s,&io,good)==((n&1)?VNP_BORROWED:VNP_APPLIED));assert(vnp_release(&s,&io,true)==((n&1)?VNP_BORROWED:VNP_RESTORED));assert(m.bke==bke);cases++;}
 printf("%u VIDC NoC cases pass; actual stock bypass trace checked; mocked I/O only\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=gnu11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'native_adapter':False,'hardware_access':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [source,a.source/'msm-bus/msm_bus_bimc_adhoc.c',a.source/'msm-bus/msm_bus_noc.h',here/'vidc_noc_provider.h',Path(__file__)]}},indent=2)+'\n')
