#!/usr/bin/env python3
"""Compile actual cached handler; extend the original acquisition fixtures with replay/races."""
from pathlib import Path
import argparse, ast, hashlib, json, subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
folder=Path(__file__).resolve().parent;repo=folder.parents[1]
original=folder.parent/'river-charge-misc/test.py'
tree=ast.parse(original.read_text());h=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='h' for t in n.targets))
h=h.replace('#include <errno.h>','#include <errno.h>\n#include <pthread.h>')
h=h.replace('struct request','struct sysctl_req').replace('void *oidp','struct sysctl_oid *oidp')
h=h.replace('typedef uintptr_t vm_offset_t;','typedef uintptr_t vm_offset_t;\nstruct sysctl_oid {int unused;};\nstatic pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;\nstatic pthread_cond_t cond=PTHREAD_COND_INITIALIZER;\nstatic bool pause_map, entered, resume_map;')
h=h.replace('static char output[512]','static _Thread_local char output[512]')
h=h.replace('maps++;if(maps==fail_map)', '''maps++;if(pause_map){pthread_mutex_lock(&mutex);entered=true;pthread_cond_broadcast(&cond);while(!resume_map)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);}if(maps==fail_map)''')
h=h.replace('sysctl_handle_string(void *o','sysctl_handle_string(struct sysctl_oid *o')
h=h.replace('assert(!ri_power_busy);copies++;','__atomic_add_fetch(&copies,1,__ATOMIC_RELAXED);')
h=h.replace('#include "river_charge_misc_observe.h"','#include "river_charge_misc_observe_cached.h"')
h=h.replace('ri_charge_misc_consumed=0','ri_charge_misc_cache_state=0;ri_charge_misc_cache_error=0;memset(ri_charge_misc_cache_result,0,512);pause_map=entered=resume_map=false')
h=h.replace('ri_charge_misc_consumed','ri_charge_misc_cache_state')
h=h.replace('static int run(void *write','static int raw_run(void *write')
pos=h.index('int main(void)')
h=h[:pos]+r'''
static unsigned replays;
static int run(void *write,void *read,size_t len){
 int error=raw_run(write,read,len);
 if(ri_charge_misc_cache_state==2 && !write && read && len>=512 && root){
  unsigned m=maps,r=reads,v=mmio;char saved[512];strcpy(saved,output);
  assert(raw_run(write,read,len)==error && maps==m && reads==r && mmio==v);
  assert(!strcmp(saved,output));replays++;
 }
 return error;
}
static void *owner(void *unused){(void)unused;assert(raw_run(NULL,(void*)1,512)==0);return NULL;}
''' + h[pos:]
h=h.replace('==EALREADY','==0').replace('copies==1','copies==2')
h=h.replace('assert(run(NULL,(void*)1,512)==0&&reads==old);cases++;','assert(run(NULL,(void*)1,512)==EFAULT&&reads==old);copy_error=0;assert(run(NULL,(void*)1,512)==0&&reads==old);cases++;')
start=h.index(' printf("%u actual-handler')
h=h[:start]+r'''
 /* Cached success remains readable despite changed readiness/charger/busy state. */
 reset();assert(run(NULL,(void*)1,512)==0);char saved[512];strcpy(saved,output);
 unsigned m=maps,r=reads,v=mmio;ri_power_ready=0;ri_charge_chgr=0;ri_charge_dcdc=0;ri_power_busy=1;
 assert(run(NULL,(void*)1,512)==0&&!strcmp(saved,output)&&maps==m&&reads==r&&mmio==v&&ri_power_busy==1);cases++;
 root=false;assert(raw_run(NULL,(void*)1,512)==EPERM);root=true;
 assert(raw_run((void*)1,(void*)1,512)==EPERM);assert(raw_run(NULL,NULL,512)==EINVAL);assert(raw_run(NULL,(void*)1,511)==EINVAL);
 assert(maps==m&&reads==r&&mmio==v);cases+=4;
 /* In-flight reader returns immediately; no second observer starts. */
 reset();pause_map=true;pthread_t thread;assert(!pthread_create(&thread,NULL,owner,NULL));
 pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);
 assert(raw_run(NULL,(void*)1,512)==EBUSY&&maps==1&&reads==0&&mmio==0);
 pthread_mutex_lock(&mutex);resume_map=true;pthread_cond_broadcast(&cond);pthread_mutex_unlock(&mutex);
 assert(!pthread_join(thread,NULL));assert(ri_charge_misc_cache_state==2&&reads==14&&maps==3&&mmio==259);cases++;
 /* Multiple replay callers read one immutable result without hardware. */
 pthread_t readers[16];for(unsigned i=0;i<16;i++)assert(!pthread_create(&readers[i],NULL,owner,NULL));
 for(unsigned i=0;i<16;i++)assert(!pthread_join(readers[i],NULL));
 assert(reads==14&&maps==3&&mmio==259&&copies==17);cases+=16;
 printf("%u actual-handler cases and %u outcome replay checks pass\n",cases,replays);
}
'''
(a.output/'test.c').write_text(h)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-pthread','-I',str(folder),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=thread','-pthread','-I',str(folder),str(a.output/'test.c'),'-o',str(a.output/'test-tsan')],check=True)
thread_result=subprocess.run([str(a.output/'test-tsan')],capture_output=True,text=True,check=True)
assert thread_result.stdout==r.stdout
# Prove the entire acquisition body is unchanged, apart from its output destination/marker.
old=(folder.parent/'river-charge-misc/river_charge_misc_observe.h').read_text();new=(folder/'river_charge_misc_observe_cached.h').read_text()
def acquisition(s):return s[s.index(' int error=EIO;'):s.index('\ndone:')]
expected=acquisition(old).replace(' char note[512];\n','').replace('snprintf(note,sizeof(note),','snprintf(ri_charge_misc_cache_result,sizeof(ri_charge_misc_cache_result),').replace('attempt_consumed=1"','attempt_consumed=1 result_cached=1"')
assert expected==acquisition(new)
assert all(token not in new for token in ['ri_wr(', 'ri_spmi_write(', 'ri_reset_wr(', '0x43,', 'PE_parse_boot_argn'])
# Apply full candidate to a small source fixture; apply delta independently over old candidate.
base=repo.parents[1]/'work/build/river-1e35632bc8f3-sK2ZGx/dxb/xnu/bsd/dev/sweet_keys.c'
for name,patches in [('full',['xnu/candidates/river-charge-misc-observe-cached.patch']),('delta',['xnu/candidates/river-charge-misc-observe.patch','tools/river-charge-misc-cache/result-cache-only.patch'])]:
 target=a.output/name;dest=target/'bsd/dev';dest.mkdir(parents=True);(dest/'sweet_keys.c').write_bytes(base.read_bytes())
 for patch in patches:subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(target)],input=(repo/patch).read_text(),text=True,capture_output=True,check=True)
 assert (dest/'river_charge_misc_observe.h').read_text()==new
assert (a.output/'full/bsd/dev/sweet_keys.c').read_bytes()==(a.output/'delta/bsd/dev/sweet_keys.c').read_bytes()
report={'passed':True,'stdout':r.stdout.strip(),'device_access':False,'native_build':False,'hardware_acquisition_unchanged':True,'patch_equivalence':True,'sanitizers':['address','undefined','thread'],'max_pmic_reads':14,'max_arbiter_reads':259,'replay_hardware_reads':0,'files':{str(f.relative_to(repo)):hashlib.sha256(f.read_bytes()).hexdigest() for f in [folder/'river_charge_misc_observe_cached.h',folder/'result-cache-only.patch',repo/'xnu/candidates/river-charge-misc-observe-cached.patch',Path(__file__),original]}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
