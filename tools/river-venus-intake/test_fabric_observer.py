#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('native_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent

def header(patch,name):
 text=(a.native_source/'xnu/patches'/patch).read_text().split('diff --git a/bsd/dev/'+name,1)[1]
 return '\n'.join(l[1:] for l in text.splitlines() if l.startswith('+') and not l.startswith('+++'))+'\n'
reply=header('0294-river-rpm-exact-replies.patch','river_rpm_reply.h');transport=header('0298-river-rpm-shared-transport.patch','river_rpm_transport.h');native=(here/'river_venus_rpm_native.h').read_text();observer=(here/'river_venus_fabric_observer.h').read_text()
for name,value in [('reply.h',reply),('transport.h',transport),('rpm.h',native),('observer.h',observer)]:
 (a.output/name).write_text(value.replace('__asm__ volatile("dmb sy" ::: "memory");','host_barrier();'))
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
static unsigned ri_rpm_lock,locked=1;static int root=1,map_calls,reads,fail_map,change_at=-1,copy_error,block_map,entered,released;static uint32_t mode_word=2,bke_word;
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
#define LCK_MTX_ASSERT_OWNED 1
static void lck_mtx_assert(unsigned*p,unsigned v){assert(p==&ri_rpm_lock&&locked&&v==1);}
static void host_barrier(void){assert(0);}static void delay(unsigned us){(void)us;assert(0);}
static vm_offset_t ri_map(vm_offset_t pa){assert(map_calls<2&&pa==(map_calls?0x418300u:0x58f00cu));map_calls++;if(block_map&&map_calls==1){pthread_mutex_lock(&mutex);entered=1;pthread_cond_signal(&cond);while(!released)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);}return map_calls==fail_map?0:pa;}
static uint32_t ri_rd(vm_offset_t p,unsigned off){assert(off==0&&reads<4&&p==(reads%2?0x418300u:0x58f00cu));uint32_t val=reads%2?bke_word:mode_word;reads++;if(reads==change_at)val^=1;return val;}
static void ri_wr(vm_offset_t p,unsigned off,uint32_t val){(void)p;(void)off;(void)val;assert(0);}
static int kauth_cred_get(void){return 0;}static int kauth_cred_issuser(int c){(void)c;return root;}
static int sysctl_handle_string(struct sysctl_oid*o,char*s,int n,struct sysctl_req*r){(void)o;(void)n;if(copy_error)return copy_error;assert(strlen(s)<r->oldlen);strcpy(r->oldptr,s);return 0;}
#include "reply.h"
#include "transport.h"
#include "rpm.h"
#include "observer.h"
static char output[512];static struct sysctl_req req={.oldptr=output,.oldlen=512};
static int call(void){return river_venus_fabric_observer_sysctl(NULL,NULL,0,&req);}
static struct ri_venus_rpm_native owner;
static void reset(void){ri_vfo_state=ri_vfo_error=0;memset(&ri_vfo_record,0,sizeof(ri_vfo_record));memset(ri_vfo_result,0,sizeof(ri_vfo_result));root=1;locked=1;map_calls=reads=fail_map=copy_error=block_map=entered=released=0;change_at=-1;mode_word=2;bke_word=0;req=(struct sysctl_req){.oldptr=output,.oldlen=512};owner=(struct ri_venus_rpm_native){.registered=true,.owners_qualified=true,.baselines_qualified=true};ri_rpm_channel.ready=true;ri_rpm_channel.boot_votes=3;ri_rpm_channel.next_id=100;
 unsigned targets[]={RI_VRPM_SYSMMNOC,RI_VRPM_BIMC};for(unsigned f=0;f<2;f++)for(unsigned ctx=0;ctx<2;ctx++){unsigned t=targets[f];owner.held[t][ctx]=true;owner.record[t][ctx][RI_VRPM_ACQUIRE]=(struct ri_venus_rpm_record){true,RI_VRPM_ACK,10+f*2+ctx,RI_RPM_REPLY_ACK,f?38000:19000};}}
static void*worker(void*p){(void)p;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_COMPLETE);return NULL;}
int main(void){unsigned cases=0;
 reset();assert(!call()&&strstr(output,"not_triggered")&&!map_calls&&!reads);root=0;assert(call()==EPERM);root=1;req.newptr=output;assert(call()==EPERM);req.newptr=NULL;req.oldlen=511;assert(call()==EINVAL);req.oldlen=512;req.oldptr=NULL;assert(call()==EINVAL&&!map_calls&&!reads);cases+=5;
 for(unsigned mask=0;mask<16;mask++){reset();for(unsigned i=0;i<4;i++)owner.held[i<2?RI_VRPM_SYSMMNOC:RI_VRPM_BIMC][i%2]=(mask>>i)&1;assert(ri_venus_fabric_capture_locked(&owner)==(mask==15?RI_VFO_COMPLETE:RI_VFO_GATED));assert(map_calls==(mask==15?2:0)&&reads==(mask==15?4:0));assert(!call());int m=map_calls,r=reads;assert(ri_venus_fabric_capture_locked(&owner)==(mask==15?RI_VFO_COMPLETE:RI_VFO_GATED)&&map_calls==m&&reads==r);cases++;}
 for(unsigned kinds=0;kinds<16;kinds++){reset();for(unsigned i=0;i<4;i++)if(kinds&(1u<<i)){unsigned t=i<2?RI_VRPM_SYSMMNOC:RI_VRPM_BIMC;struct ri_venus_rpm_record*r=&owner.record[t][i%2][RI_VRPM_ACQUIRE];r->result=RI_VRPM_BORROWED;r->request_id=0;r->transport=0;owner.baseline[t][i%2]=r->requested;}assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_COMPLETE&&map_calls==2&&reads==4);cases++;}
 for(unsigned gate=0;gate<9;gate++){reset();if(gate==0)owner.registered=false;if(gate==1)owner.owners_qualified=false;if(gate==2)owner.baselines_qualified=false;if(gate==3)owner.failed=true;if(gate==4)owner.poisoned=true;if(gate==5)ri_rpm_channel.ready=false;if(gate==6)ri_rpm_channel.boot_votes=1;if(gate==7)ri_rpm_channel.next_id=0;if(gate==8)owner.record[RI_VRPM_BIMC][1][RI_VRPM_RELEASE].consumed=true;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_GATED&&!map_calls&&!reads);cases++;}
 for(unsigned row=0;row<4;row++)for(unsigned bad=0;bad<7;bad++){reset();unsigned t=row<2?RI_VRPM_SYSMMNOC:RI_VRPM_BIMC;struct ri_venus_rpm_record*r=&owner.record[t][row%2][RI_VRPM_ACQUIRE];if(bad==0)r->consumed=false;if(bad==1)r->requested--;if(bad==2)r->transport=RI_RPM_REPLY_NACK;if(bad==3)r->request_id=0;if(bad==4)r->request_id=100;if(bad==5)r->requested=0x100000000ULL;if(bad==6){r->result=RI_VRPM_BORROWED;owner.baseline[t][row%2]=r->requested-1;}assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_GATED&&!map_calls&&!reads);cases++;}
 for(int fail=1;fail<=2;fail++){reset();fail_map=fail;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_MAP_FAILED&&map_calls==fail&&!reads);assert(!call());int maps=map_calls;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_MAP_FAILED&&map_calls==maps);cases++;}
 for(int changed=3;changed<=4;changed++){reset();change_at=changed;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_CHANGED&&reads==4);assert(!call()&&strstr(output,"inherited_compatible=0"));cases++;}
 reset();unsigned char before_owner[sizeof(owner)],before_channel[sizeof(ri_rpm_channel)];memcpy(before_owner,&owner,sizeof(owner));memcpy(before_channel,&ri_rpm_channel,sizeof(ri_rpm_channel));assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_COMPLETE);assert(!memcmp(before_owner,&owner,sizeof(owner))&&!memcmp(before_channel,&ri_rpm_channel,sizeof(ri_rpm_channel)));assert(!call()&&strstr(output,"inherited_compatible=1 port_ownership_verified=0 resource_changes=0 result_cached=1"));char saved[512];strcpy(saved,output);owner.poisoned=true;assert(!call()&&!strcmp(saved,output)&&map_calls==2&&reads==4);cases++;
 reset();assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_COMPLETE);copy_error=EFAULT;assert(call()==EFAULT);copy_error=0;assert(!call()&&reads==4&&map_calls==2);cases++;
 reset();block_map=1;pthread_t thread;assert(!pthread_create(&thread,NULL,worker,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);assert(call()==EBUSY&&ri_venus_fabric_capture_locked(&owner)==RI_VFO_BUSY);pthread_mutex_lock(&mutex);released=1;pthread_cond_signal(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(thread,NULL)&&!call()&&map_calls==2&&reads==4);cases++;
 reset();mode_word=bke_word=0xffffffff;for(unsigned f=0;f<2;f++)for(unsigned ctx=0;ctx<2;ctx++)owner.record[f?RI_VRPM_BIMC:RI_VRPM_SYSMMNOC][ctx][RI_VRPM_ACQUIRE].requested=0xffffffffULL;assert(ri_venus_fabric_capture_locked(&owner)==RI_VFO_COMPLETE&&!call());size_t worst=strlen(output)+1;assert(worst<=512);cases++;
 printf("%u exact fabric observer cases pass; worst %zu/512 bytes; no register/clock writes\n",cases,worst);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-pthread','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-unused-function','-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
arm=r'''
typedef unsigned int uint32_t;typedef unsigned long long uint64_t;typedef unsigned long vm_offset_t;typedef unsigned long size_t;typedef _Bool bool;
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
'''+reply+transport+native+observer+r'''
void emit_existing_boot_state(bool ready,unsigned votes,uint32_t next){ri_rpm_channel.ready=ready;ri_rpm_channel.boot_votes=votes;ri_rpm_channel.next_id=next;}
int emit_capture(struct ri_venus_rpm_native*p){return ri_venus_fabric_capture_locked(p);}
int emit_readback(struct sysctl_req*r){return river_venus_fabric_observer_sysctl(NULL,NULL,0,r);}
'''
(a.output/'native-arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-Wno-unused-function','-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True);print('Observer with exact shared native owner strict arm64 compile PASS; not executed')
symbols=subprocess.check_output(['xcrun','nm','-u',str(a.output/'native-arm64.o')],text=True);assert '_ri_map' in symbols and '_ri_rd' in symbols
for forbidden in ['_ri_wr','_river_scm','_delay']:assert forbidden not in symbols,forbidden
print('Emitted object requires fixed read/map only; no MMIO-write/SCM/delay dependency')
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'strict_arm64_compile':True,'undefined_symbols':symbols,'hardware_access':False,'full_XNU_build':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.native_source/'xnu/patches/0294-river-rpm-exact-replies.patch',a.native_source/'xnu/patches/0298-river-rpm-shared-transport.patch',here/'river_venus_rpm_native.h',here/'river_venus_fabric_observer.h',Path(__file__)]}},indent=2)+'\n')
