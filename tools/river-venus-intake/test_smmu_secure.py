#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('retained_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent

def extract(text,name):
 m=re.search(r'^(?:static )?(?:inline )?(?:int|int64_t|enum tz_smmu_device_id)\s+'+name+r'\(',text,re.M);assert m,name
 brace=text.index('{',m.end());i=brace+1;depth=1
 while depth:depth+=(text[i]=='{')-(text[i]=='}');i+=1
 return text[m.start():i]+'\n'
scm=(a.source/'smmu/scm.c').read_text();tz=(a.source/'smmu/msm_tz_smmu.c').read_text();tz_h=(a.source/'smmu/msm_tz_smmu.h').read_text()
enums=tz_h[tz_h.index('enum tz_smmu_device_id {'):tz_h.index('};',tz_h.index('enum tz_smmu_device_id {'))+2]
funcs=extract(scm,'scm_restore_sec_cfg')+extract(tz,'msm_tz_set_cb_format')+extract(scm,'scm_is_call_available')
c=r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include "smmu_secure_lifecycle.h"
#include "floor_borrow.h"
typedef uint32_t u32;typedef uint64_t u64;
#define SCM_SVC_MP 0xc
#define SCM_SVC_INFO 6
#define IS_CALL_AVAIL_CMD 1
#define SCM_SVC_SMMU_PROGRAM 0x15
#define RESTORE_SEC_CFG 2
#define SMMU_CHANGE_PAGETABLE_FORMAT 1
#define SCM_VAL 0
#define SCM_ARGS(n,...) (n)
#define SCM_SIP_FNID(s,c) (0x02000000u|((s)<<8)|(c))
#define IS_ERR_OR_NULL(p) (!(p))
#define WARN(...) ((void)0)
struct scm_desc {uint64_t args[10],ret[3];unsigned arginfo;};
static struct scm_desc captured;static uint32_t captured_fn;static int transport;static uint64_t secure;
static bool is_scm_armv8(void){return true;}
static int scm_call(unsigned s,unsigned c,void*in,unsigned n,void*out,unsigned m){(void)s;(void)c;(void)in;(void)n;(void)out;(void)m;assert(0);return -1;}
static int scm_call2(uint32_t fn,struct scm_desc*d){captured=*d;captured_fn=fn;d->ret[0]=secure;return transport;}
'''+enums+'\n'+funcs+r'''
static void begin(struct vss_state*s){*s=(struct vss_state){0};assert(vss_begin(s,255));}
static void step(struct vss_state*s,int64_t st,uint64_t res){struct vss_call c;enum vss_action a=s->action;assert(vss_issue(s,&c));assert(!vss_issue(s,&c));assert(vss_finish(s,a,st==-1?VSS_UNKNOWN:VSS_RETURNED,st,res));}
static void restored(struct vss_state*s){begin(s);step(s,0,1);step(s,0,1);step(s,0,0);assert(s->action==VSS_HANDOFF&&s->restore_confirmed);}
static unsigned ri_adsp_lock,ri_rpm_lock,adsp_held,rpm_held,calls;
#define LCK_MTX_ASSERT_OWNED 1
static void lck_mtx_assert(unsigned*lock,unsigned owned){assert(owned==1);assert(lock==&ri_adsp_lock?adsp_held:lock==&ri_rpm_lock?rpm_held:0);}
static struct {bool attempted;unsigned vote_attempts,vote_acks;int last_rpm;uint32_t last_request_id;}ri_adsp_start;
static struct {bool ready;unsigned boot_votes;uint32_t next_id;}ri_rpm_channel;
static struct vss_call native_call;
static int64_t river_scm(uint32_t svc,uint32_t cmd,uint64_t info,uint64_t a0,uint64_t a1,uint64_t a2,uint64_t*r){calls++;native_call=(struct vss_call){svc,cmd,info,a0,a1,a2};*r=secure;return transport;}
#include "river_venus_secure_native.h"
int main(void){unsigned cases=0;struct vss_state s;struct vss_call call;
 assert(TZ_DEVICE_APPS==17&&TZ_DEVICE_GPU==18);cases++;
 transport=0;secure=1;assert(scm_is_call_available(0xc,2)==1&&captured_fn==0x02000601&&captured.arginfo==1&&captured.args[0]==0x02000c02);assert(scm_is_call_available(0x15,1)==1&&captured.args[0]==0x02001501);cases+=2;
 for(unsigned mask=0;mask<256;mask++){s=(struct vss_state){0};assert(vss_begin(&s,mask)==(mask==255));cases++;}
 begin(&s);assert(vss_issue(&s,&call)&&call.svc==6&&call.cmd==1&&call.arginfo==1&&call.a0==0x02000c02&&!call.a1&&!call.a2);assert(vss_finish(&s,VSS_QUERY_RESTORE,VSS_RETURNED,0,1));assert(vss_issue(&s,&call)&&call.a0==0x02001501);assert(vss_finish(&s,VSS_QUERY_FORMAT,VSS_RETURNED,0,1));assert(vss_issue(&s,&call)&&call.svc==0xc&&call.cmd==2&&call.arginfo==2&&call.a0==17&&!call.a1&&!call.a2);cases++;
 transport=0;secure=0;int result=99;assert(!scm_restore_sec_cfg(TZ_DEVICE_APPS,0,&result)&&!result);assert(captured_fn==0x02000c02&&captured.arginfo==call.arginfo&&captured.args[0]==call.a0&&captured.args[1]==call.a1);cases++;
 assert(vss_finish(&s,VSS_RESTORE,VSS_RETURNED,0,0));assert(!vss_accept_handoff(&s,128,128,true,true));assert(!vss_accept_handoff(&s,3,32,true,false));assert(vss_accept_handoff(&s,3,32,true,true));assert(!vss_domain_prepared(&s,false)&&vss_domain_prepared(&s,true));assert(vss_issue(&s,&call)&&call.svc==0x15&&call.cmd==1&&call.arginfo==3&&call.a0==17&&call.a1==3&&call.a2==1);secure=0xaabbccdd;assert(!msm_tz_set_cb_format(TZ_DEVICE_APPS,3));assert(captured_fn==0x02001501&&captured.arginfo==3&&captured.args[0]==17&&captured.args[1]==3&&captured.args[2]==1);assert(vss_finish(&s,VSS_FORMAT,VSS_RETURNED,0,secure)&&s.action==VSS_SECURE_CALLS_DONE&&s.format_call_accepted&&!s.translation_installed&&!s.dma_ready);assert(!vss_issue(&s,&call));cases++;
 for(unsigned phase=0;phase<4;phase++)for(unsigned mode=0;mode<5;mode++){
  begin(&s);if(phase>=1)step(&s,0,1);if(phase>=2)step(&s,0,1);if(phase==3){step(&s,0,0);assert(vss_accept_handoff(&s,3,32,true,true)&&vss_domain_prepared(&s,true));}
  uint64_t r=mode==0?0:mode==1?2:mode==2?1:0;int64_t st=mode==3?-1:mode==4?-55:0;enum vss_action old=s.action;step(&s,st,r);
  if(st==-1)assert(s.action==VSS_QUARANTINED);
  else if(phase<2)assert(s.action==((st||r!=1)?VSS_STOPPED:(phase==0?VSS_QUERY_FORMAT:VSS_RESTORE)));
  else if(phase==2)assert(s.action==((st||r)?VSS_QUARANTINED:VSS_HANDOFF));
  else assert(s.action==(st?VSS_QUARANTINED:VSS_SECURE_CALLS_DONE));
  struct vss_record saved=s.record[old];assert(!vss_finish(&s,old,VSS_RETURNED,0,0)&&!memcmp(&saved,&s.record[old],sizeof(saved)));cases++;
 }
 uint64_t seed=77;
 for(unsigned n=0;n<100000;n++){seed=seed*6364136223846793005ULL+1;restored(&s);assert(vss_accept_handoff(&s,n%32,32,true,true)&&vss_domain_prepared(&s,true));transport=0;secure=seed;assert(!msm_tz_set_cb_format(TZ_DEVICE_APPS,(int)(n%32)));step(&s,0,secure);assert(s.format_call_accepted&&s.record[VSS_FORMAT].result==seed&&!s.dma_ready);cases++;}
 for(unsigned upper=0;upper<32;upper++){transport=0;secure=(uint64_t)upper<<32;int sr=99;assert(!scm_restore_sec_cfg(TZ_DEVICE_APPS,0,&sr)&&sr==0);begin(&s);step(&s,0,((uint64_t)upper<<32)|1);step(&s,0,((uint64_t)upper<<32)|1);step(&s,0,(uint64_t)upper<<32);assert(s.restore_confirmed);cases++;}
 /* Native bridge executes one fixed retained-SCM call and preserves-1 ambiguity. */
 for(int st=-2;st<=1;st++){begin(&s);transport=st;secure=1;calls=0;assert(ri_venus_smmu_secure_step(&s)&&calls==1&&native_call.a0==0x02000c02);assert(s.action==(st==-1?VSS_QUARANTINED:st?VSS_STOPPED:VSS_QUERY_FORMAT));if(st){assert(!ri_venus_smmu_secure_step(&s)&&calls==1);}cases++;}
 struct vfb_policy policy={true,true,true,114290000,80000000};struct vfb_snapshot snap={true,true,true,15,15,3,1,10,11};
 for(unsigned mask=0;mask<16;mask++){snap.ack_mask=mask;struct vfb_result f=vfb_check(policy,snap);assert(f.status==(mask==15?VFB_BORROWED:VFB_UNAVAILABLE)&&!f.supply_request_issued&&!f.physical_voltage_verified);cases++;}snap.ack_mask=15;
 for(unsigned mask=0;mask<8;mask++){struct vfb_policy p={mask&1,mask&2,mask&4,114290000,80000000};assert(vfb_check(p,snap).status==(mask==7?VFB_BORROWED:VFB_INDETERMINATE));cases++;}
 ri_adsp_start=(__typeof__(ri_adsp_start)){true,15,15,1,10};ri_rpm_channel=(__typeof__(ri_rpm_channel)){true,3,11};adsp_held=rpm_held=1;calls=0;struct vfb_result f=ri_venus_borrow_platform_floor_locked(policy);assert(f.status==VFB_BORROWED&&f.cx_level==384&&f.required_level==128&&f.xo_active&&f.xo_sleep&&!calls);cases++;
 for(unsigned mask=0;mask<16;mask++){snap.attempt_mask=mask;assert(vfb_check(policy,snap).status==(mask==15?VFB_BORROWED:VFB_UNAVAILABLE));cases++;}snap.attempt_mask=15;
 snap.attempted=false;assert(vfb_check(policy,snap).status==VFB_UNAVAILABLE);snap.attempted=true;snap.rpm_ready=false;assert(vfb_check(policy,snap).status==VFB_UNAVAILABLE);snap.rpm_ready=true;cases+=2;
 for(unsigned mask=0;mask<4;mask++){snap.boot_ack_mask=mask;assert(vfb_check(policy,snap).status==(mask==3?VFB_BORROWED:VFB_UNAVAILABLE));cases++;}snap.boot_ack_mask=3;
 policy.venus_hz=465000000;assert(vfb_check(policy,snap).status==VFB_INDETERMINATE);policy.venus_hz=114290000;cases++;
 snap.same_boot=false;assert(vfb_check(policy,snap).status==VFB_INDETERMINATE);snap.same_boot=true;snap.last_id=snap.next_id;assert(vfb_check(policy,snap).status==VFB_UNAVAILABLE);cases+=2;
 printf("%u SMMU secure/floor cases pass;100000 exact vendor format semantic comparisons; no hardware\n",cases);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=gnu11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
# Emit actual retained SMC wrapper + dormant native bridge to arm64, never execute.
wrapper=extract(a.retained_source.read_text(),'river_scm_call')+extract(a.retained_source.read_text(),'river_scm')
arm=r'''
#define KERNEL 1
typedef unsigned int uint32_t;typedef unsigned long long uint64_t;typedef long long int64_t;typedef _Bool bool;
#define true 1
#define false 0
extern int printf(const char*,...);static unsigned ri_adsp_lock,ri_rpm_lock;
#define LCK_MTX_ASSERT_OWNED 1
extern void lck_mtx_assert(void*,unsigned);
static struct {bool attempted;unsigned vote_attempts,vote_acks;int last_rpm;uint32_t last_request_id;}ri_adsp_start;
static struct {bool ready;unsigned boot_votes;uint32_t next_id;}ri_rpm_channel;
'''+wrapper+r'''
#include "river_venus_secure_native.h"
int emit_secure(struct vss_state*s){return ri_venus_smmu_secure_step(s);}
struct vfb_result emit_floor(struct vfb_policy p){return ri_venus_borrow_platform_floor_locked(p);}
'''
(a.output/'native-arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1','-Wall','-Wextra','-Werror','-I',str(here),'-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True);print('Exact retained SCM wrapper + native bridge strict arm64 compile PASS; not executed')
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'arm64_compile':True,'hardware_access':False,'full_native_build':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.source/'smmu/msm_tz_smmu.c',a.source/'smmu/msm_tz_smmu.h',a.source/'smmu/scm.c',a.retained_source,here/'smmu_secure_lifecycle.h',here/'floor_borrow.h',here/'river_venus_secure_native.h',Path(__file__)]}},indent=2)+'\n')
