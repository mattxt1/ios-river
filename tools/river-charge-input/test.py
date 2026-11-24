#!/usr/bin/env python3
"""Actual fixed-input handler with observer/map/copyout fixtures; no native build."""
from pathlib import Path
import argparse,hashlib,json,subprocess,difflib,importlib.util,sys
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
folder=Path(__file__).resolve().parent;repo=folder.parents[1];header=folder/'river_charge_input_observe.h'
h=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
#include <pthread.h>
typedef uintptr_t vm_offset_t;
struct sysctl_oid{int unused;};struct sysctl_req{void *newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid *oidp,void *unused,int unused2,struct sysctl_req *req)
#define SYSCTL_PROC(...)
static bool root=true;static int ri_power_ready=1,ri_power_busy;
static unsigned maps,mmio,reads,copies,fail_read,fail_map,missing,duplicate,change,reverse_change;
static uint32_t chiptype=0x51,chipsub=0x25,version=0x30000000,raw[10];
static bool version_change;static int copy_error;static _Thread_local char output[512];
static pthread_mutex_t mutex=PTHREAD_MUTEX_INITIALIZER;static pthread_cond_t cond=PTHREAD_COND_INITIALIZER;
static bool pause_map,entered,resume_map;
static unsigned ppids[]={0x201,0x210,0x211,0x212,0x213,0x215,0x248};
static int kauth_cred_get(void){return 1;}static bool kauth_cred_issuser(int x){(void)x;return root;}
static vm_offset_t ri_map(vm_offset_t pa){assert(ri_power_busy==1);maps++;
 if(pause_map){pthread_mutex_lock(&mutex);entered=true;pthread_cond_broadcast(&cond);while(!resume_map)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);}
 if(maps==fail_map)return 0;if(pa==0x200f000)return 1;
 for(unsigned j=0;j<7;j++)if(pa==0x2c00000+(10+j)*0x8000)return 2+j;assert(0);return 0;
}
static uint32_t ri_rd(vm_offset_t base,unsigned off){assert(ri_power_busy==1&&base==1);mmio++;
 if(!off)return version^(reads==30&&version_change?1:0);
 assert(off>=0x800&&off<0xc00&&!(off&3));unsigned i=(off-0x800)/4;
 for(unsigned j=0;j<7;j++)if(i==10+j)return (missing==j+1?0:reads==30&&reverse_change==j+1?0x2ff:ppids[j])<<8;
 if(i==20&&duplicate)return ppids[duplicate-1]<<8;return 0;
}
static bool ri_power_read(vm_offset_t obs,unsigned reg,unsigned size,uint32_t *out){assert(ri_power_busy==1&&size==1);reads++;if(reads==fail_read)return false;
 static const unsigned banks[]={2,2,4,3,3,5,8,7,7,6,6,4,4,6,3,5,8,7,7,6,6,4,4,6,3,3,3,4,2,2};
 static const unsigned regs[]={4,5,0xb,6,0x42,0x10,8,0xb,6,7,8,7,6,0x70,0x90,0x10,8,0xb,6,7,8,7,6,0x70,0x90,0x42,6,0xb,4,5};
 assert(reads<=30&&obs==banks[reads-1]&&reg==regs[reads-1]);
 uint32_t val=obs==2?(reg==4?chiptype:chipsub):reg==0xb&&obs==4?0x95:reg==6&&obs==3?0x47:0;
 if(reads>=6&&reads<=25)val=raw[(reads-6)%10];if(reads==change)val^=1;*out=val;return true;
}
static int sysctl_handle_string(struct sysctl_oid *o,char*s,int n,struct sysctl_req*r){(void)o;(void)n;(void)r;__atomic_add_fetch(&copies,1,__ATOMIC_RELAXED);assert(strlen(s)<sizeof(output));strcpy(output,s);return copy_error;}
#include "river_charge_input_observe.h"
static void reset(void){root=true;ri_power_ready=1;ri_power_busy=0;ri_charge_input_cache_state=ri_charge_input_cache_error=0;memset(ri_charge_input_cache_result,0,512);maps=mmio=reads=copies=fail_read=fail_map=missing=duplicate=change=reverse_change=0;version=0x30000000;chiptype=0x51;chipsub=0x25;version_change=false;copy_error=0;output[0]=0;pause_map=entered=resume_map=false;memset(raw,0,sizeof(raw));}
static int call(void*w,void*r,size_t len){struct sysctl_req req={w,r,len};return river_charge_input_observe_sysctl(NULL,NULL,0,&req);}
static unsigned replays;
static int run(void){int error=call(NULL,(void*)1,512);if(ri_charge_input_cache_state==2){unsigned m=maps,r=reads,v=mmio;char s[512];strcpy(s,output);assert(call(NULL,(void*)1,512)==error&&maps==m&&reads==r&&mmio==v&&!strcmp(s,output));replays++;}return error;}
static void *reader(void*x){(void)x;assert(call(NULL,(void*)1,512)==0);return NULL;}
int main(void){unsigned cases=0;static const char *names[]={"batif_rt","qg_status1","typec_misc","typec_snk","apsd_status","apsd_result","icl_status","icl_max_status","usb_icl_cfg","jeita_cfg"};
 reset();root=false;assert(call(NULL,(void*)1,512)==EPERM&&!maps);cases++;
 reset();assert(call((void*)1,(void*)1,512)==EPERM&&!maps);cases++;
 reset();assert(call(NULL,NULL,512)==EINVAL&&!maps);cases++;
 reset();assert(call(NULL,(void*)1,511)==EINVAL&&!maps);cases++;
 reset();ri_power_ready=0;assert(run()==ENXIO&&!maps&&!ri_charge_input_cache_state);cases++;
 reset();ri_power_busy=1;assert(run()==EBUSY&&!maps&&!ri_charge_input_cache_state);cases++;
 for(unsigned i=1;i<=8;i++){reset();fail_map=i;assert(run()==EIO&&!copies&&!ri_power_busy);cases++;}
 for(unsigned i=1;i<=7;i++){
  reset();missing=i;assert(run()==ENXIO&&!reads&&maps==1);cases++;
  reset();duplicate=i;assert(run()==ENXIO&&!reads&&maps==1);cases++;
  reset();reverse_change=i;assert(run()==EAGAIN&&!copies);cases++;
 }
 for(unsigned i=1;i<=30;i++){reset();fail_read=i;assert(run()==EIO&&reads==i&&!copies&&!ri_power_busy);cases++;}
 for(unsigned i=16;i<=30;i++){reset();change=i;assert(run()==EAGAIN&&!copies);cases++;}
 reset();version_change=true;assert(run()==EAGAIN&&!copies);cases++;
 for(unsigned i=0;i<256;i++){
  reset();chiptype=i;if(i!=0x51){assert(run()==ENOTSUP&&reads==2&&!copies);cases++;}
  reset();chipsub=i;if(i!=0x25){assert(run()==ENOTSUP&&reads==2&&!copies);cases++;}
  for(unsigned j=0;j<10;j++){reset();raw[j]=i;assert(run()==0&&reads==30&&maps==8&&mmio==265&&!ri_power_busy);assert(strstr(output,"brackets_unchanged=1 atomic_snapshot=0"));char field[64];snprintf(field,sizeof(field)," %s=%#x ",names[j],i);assert(strstr(output,field));cases++;}
 }
 reset();version=0;assert(run()==ENOTSUP&&!reads);cases++;
 reset();version=0x2000ffff;assert(run()==ENOTSUP&&!reads);cases++;reset();version=0x50000000;assert(run()==ENOTSUP&&!reads);cases++;
 reset();version=0x20010000;assert(run()==0);cases++;reset();version=0x4fffffff;assert(run()==0);cases++;
 reset();copy_error=EFAULT;assert(run()==EFAULT&&reads==30);copy_error=0;assert(run()==0&&reads==30);cases++;
 reset();assert(run()==0);char saved[512];strcpy(saved,output);ri_power_ready=0;ri_power_busy=1;assert(run()==0&&!strcmp(output,saved)&&ri_power_busy==1);cases++;
 root=false;assert(call(NULL,(void*)1,512)==EPERM);root=true;assert(call((void*)1,(void*)1,512)==EPERM);assert(call(NULL,NULL,512)==EINVAL);assert(call(NULL,(void*)1,511)==EINVAL);cases+=4;
 reset();pause_map=true;pthread_t owner;assert(!pthread_create(&owner,NULL,reader,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);
 assert(call(NULL,(void*)1,512)==EBUSY&&maps==1&&!reads&&!mmio);pthread_mutex_lock(&mutex);resume_map=true;pthread_cond_broadcast(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(owner,NULL));cases++;
 pthread_t threads[16];for(unsigned i=0;i<16;i++)assert(!pthread_create(&threads[i],NULL,reader,NULL));for(unsigned i=0;i<16;i++)assert(!pthread_join(threads[i],NULL));assert(reads==30&&maps==8&&mmio==265&&copies==17);cases+=16;
 reset();for(unsigned j=0;j<10;j++)raw[j]=255;assert(run()==0);puts(output);cases++;
 printf("%u cases and %u replay checks pass\n",cases,replays);
}
'''
(a.output/'test.c').write_text(h)
for label,flags in [('asan',['-fsanitize=address,undefined']),('tsan',['-fsanitize=thread'])]:
 binary=a.output/label
 subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-pthread',*flags,'-I',str(folder),str(a.output/'test.c'),'-o',str(binary)],check=True)
 result=subprocess.run([str(binary)],capture_output=True,text=True,check=True)
 (a.output/(label+'.txt')).write_text(result.stdout)
print(result.stdout.strip())
# Decode the actual maximum-byte fixture response, then reject malformed claims.
spec=importlib.util.spec_from_file_location('input_decode',folder/'decode.py');decoder=importlib.util.module_from_spec(spec);spec.loader.exec_module(decoder)
line=result.stdout.splitlines()[0];decoded=decoder.decode(line)
assert all(r['raw']==255 for r in decoded['snapshot']['registers'].values())
assert not decoded['validation']['charge_enable_approved'] and not decoded['instantaneous_atomic_snapshot']
decode_cases=1
for bad in [line+' protocol=1',line.replace('atomic_snapshot=0','atomic_snapshot=1'),line.replace('batif_rt=0xff','batif_rt=-1'),line.replace('identity_verified=1','identity_verified=0'),line.replace('temperature_measured=0','temperature_measured=1'),line.replace('qg_status1=0xff ','')]:
 try:decoder.decode(bad);raise AssertionError('accepted malformed snapshot')
 except ValueError:decode_cases+=1
(a.output/'decoded-fixture.json').write_text(json.dumps(decoded,indent=2)+'\n')
# Small saved, verified exact0377+cached-MISC source fixture, never a build tree.
base=repo.parents[1]/'outputs/charge-misc-cache-host-final/full/bsd/dev';old=(base/'sweet_keys.c').read_text();misc=(base/'river_charge_misc_observe.h').read_bytes()
assert misc==(folder.parent/'river-charge-misc-cache/river_charge_misc_observe_cached.h').read_bytes()
assert old.count('#include "river_charge_misc_observe.h"')==1
new=old.replace('#include "river_charge_misc_observe.h"','#include "river_charge_misc_observe.h"\n#include "river_charge_input_observe.h"')
s=header.read_text();name='bsd/dev/sweet_keys.c';hn='bsd/dev/river_charge_input_observe.h'
patch='diff --git a/'+name+' b/'+name+'\n'+''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))+'diff --git a/'+hn+' b/'+hn+'\n'+''.join(difflib.unified_diff([],s.splitlines(True),fromfile='/dev/null',tofile='b/'+hn))
patchpath=repo/'xnu/candidates/river-charge-input-over-cached-misc.patch';patchpath.write_text(patch)
target=a.output/'patchcheck';dest=target/'bsd/dev';dest.mkdir(parents=True);(dest/'sweet_keys.c').write_text(old);(dest/'river_charge_misc_observe.h').write_bytes(misc)
subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(target)],input=patch,text=True,capture_output=True,check=True)
assert (dest/'sweet_keys.c').read_text()==new and (dest/'river_charge_input_observe.h').read_text()==s and (dest/'river_charge_misc_observe.h').read_bytes()==misc
assert all(token not in s for token in ['ri_wr(', 'ri_spmi_write(', 'ri_reset_wr(', 'PE_parse_boot_argn', '0x43,', '0x47,'])
report={'passed':True,'decode_cases':decode_cases,'stdout':result.stdout.strip().splitlines()[-1],'sanitizers':['address','undefined','thread'],'hardware_access':False,'native_build':False,'max_pmic_reads':30,'max_arbiter_reads':265,'max_maps':8,'replay_hardware_operations':0,'original_misc_header_unchanged':True,'patch_fuzz':0,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [header,Path(__file__),folder/'decode.py',patchpath,base/'sweet_keys.c',base/'river_charge_misc_observe.h']}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
