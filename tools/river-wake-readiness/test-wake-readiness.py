#!/usr/bin/env python3
"""Compile actual read-only handler with only sysctl/MMIO boundary mocks."""
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);repo=Path(__file__).resolve().parents[2];header=Path(__file__).with_name('river-wake-readiness.h');s=header.read_text()
assert all(x not in s for x in ['ri_wr(', 'ri_map(', 'ri_spmi_read(', 'ri_pon(', 'wakeup(', 'thread_block(', 'while (', 'for ('])
harness=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <stddef.h>
#define SYSCTL_HANDLER_ARGS (void *oidp, void *arg1, int arg2, struct request *req)
#define SYSCTL_PROC(...)
struct request {void *newptr;};
static bool root=true,ri_touch_ok=true;static uintptr_t ri_touch=0x1000;
static uint32_t ri_pon_started=123,ri_pon_finished=122,ri_pon_deferred=4;
static unsigned reads,copies;static uint32_t registers[4];static char output[512];static int copy_error;
static int kauth_cred_get(void){return 1;}static bool kauth_cred_issuser(int c){(void)c;return root;}
static uint64_t mach_absolute_time(void){return 10+reads;}
static uint32_t ri_rd(uintptr_t base,unsigned off){assert(base==0x1000);assert(off==0x1000+4*reads);return registers[reads++];}
static int sysctl_handle_string(void *o,char *s,int n,struct request *r){(void)o;(void)n;(void)r;copies++;assert(strlen(s)<sizeof(output));strcpy(output,s);return copy_error;}
#include "river-wake-readiness.h"
static int run(void *write){reads=copies=0;output[0]=0;struct request req={write};return river_wake_readiness_sysctl(NULL,NULL,0,&req);}
int main(void){
 assert(run((void*)1)==EPERM && !reads && !copies);
 root=false;assert(run(NULL)==EPERM && !reads);root=true;
 ri_touch_ok=false;assert(run(NULL)==ENXIO && !reads);ri_touch_ok=true;
 ri_touch=0;assert(run(NULL)==ENXIO && !reads);ri_touch=0x1000;
 unsigned cases=4;
 for(unsigned cfg=0;cfg<256;cfg++){
  registers[0]=0x123;registers[1]=1;registers[2]=cfg;registers[3]=1;
  assert(run(NULL)==0 && reads==4 && copies==1);
  char expected[96];snprintf(expected,sizeof(expected),"irq_enable=%u irq_raw=%u irq_detect=%u irq_polarity=%u",cfg&1,(cfg>>4)&1,(cfg>>2)&3,(cfg>>1)&1);
  assert(strstr(output,expected));assert(strstr(output,"begin_abs=10 end_abs=14"));assert(strstr(output,"pon_started=123 pon_finished=122 pon_deferred=4"));assert(strstr(output,"source=polled_input suspend_ready=0"));cases++;
 }
 copy_error=EFAULT;assert(run(NULL)==EFAULT && reads==4 && copies==1);cases++;
 printf("%u actual-handler cases passed; exactly4fixedMMIOreads, no hardware writes/PMICcommands\n",cases);
}
''';(a.output/'test.c').write_text(harness);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(header.parent),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);r=subprocess.run([str(a.output/'test')],check=True,capture_output=True,text=True);print(r.stdout.strip());(a.output/'report.json').write_text(json.dumps({'passed':True,'device_access':False,'handler_source_sha256':hashlib.sha256(header.read_bytes()).hexdigest(),'test_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cases':261,'mmio_reads_per_authorized_snapshot':4,'hardware_writes':0,'pmic_transactions':0,'stdout':r.stdout},indent=2))
