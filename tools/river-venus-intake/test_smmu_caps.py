#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess,re
p=argparse.ArgumentParser();p.add_argument('retained_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
c=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <pthread.h>
struct sysctl_oid{int unused;};struct sysctl_req{void *newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid*oidp,void*arg1,int arg2,struct sysctl_req*req)
#define SYSCTL_PROC(...)
static int root=1,calls,copy_error,locked,block_call,entered,released;static unsigned ri_adsp_lock;
static int64_t status[2];static uint64_t results[2];
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
static bool lck_mtx_try_lock(unsigned*p){assert(p==&ri_adsp_lock);if(locked)return false;locked=1;return true;}
static void lck_mtx_unlock(unsigned*p){assert(p==&ri_adsp_lock&&locked);locked=0;}
static int kauth_cred_get(void){return 0;}static int kauth_cred_issuser(int c){(void)c;return root;}
static int sysctl_handle_string(struct sysctl_oid*o,char*s,int n,struct sysctl_req*r){(void)o;(void)n;if(copy_error)return copy_error;assert(strlen(s)<r->oldlen);strcpy(r->oldptr,s);return 0;}
static int64_t river_scm(uint32_t svc,uint32_t cmd,uint64_t info,uint64_t target,uint64_t a1,uint64_t a2,uint64_t*out){assert(locked&&calls<2&&svc==6&&cmd==1&&info==1&&!a1&&!a2);unsigned i=calls++;assert(target==(i?0x02001501:0x02000c02));if(block_call&&i==0){pthread_mutex_lock(&mutex);entered=1;pthread_cond_signal(&cond);while(!released)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);}*out=results[i];return status[i];}
#include "river_venus_smmu_caps.h"
static char output[512];static struct sysctl_req req={.oldptr=output,.oldlen=512};
static int call(void){return river_venus_smmu_caps_sysctl(NULL,NULL,0,&req);}
static void reset(void){ri_vsc_state=ri_vsc_error=0;memset(&ri_vsc_caps,0,sizeof(ri_vsc_caps));memset(ri_vsc_result,0,sizeof(ri_vsc_result));root=1;calls=copy_error=locked=block_call=entered=released=0;status[0]=status[1]=0;results[0]=results[1]=1;req=(struct sysctl_req){.oldptr=output,.oldlen=512};}
static void*worker(void*p){(void)p;assert(!call());return NULL;}
int main(void){unsigned cases=0;
 reset();root=0;assert(call()==EPERM&&!calls);root=1;req.newptr=output;assert(call()==EPERM&&!calls);req.newptr=NULL;req.oldptr=NULL;assert(call()==EINVAL&&!calls);req.oldptr=output;req.oldlen=511;assert(call()==EINVAL&&!calls);cases+=4;
 static const int64_t statuses[]={0,-1,-55,2,INT64_MIN};static const uint64_t values[]={0,1,2,UINT64_MAX,0xffffffff00000001ULL};
 for(unsigned s0=0;s0<5;s0++)for(unsigned s1=0;s1<5;s1++)for(unsigned r0=0;r0<5;r0++)for(unsigned r1=0;r1<5;r1++){
  reset();status[0]=statuses[s0];status[1]=statuses[s1];results[0]=values[r0];results[1]=values[r1];assert(!call()&&calls==(status[0]==-1?1:2)&&!locked);assert(ri_vsc_caps.record[0].called&&ri_vsc_caps.record[0].status==status[0]&&ri_vsc_caps.record[0].result==results[0]);assert(ri_vsc_caps.record[1].called==(status[0]!=-1));char saved[512];strcpy(saved,output);int n=calls;assert(!call()&&calls==n&&!strcmp(saved,output));cases++;
 }
 reset();assert(!call()&&calls==2);assert(strstr(output,"active_restore_called=0 active_format_called=0 smmu_mmio_access=0 resource_ownership_verified=0 result_cached=1"));root=0;assert(call()==EPERM&&calls==2);root=1;req.oldlen=511;assert(call()==EINVAL&&calls==2);cases+=3;
 reset();locked=1;assert(call()==EBUSY&&!calls&&ri_vsc_state==2);locked=0;assert(call()==EBUSY&&!calls);cases++;
 reset();copy_error=EFAULT;assert(call()==EFAULT&&calls==2&&ri_vsc_state==2);copy_error=0;assert(!call()&&calls==2);cases++;
 reset();block_call=1;pthread_t t;assert(!pthread_create(&t,NULL,worker,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);assert(call()==EBUSY&&calls==1);pthread_mutex_lock(&mutex);released=1;pthread_cond_signal(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(t,NULL)&&calls==2&&!call()&&calls==2);cases++;
 reset();status[0]=status[1]=INT64_MIN;results[0]=results[1]=UINT64_MAX;assert(!call());size_t maximum=strlen(output)+1;assert(maximum<=512);cases++;
 printf("%u exact availability-handler cases pass; worst fixed record %zu/512 including NUL; no active service or hardware\n",cases,maximum);
}
'''
(a.output/'test.c').write_text(c);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-pthread','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());
def extract(name):
 text=a.retained_source.read_text();m=re.search(r'^static int64_t\s+'+name+r'\(',text,re.M);assert m
 brace=text.index('{',m.end());i=brace+1;depth=1
 while depth:depth+=(text[i]=='{')-(text[i]=='}');i+=1
 return text[m.start():i]+'\n'
arm=r''' 
#define KERNEL 1
typedef unsigned int uint32_t;typedef unsigned long long uint64_t;typedef long long int64_t;typedef unsigned long size_t;typedef _Bool bool;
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
extern int printf(const char*,...);extern int snprintf(char*,size_t,const char*,...);
static unsigned ri_adsp_lock;extern int lck_mtx_try_lock(void*);extern void lck_mtx_unlock(void*);
extern int kauth_cred_get(void);extern int kauth_cred_issuser(int);
extern int sysctl_handle_string(struct sysctl_oid*,char*,int,struct sysctl_req*);
'''+extract('river_scm_call')+extract('river_scm')+r'''
#include "river_venus_smmu_caps.h"
int emit_caps(struct sysctl_req*r){return river_venus_smmu_caps_sysctl(NULL,NULL,0,r);}
'''
(a.output/'native-arm64.c').write_text(arm);subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-I',str(here),'-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True);print('Availability-only handler + retained SCM strict arm64 compile PASS; not executed')
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'actual_handler':True,'active_service_calls':0,'hardware_access':False,'full_native_build':False,'strict_arm64_compile':True,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.retained_source,here/'smmu_secure_caps.h',here/'river_venus_smmu_caps.h',Path(__file__)]}},indent=2)+'\n')
