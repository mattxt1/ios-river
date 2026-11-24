#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);source=Path(__file__).resolve().parents[2]/'phone-tools/river-wake-only.c'
header=r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <signal.h>
#include <unistd.h>
#include <assert.h>
#include <dlfcn.h>
typedef int IOReturn;typedef const char *CFStringRef;
#define CFSTR(x) (x)
#define kIOReturnSuccess 0
static const char *mode;
static unsigned declarations,releases;
static void record(const char *s){FILE *f=fopen(getenv("TRACE"),"a");assert(f);fputs(s,f);fclose(f);}
static int fake_declare(const char *name,int type,uint32_t *id){
 assert(!strcmp(name,"River coordinated wake only") && type==0);assert(++declarations==1);record("declare\n");
 if(!strcmp(mode,"declare-hang")){sleep(10);}
 if(!strcmp(mode,"declare-fail")){*id=999;return -1;}
 *id=!strcmp(mode,"id-zero")?0:37;return 0;
}
static int fake_release(uint32_t id){assert(id==(!strcmp(mode,"id-zero")?0:37));assert(++releases==1);record("release\n");if(!strcmp(mode,"release-hang"))sleep(10);return !strcmp(mode,"release-fail")?-1:0;}
static uid_t fake_uid(void){mode=getenv("MODE");return !strcmp(mode,"nonroot")?501:0;}
static void *fake_open(const char *path,int flags){assert(!strcmp(path,"/System/Library/Frameworks/IOKit.framework/IOKit"));assert(flags==(RTLD_LAZY|RTLD_LOCAL));record("open\n");return !strcmp(mode,"no-lib")?NULL:(void*)1;}
static void *fake_symbol(void *lib,const char *name){assert(lib==(void*)1);if(!strcmp(name,"IOPMAssertionDeclareUserActivity"))return !strcmp(mode,"no-declare")?NULL:(void*)fake_declare;assert(!strcmp(name,"IOPMAssertionRelease"));return !strcmp(mode,"no-release")?NULL:(void*)fake_release;}
static int fake_close(void *lib){assert(lib==(void*)1);record("close\n");return 0;}
#define geteuid fake_uid
#define dlopen fake_open
#define dlsym fake_symbol
#define dlclose fake_close
''';(a.output/'wake-host.h').write_text(header);exe=a.output/'host-test';subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-DRIVER_WAKE_HOST_TEST','-DRIVER_WAKE_SECONDS=1','-I',str(a.output),str(source),'-o',str(exe)],check=True)
import os
cases=[]
for mode,rc,decl,release in [('success',0,1,1),('already-awake',0,1,1),('dark',0,1,1),('id-zero',0,1,1),('nonroot',77,0,0),('no-lib',20,0,0),('no-declare',20,0,0),('no-release',20,0,0),('declare-fail',21,1,0),('release-fail',22,1,1),('declare-hang',124,1,0),('release-hang',124,1,1)]:
 trace=a.output/(mode+'.trace');env=dict(os.environ,MODE=mode,TRACE=str(trace));r=subprocess.run([str(exe)],env=env,capture_output=True,text=True,timeout=4);assert r.returncode==rc,(mode,r.returncode,r.stderr);events=trace.read_text().splitlines() if trace.exists() else [];assert events.count('declare')==decl and events.count('release')==release
 assert 'physical_wake_verified=1' not in r.stdout
 if rc==124:assert 'indeterminate retry_permitted=0' in r.stderr
 cases.append({'name':mode,'exit':rc,'declarations':decl,'releases':release,'passed':True});(a.output/(mode+'.txt')).write_text(r.stdout+r.stderr)
trace=a.output/'bad-arguments.trace';r=subprocess.run([str(exe),'unexpected'],env=dict(os.environ,MODE='success',TRACE=str(trace)),timeout=4);assert r.returncode==2 and not trace.exists();cases.append({'name':'bad-arguments','passed':True})
s=source.read_text();assert not any(token in s for token in ['IOConnectCall','IOHID','IOPMAssertionCreate','sleep(','usleep(','system(','reboot('])
report={'passed':True,'device_access':False,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'sanitizers':['address','undefined'],'actual_process_deadline_scaled_3s_to_1s':True,'cases':cases,'ui_lock_state_and_powerd_cleanup_unmodeled':True};(a.output/'report.json').write_text(json.dumps(report,indent=2));print(len(cases),'actual-source subprocess cases passed; no UI/authentication claim')
