#!/usr/bin/env python3
"""Compile the exact kernel handler against strict mock MMIO and copyout."""
from pathlib import Path
import argparse, hashlib, json, subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent
c=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <pthread.h>
typedef uintptr_t vm_offset_t;
struct sysctl_oid{int unused;};struct sysctl_req{void *newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid *oidp,void *arg1,int arg2,struct sysctl_req *req)
#define SYSCTL_PROC(...)
static int root=1,maps,reads,fail_map,change=-1,copy_error,block_read;
static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
static int entered,release_read;
static const unsigned addresses[15]={0x184c000,0x184c004,0x184c008,0x184c00c,0x184c010,0x184c01c,0x184c02c,0x184c020,0x184c024,0x1816004,0x1816008,0x181601c,0x1816024,0x1816020,0x1845004};
static vm_offset_t ri_map(vm_offset_t pa){assert(maps<3);static const unsigned expected[]={0x184c000,0x1816000,0x1845000};assert(pa==expected[maps]);maps++;return maps==fail_map?0:pa;}
static uint32_t ri_rd(vm_offset_t base,unsigned off){assert(reads<30);unsigned i=(unsigned)reads++;assert(base+off==addresses[i%15]);if(block_read&&i==0){pthread_mutex_lock(&lock);entered=1;pthread_cond_signal(&cond);while(!release_read)pthread_cond_wait(&cond,&lock);pthread_mutex_unlock(&lock);}return UINT32_MAX ^ ((i>=15&&(int)(i%15)==change)?1u:0u);}
static int kauth_cred_get(void){return 0;}static int kauth_cred_issuser(int c){(void)c;return root;}
static int sysctl_handle_string(struct sysctl_oid *o,char *s,int n,struct sysctl_req *r){(void)o;(void)n;if(copy_error)return copy_error;assert(strlen(s)<r->oldlen);strcpy(r->oldptr,s);return 0;}
#include "river_venus_prereq_observe.h"
static char output[512];static struct sysctl_req req={.oldptr=output,.oldlen=sizeof(output)};
static int call(void){return river_venus_prereq_sysctl(NULL,NULL,0,&req);}
static void reset(void){ri_vp_state=ri_vp_error=0;memset(ri_vp_result,0,sizeof(ri_vp_result));root=1;maps=reads=fail_map=copy_error=block_read=entered=release_read=0;change=-1;req=(struct sysctl_req){.oldptr=output,.oldlen=sizeof(output)};}
static void *worker(void *p){(void)p;assert(!call());return NULL;}
int main(void){unsigned cases=0;
 reset();root=0;assert(call()==EPERM&&!maps&&!reads);root=1;req.newptr=output;assert(call()==EPERM&&!maps);req.newptr=NULL;req.oldptr=NULL;assert(call()==EINVAL&&!maps);req.oldptr=output;req.oldlen=511;assert(call()==EINVAL&&!maps);cases+=4;
 for(int f=1;f<=3;f++){reset();fail_map=f;assert(call()==EIO&&maps==f&&!reads);fail_map=0;assert(call()==EIO&&maps==f&&!reads);cases++;}
 for(int i=0;i<15;i++){reset();change=i;assert(call()==EAGAIN&&maps==3&&reads==30);change=-1;assert(call()==EAGAIN&&reads==30);cases++;}
 reset();assert(!call()&&reads==30&&maps==3);assert(strstr(output,"ownership_verified=0 bus_verified=0 reset_verified=0"));char saved[512];strcpy(saved,output);for(unsigned i=0;i<100;i++){memset(output,0,sizeof(output));assert(!call()&&!strcmp(saved,output)&&reads==30&&maps==3);cases++;}
 root=0;assert(call()==EPERM&&reads==30);root=1;req.oldlen=511;assert(call()==EINVAL&&reads==30);cases+=2;
 reset();copy_error=EFAULT;assert(call()==EFAULT&&reads==30&&ri_vp_state==2&&!ri_vp_error);copy_error=0;assert(!call()&&reads==30);cases++;
 reset();block_read=1;pthread_t t;assert(!pthread_create(&t,NULL,worker,NULL));pthread_mutex_lock(&lock);while(!entered)pthread_cond_wait(&cond,&lock);pthread_mutex_unlock(&lock);assert(call()==EBUSY&&reads==1);pthread_mutex_lock(&lock);release_read=1;pthread_cond_signal(&cond);pthread_mutex_unlock(&lock);assert(!pthread_join(t,NULL));assert(!call()&&reads==30&&maps==3);cases++;
 printf("%u exact-handler cases pass; worst-case record %zu/512 bytes including NUL\n",cases,strlen(ri_vp_result)+1);
}
'''
(a.output/'test.c').write_text(c)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-pthread','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(here),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'actual_handler':True,'mock_MMIO_only':True,'native_build':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [here/'river_venus_prereq_observe.h',Path(__file__)]}},indent=2)+'\n')
