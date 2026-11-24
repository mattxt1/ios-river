#!/usr/bin/env python3
"""Actual passive ADC-context handler; shared fixed-observer fixture boundaries."""
from pathlib import Path
import argparse,ast,difflib,hashlib,importlib.util,json,subprocess,sys
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
folder=Path(__file__).resolve().parent;repo=folder.parents[1]
original=folder.parent/'river-charge-input/test.py';tree=ast.parse(original.read_text());h=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='h' for t in n.targets))
h=h[:h.index('int main(void)')]
h=h.replace('ri_charge_input','ri_adc_context').replace('river_charge_input','river_adc_context')
h=h.replace('raw[10]','raw[9]').replace('0x201,0x210,0x211,0x212,0x213,0x215,0x248','0x201,0x231,0x216,0x212')
h=h.replace('j<7','j<4').replace('reads==30','reads==22').replace('off<0xc00','off<0x1000')
h=h.replace('static bool version_change;', 'static unsigned upper_duplicate;static bool upper_adc;static uint32_t owner_raw;static bool owner_change;static bool version_change;')
h=h.replace('if(pa==0x200f000)return 1;', 'if(pa==0x200f000)return 1;if(pa==0x200a000)return 66;')
h=h.replace('assert(ri_power_busy==1&&base==1);mmio++;','assert(ri_power_busy==1);mmio++;if(base==66){assert(off==0x700+11*4);return owner_raw^(reads==22&&owner_change?1:0);}assert(base==1);')
h=h.replace('2,2,4,3,3,5,8,7,7,6,6,4,4,6,3,5,8,7,7,6,6,4,4,6,3,3,3,4,2,2','2,2,3,3,3,3,3,3,3,4,5,3,3,3,3,3,3,3,4,5,2,2')
h=h.replace('4,5,0xb,6,0x42,0x10,8,0xb,6,7,8,7,6,0x70,0x90,0x10,8,0xb,6,7,8,7,6,0x70,0x90,0x42,6,0xb,4,5','4,5,8,0x42,0x43,0x44,0x45,0x46,0x47,0x70,0x82,8,0x42,0x43,0x44,0x45,0x46,0x47,0x70,0x82,4,5')
h=h.replace('reads<=30','reads<=22').replace('if(reads>=6&&reads<=25)val=raw[(reads-6)%10]','if(reads>=3&&reads<=20)val=raw[(reads-3)%9]')
h=h.replace('version_change=false;', 'upper_duplicate=0;upper_adc=false;owner_raw=0;owner_change=false;version_change=false;')
h=h.replace('unsigned i=(off-0x800)/4;','unsigned i=(off-0x800)/4;if(i==400){if(upper_duplicate)return ppids[upper_duplicate-1]<<8;if(upper_adc)return ppids[1]<<8;}if(upper_adc&&i==11)return 0;')
h+=r'''
int main(void){unsigned cases=0;static const char *names[]={"adc_status","adc_dig_param","adc_avg","adc_channel","adc_settle","adc_enable","adc_request","thermreg_sources","batif_adc_channels"};
 reset();root=false;assert(call(NULL,(void*)1,512)==EPERM&&!maps);cases++;
 reset();assert(call((void*)1,(void*)1,512)==EPERM&&!maps);cases++;
 reset();assert(call(NULL,NULL,512)==EINVAL&&!maps);cases++;
 reset();assert(call(NULL,(void*)1,511)==EINVAL&&!maps);cases++;
 reset();ri_power_ready=0;assert(run()==ENXIO&&!maps&&!ri_adc_context_cache_state);cases++;
 reset();ri_power_busy=1;assert(run()==EBUSY&&!maps&&!ri_adc_context_cache_state);cases++;
 for(unsigned i=1;i<=6;i++){reset();fail_map=i;assert(run()==EIO&&!copies&&!ri_power_busy);cases++;}
 for(unsigned i=1;i<=4;i++){
  reset();missing=i;assert(run()==ENXIO&&!reads&&maps==1);cases++;
  reset();duplicate=i;assert(run()==ENXIO&&!reads&&maps==1);cases++;
  reset();reverse_change=i;assert(run()==EAGAIN&&!copies);cases++;
 }
 for(unsigned i=1;i<=4;i++){reset();upper_duplicate=i;assert(run()==ENXIO&&!reads&&maps==1);cases++;}
 reset();upper_adc=true;assert(run()==ENOTSUP&&!reads&&maps==1);cases++;
 for(unsigned i=1;i<=22;i++){reset();fail_read=i;assert(run()==EIO&&reads==i&&!copies&&!ri_power_busy);cases++;}
 for(unsigned i=12;i<=22;i++){reset();change=i;assert(run()==EAGAIN&&!copies);cases++;}
 reset();version_change=true;assert(run()==EAGAIN&&!copies);cases++;
 reset();owner_change=true;assert(run()==EAGAIN&&!copies);cases++;
 for(unsigned i=0;i<256;i++){
  reset();chiptype=i;if(i!=0x51){assert(run()==ENOTSUP&&reads==2&&!copies&&maps==5);cases++;}
  reset();chipsub=i;if(i!=0x25){assert(run()==ENOTSUP&&reads==2&&!copies&&maps==5);cases++;}
  for(unsigned j=0;j<9;j++){reset();raw[j]=i;assert(run()==0&&reads==22&&maps==6&&mmio==520&&!ri_power_busy);char field[64];snprintf(field,sizeof(field)," %s=%#x ",names[j],i);assert(strstr(output,field));assert(strstr(output,"ownership_verified=0 protection_verified=0 temperature_measured=0"));cases++;}
 }
 for(unsigned i=0;i<8;i++){reset();owner_raw=0x80000000|i;assert(run()==0);char field[64];snprintf(field,sizeof(field),"adc_owner_raw=%#x",owner_raw);assert(strstr(output,field));cases++;}
 reset();version=0x2000ffff;assert(run()==ENOTSUP&&!reads);cases++;
 reset();version=0x50000000;assert(run()==ENOTSUP&&!reads);cases++;
 reset();version=0x20010000;assert(run()==0);cases++;
 reset();version=0x4fffffff;assert(run()==0);cases++;
 reset();copy_error=EFAULT;assert(run()==EFAULT&&reads==22);copy_error=0;assert(run()==0&&reads==22);cases++;
 reset();assert(run()==0);char saved[512];strcpy(saved,output);ri_power_ready=0;ri_power_busy=1;assert(run()==0&&!strcmp(output,saved)&&ri_power_busy==1);cases++;
 root=false;assert(call(NULL,(void*)1,512)==EPERM);root=true;assert(call((void*)1,(void*)1,512)==EPERM);assert(call(NULL,NULL,512)==EINVAL);assert(call(NULL,(void*)1,511)==EINVAL);cases+=4;
 reset();pause_map=true;pthread_t owner;assert(!pthread_create(&owner,NULL,reader,NULL));pthread_mutex_lock(&mutex);while(!entered)pthread_cond_wait(&cond,&mutex);pthread_mutex_unlock(&mutex);
 assert(call(NULL,(void*)1,512)==EBUSY&&maps==1&&!reads&&!mmio);pthread_mutex_lock(&mutex);resume_map=true;pthread_cond_broadcast(&cond);pthread_mutex_unlock(&mutex);assert(!pthread_join(owner,NULL));cases++;
 pthread_t threads[16];for(unsigned i=0;i<16;i++)assert(!pthread_create(&threads[i],NULL,reader,NULL));for(unsigned i=0;i<16;i++)assert(!pthread_join(threads[i],NULL));assert(reads==22&&maps==6&&mmio==520&&copies==17);cases+=16;
 reset();for(unsigned j=0;j<9;j++)raw[j]=255;owner_raw=0xffffffff;assert(run()==0);puts(output);cases++;
 printf("%u cases and %u replay checks pass\n",cases,replays);
}
'''
(a.output/'test.c').write_text(h)
for label,flag in [('asan','address,undefined'),('tsan','thread')]:
 binary=a.output/label;subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-pthread','-fsanitize='+flag,'-I',str(folder),str(a.output/'test.c'),'-o',str(binary)],check=True)
 result=subprocess.run([str(binary)],capture_output=True,text=True,check=True);(a.output/(label+'.txt')).write_text(result.stdout)
print(result.stdout.strip())
# Version-sensitive interpretation tests never convert permission to exclusivity.
spec=importlib.util.spec_from_file_location('adc_interpret',folder/'interpret.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);interpret_cases=0
for version in [0x20010000,0x2fffffff,0x30000000,0x4fffffff]:
 for owner in range(256):
  for digital in range(256):
   r=m.interpret(version,11,owner,1,digital,0,0x4a,0,0,0,0x13,0x14)
   assert r['stock_linux_write_mode_allowed']==((owner&7)==0 if version<0x30000000 else True)
   assert r['adc_cal_val']==(digital>>6)&1 and r['adc_cal_selection']==(digital>>4)&3 and r['adc_decimation']==(digital>>2)&3
   assert not r['ownership_verified'] and not r['battery_thermal_protection_verified'] and not r['charge_enable_approved'];interpret_cases+=1
for version in [0,0x2000ffff,0x50000000,0xffffffff]:assert m.interpret(version,11,0,0,0,0,0,0,0,0,0,0)['state']=='unavailable';interpret_cases+=1
# Build only source delta against saved exact cached-MISC+input fixture.
base=repo.parents[1]/'outputs/charge-input-host-final/patchcheck/bsd/dev';old=(base/'sweet_keys.c').read_text()
assert old.count('#include "river_charge_input_observe.h"')==1
new=old.replace('#include "river_charge_input_observe.h"','#include "river_charge_input_observe.h"\n#include "river_adc_context_observe.h"')
s=(folder/'river_adc_context_observe.h').read_text();name='bsd/dev/sweet_keys.c';hn='bsd/dev/river_adc_context_observe.h'
patch='diff --git a/'+name+' b/'+name+'\n'+''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))+'diff --git a/'+hn+' b/'+hn+'\n'+''.join(difflib.unified_diff([],s.splitlines(True),fromfile='/dev/null',tofile='b/'+hn))
patchpath=repo/'xnu/candidates/river-adc-context-over-charge-input.patch';patchpath.write_text(patch)
target=a.output/'patchcheck';dest=target/'bsd/dev';dest.mkdir(parents=True)
for n in ['sweet_keys.c','river_charge_input_observe.h','river_charge_misc_observe.h']:(dest/n).write_bytes((base/n).read_bytes())
subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(target)],input=patch,text=True,capture_output=True,check=True)
assert (dest/'sweet_keys.c').read_text()==new and (dest/'river_adc_context_observe.h').read_text()==s
for n in ['river_charge_input_observe.h','river_charge_misc_observe.h']:assert (dest/n).read_bytes()==(base/n).read_bytes()
assert all(token not in s for token in ['ri_wr(', 'ri_spmi_write(', 'ri_reset_wr(', 'PE_parse_boot_argn','0x50,','0x51,','0x3f,'])
report={'passed':True,'handler_stdout':result.stdout.strip().splitlines()[-1],'interpret_cases':interpret_cases,'sanitizers':['address','undefined','thread'],'native_build':False,'hardware_access':False,'max_pmic_reads':22,'max_mmio_reads':520,'max_maps':6,'old_handlers_unchanged':True,'patch_fuzz':0,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [folder/'river_adc_context_observe.h',folder/'interpret.py',Path(__file__),original,patchpath,base/'sweet_keys.c']}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
