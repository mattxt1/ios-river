#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('native_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent

def header(patch,name):
 text=(a.native_source/'xnu/patches'/patch).read_text().split('diff --git a/bsd/dev/'+name,1)[1]
 return '\n'.join(l[1:] for l in text.splitlines() if l.startswith('+') and not l.startswith('+++'))+'\n'
texts={'reply.h':header('0294-river-rpm-exact-replies.patch','river_rpm_reply.h'),'transport.h':header('0298-river-rpm-shared-transport.patch','river_rpm_transport.h'),'VenusFabricHold.h':(a.native_source/'phone-tools/river-venus-video/VenusFabricHold.h').read_text(),'hold-xnu.h':(a.native_source/'phone-tools/river-venus-video/VenusFabricHoldXNU.h').read_text(),'observer.h':(here/'river_venus_fabric_live_observer.h').read_text()}
for n,s in texts.items():(a.output/n).write_text(s.replace('__asm__ volatile("dmb sy" ::: "memory");','host_barrier();'))
c=r'''
#include <assert.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <pthread.h>
typedef uintptr_t vm_offset_t;
struct sysctl_oid{int unused;};struct sysctl_req{void*newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid*oidp,void*arg1,int arg2,struct sysctl_req*req)
#define SYSCTL_PROC(...)
static unsigned ri_rpm_lock,locked=1;static int root=1,maps,gcc_reads,fabric_reads,smem_reads,fail_map,copy_error,owns_calls,deny_at,bad_layout,change_gcc=-1,change_fabric=-1,block_map,entered,released;
static uint32_t gcc_words[6]={0,0x103,1,0,0x301,1},fabric_words[2]={2,0};
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
#define LCK_MTX_ASSERT_OWNED 1
static void lck_mtx_assert(unsigned*p,unsigned n){assert(p==&ri_rpm_lock&&locked&&n==1);}
static void host_barrier(void){assert(0);}static void delay(unsigned x){(void)x;assert(0);}
static vm_offset_t ri_map(vm_offset_t pa){static const uintptr_t allowed[]={0x183d000,0x1832024,0x58f00c,0x418300};assert(maps<4&&pa==allowed[maps]);maps++;if(block_map&&maps==1){pthread_mutex_lock(&mutex);entered=1;pthread_cond_signal(&cond);while(!released)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);}return maps==fail_map?0:pa;}
static uint32_t ri_rd(vm_offset_t p,unsigned off){
 if(p==0xf0000000){smem_reads++;const unsigned info=0xd0+18*16,fifo=0xd0+342*16;assert((off>=info&&off<info+16)||(off>=fifo&&off<fifo+16));if(bad_layout)return 0;unsigned i=off>=fifo?(off-fifo)/4+4:(off-info)/4;uint32_t v[]={1,0,88,0x60000,1,0x800,0x800,0x60000};return v[i];}
 if(p==0x183d000||p==0x1832024){unsigned k=(unsigned)gcc_reads%6;assert(gcc_reads<12&&p==(k<3?0x183d000u:0x1832024u));unsigned want=k<3?k*4:k==3?0:k==4?4:16;assert(off==want);uint32_t v=gcc_words[k];if(gcc_reads==change_gcc)v^=4;gcc_reads++;return v;}
 assert(fabric_reads<4&&off==0&&p==(fabric_reads%2?0x418300u:0x58f00cu));uint32_t v=fabric_words[fabric_reads%2];if(fabric_reads==change_fabric)v^=1;fabric_reads++;return v;
}
static void ri_wr(vm_offset_t p,unsigned off,uint32_t v){(void)p;(void)off;(void)v;assert(0);}
static int kauth_cred_get(void){return 0;}static int kauth_cred_issuser(int c){(void)c;return root;}
static int sysctl_handle_string(struct sysctl_oid*o,char*s,int n,struct sysctl_req*r){(void)o;(void)n;if(copy_error)return copy_error;assert(strlen(s)<r->oldlen);strcpy(r->oldptr,s);return 0;}
#include "reply.h"
#include "transport.h"
#include "VenusFabricHold.h"
#include "hold-xnu.h"
#include "observer.h"
static bool owns(struct ri_venus_fabric_hold_port*p){(void)p;owns_calls++;return owns_calls!=deny_at;}
static struct RiverFabricHold hold;
static struct ri_venus_fabric_hold_port port;
static char output[512];static struct sysctl_req req;
static int readback(void){return river_venus_fabric_live_observer_sysctl(NULL,NULL,0,&req);}
static void reset(void){ri_vfl_state=ri_vfl_error=0;memset(&ri_vfl_record,0,sizeof(ri_vfl_record));memset(ri_vfl_result,0,sizeof(ri_vfl_result));root=locked=1;maps=gcc_reads=fabric_reads=smem_reads=fail_map=copy_error=owns_calls=deny_at=bad_layout=block_map=entered=released=0;change_gcc=change_fabric=-1;uint32_t g[]={0,0x103,1,0,0x301,1};memcpy(gcc_words,g,sizeof(g));fabric_words[0]=2;fabric_words[1]=0;hold=(struct RiverFabricHold){.phase=RiverFabricRetained,.attempted=4};for(unsigned i=0;i<4;i++)hold.replies[i]=(struct RiverFabricRateReply){RiverFabricRateAcked,10+i};port=(struct ri_venus_fabric_hold_port){0xf0000000,0xf1000000,0xf2000000,owns};ri_rpm_channel.ready=true;ri_rpm_channel.next_id=100;req=(struct sysctl_req){.oldptr=output,.oldlen=512};}
static void*worker(void*p){(void)p;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_COMPLETE);return NULL;}
int main(void){unsigned cases=0;
 reset();assert(!readback()&&strstr(output,"not_triggered")&&!maps&&!smem_reads);root=0;assert(readback()==EPERM);root=1;req.newptr=output;assert(readback()==EPERM);req.newptr=NULL;req.oldlen=511;assert(readback()==EINVAL);req.oldlen=512;req.oldptr=NULL;assert(readback()==EINVAL&&!maps&&!gcc_reads&&!smem_reads);cases+=5;
 for(unsigned phase=0;phase<3;phase++)if(phase!=RiverFabricRetained){reset();hold.phase=phase;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GRANT_GATED&&!maps&&!smem_reads);cases++;}
 for(unsigned count=0;count<6;count++)if(count!=4){reset();hold.attempted=count;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GRANT_GATED&&!maps&&!smem_reads);cases++;}
 for(unsigned row=0;row<4;row++)for(unsigned bad=0;bad<5;bad++){reset();if(bad==0)hold.replies[row].result=RiverFabricRateUncertain;if(bad==1)hold.replies[row].result=RiverFabricRateNotSent;if(bad==2)hold.replies[row].id=0;if(bad==3)hold.replies[row].id=100;if(bad==4)hold.replies[row].id=row?hold.replies[row-1].id:1;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GRANT_GATED&&!maps&&!smem_reads);cases++;}
 for(unsigned bad=0;bad<8;bad++){reset();if(bad==0)port.smem=0;if(bad==1)port.aux=0;if(bad==2)port.ipc=0;if(bad==3)port.owns=NULL;if(bad==4)deny_at=1;if(bad==5)ri_rpm_channel.ready=false;if(bad==6)bad_layout=1;if(bad==7)ri_rpm_channel.next_id=0;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GRANT_GATED&&!maps&&!gcc_reads&&!fabric_reads);cases++;}
 reset();assert(ri_venus_fabric_live_capture_locked(NULL,&port)==RI_VFL_GRANT_GATED&&!maps);cases++;reset();assert(ri_venus_fabric_live_capture_locked(&hold,NULL)==RI_VFL_GRANT_GATED&&!maps);cases++;
 for(unsigned clock=0;clock<2;clock++)for(unsigned bit=0;bit<6;bit++){reset();gcc_words[clock*3]|=1u<<(bit==5?31:bit==0?0:bit+3);assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GCC_NOT_READY&&maps==2&&gcc_reads==6&&!fabric_reads);cases++;}
 for(unsigned clock=0;clock<2;clock++)for(unsigned status=0;status<16;status++)if(status!=0&&status!=2){reset();gcc_words[clock*3+2]=(status<<28)|1;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GCC_NOT_READY&&maps==2&&gcc_reads==6&&!fabric_reads);cases++;}
 for(unsigned clock=0;clock<2;clock++){reset();gcc_words[clock*3+2]=0;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GCC_NOT_READY&&!fabric_reads);cases++;}
 for(unsigned clock=0;clock<2;clock++)for(unsigned mux=0;mux<8;mux++)if(clock?!(0x1bu&(1u<<mux)):mux>3){reset();gcc_words[clock*3+1]=mux<<8;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GCC_NOT_READY&&!fabric_reads);cases++;}
 for(unsigned clock=0;clock<2;clock++)for(unsigned mnd=1;mnd<4;mnd++){reset();gcc_words[clock*3+1]|=mnd<<12;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GCC_NOT_READY&&!fabric_reads);cases++;}
 for(int failure=1;failure<=4;failure++){reset();fail_map=failure;int want=failure<3?RI_VFL_GCC_MAP_FAILED:RI_VFL_FABRIC_MAP_FAILED;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==want&&maps==failure&&gcc_reads==(failure<3?0:6)&&!fabric_reads);assert(!readback());int old=maps;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==want&&maps==old);cases++;}
 for(int denied=2;denied<=3;denied++){reset();deny_at=denied;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_GRANT_LOST&&maps==(denied==2?2:4)&&fabric_reads==(denied==2?0:4));cases++;}
 for(int field=6;field<12;field++){reset();change_gcc=field;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_CHANGED&&gcc_reads==12&&fabric_reads==4);cases++;}
 for(int field=2;field<4;field++){reset();change_fabric=field;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_CHANGED);cases++;}
 reset();struct RiverFabricHold old_hold=hold;struct ri_venus_fabric_hold_port old_port=port;unsigned char old_channel[sizeof(ri_rpm_channel)];memcpy(old_channel,&ri_rpm_channel,sizeof(ri_rpm_channel));assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_COMPLETE&&maps==4&&gcc_reads==12&&fabric_reads==4&&smem_reads==24);assert(!memcmp(&old_hold,&hold,sizeof(hold))&&!memcmp(&old_port,&port,sizeof(port))&&!memcmp(old_channel,&ri_rpm_channel,sizeof(ri_rpm_channel)));assert(!readback()&&strstr(output,"inherited_compatible=1 effective_hz_known=0 port_ownership=0 writes=0"));char saved[512];strcpy(saved,output);hold.phase=RiverFabricQuarantined;assert(!readback()&&!strcmp(saved,output)&&maps==4&&smem_reads==24);cases++;
 reset();gcc_words[2]=gcc_words[5]=0x20000001;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_COMPLETE);cases++;
 reset();fabric_words[0]=3;assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_COMPLETE&&!readback()&&strstr(output,"inherited_compatible=0"));cases++;
 reset();assert(ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_COMPLETE);copy_error=EFAULT;assert(readback()==EFAULT);copy_error=0;assert(!readback()&&maps==4&&gcc_reads==12&&fabric_reads==4);size_t worst=strlen(output)+1;cases++;
 reset();block_map=1;pthread_t thread;assert(!pthread_create(&thread,NULL,worker,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);assert(readback()==EBUSY&&ri_venus_fabric_live_capture_locked(&hold,&port)==RI_VFL_BUSY);pthread_mutex_lock(&mutex);released=1;pthread_cond_signal(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(thread,NULL)&&!readback());cases++;
 assert(worst<=512);printf("%u actual-hold live observer cases pass; record %zu/512; max4 maps/12 GCC+4 fabric reads; no writes\n",cases,worst);
}
'''
(a.output/'test.c').write_text(c);flags=['-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-unused-function'];subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-pthread',*flags,'-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.check_output([str(a.output/'test')],text=True);print(r.strip())
arm='''typedef unsigned int uint32_t;typedef unsigned long long uint64_t;typedef unsigned long vm_offset_t;typedef unsigned long size_t;typedef _Bool bool;
#define true 1
#define false 0
#define NULL ((void*)0)
#define EPERM 1
#define EINVAL 22
#define EBUSY 16
#define EOVERFLOW 84
struct sysctl_oid{int unused;};struct sysctl_req{void*newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid*oidp,void*arg1,int arg2,struct sysctl_req*req)
#define SYSCTL_PROC(...)
static unsigned ri_rpm_lock;
#define LCK_MTX_ASSERT_OWNED 1
extern void lck_mtx_assert(void*,unsigned);extern uint32_t ri_rd(vm_offset_t,unsigned);extern void ri_wr(vm_offset_t,unsigned,uint32_t);extern void delay(unsigned);extern vm_offset_t ri_map(vm_offset_t);
extern int snprintf(char*,size_t,const char*,...);extern int kauth_cred_get(void);extern int kauth_cred_issuser(int);extern int sysctl_handle_string(struct sysctl_oid*,char*,int,struct sysctl_req*);
'''
for n in ['reply.h','transport.h','VenusFabricHold.h','hold-xnu.h','observer.h']:arm+='\n'.join(x for x in texts[n].splitlines() if not x.startswith('#include'))+'\n'
arm+='''void emit_existing_boot_state(bool ready,uint32_t next){(void)&ri_venus_fabric_hold_io;ri_rpm_channel.ready=ready;ri_rpm_channel.next_id=next;}
int emit_capture(const struct RiverFabricHold*h,struct ri_venus_fabric_hold_port*p){return ri_venus_fabric_live_capture_locked(h,p);}
int emit_readback(struct sysctl_req*r){return river_venus_fabric_live_observer_sysctl(NULL,NULL,0,r);}
'''
(a.output/'native-arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1',*flags,'-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True)
symbols=subprocess.check_output(['xcrun','nm','-u',str(a.output/'native-arm64.o')],text=True);assert '_ri_map' in symbols and '_ri_rd' in symbols
for forbidden in ['_ri_wr','_river_scm','_delay']:assert forbidden not in symbols
inputs=[a.native_source/'xnu/patches/0294-river-rpm-exact-replies.patch',a.native_source/'xnu/patches/0298-river-rpm-shared-transport.patch',a.native_source/'phone-tools/river-venus-video/VenusFabricHold.h',a.native_source/'phone-tools/river-venus-video/VenusFabricHoldXNU.h',here/'river_venus_fabric_live_observer.h',Path(__file__)]
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.strip(),'strict_arm64_compile':True,'undefined_symbols':symbols,'hardware_access':False,'full_XNU_build':False,'root_buffer_bytes':512,'max_maps':4,'max_GCC_reads':12,'max_fabric_reads':4,'max_existing_SMEM_layout_reads':24,'readback_cannot_trigger':True,'input_sha256':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in inputs}},indent=2)+'\n');print('Actual dedicated hold+transport strict arm64 compile/read-only symbol scope PASS')
