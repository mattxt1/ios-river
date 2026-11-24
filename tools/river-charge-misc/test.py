#!/usr/bin/env python3
"""Actual candidate handler with bounded observer/map/sysctl boundary fixtures."""
from pathlib import Path
import argparse,hashlib,json,subprocess,difflib
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);repo=Path(__file__).resolve().parents[2];header=Path(__file__).with_name('river_charge_misc_observe.h')
h=r'''
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <errno.h>
typedef uintptr_t vm_offset_t;
struct request{void *newptr,*oldptr;size_t oldlen;};
#define SYSCTL_HANDLER_ARGS (void *oidp,void *unused,int unused2,struct request *req)
#define SYSCTL_PROC(...)
static bool root=true;static int ri_power_ready=1,ri_power_busy;
static vm_offset_t ri_charge_chgr=4,ri_charge_dcdc=5;
static unsigned maps,mmio,reads,copies,fail_read,fail_map,duplicate,missing,change;
static uint32_t chiptype=0x51,chipsub=0x25,version=0x30000000,wdvalue,bitevalue;
static bool after;static char output[512];static int copy_error;
static int kauth_cred_get(void){return 1;}static bool kauth_cred_issuser(int x){(void)x;return root;}
static vm_offset_t ri_map(vm_offset_t pa){assert(ri_power_busy==1);maps++;if(maps==fail_map)return 0;if(pa==0x200f000)return 1;if(pa==0x2c00000+7*0x8000)return 2;if(pa==0x2c00000+9*0x8000)return 3;assert(0);return 0;}
static uint32_t ri_rd(vm_offset_t base,unsigned off){assert(ri_power_busy==1 && base==1);mmio++;if(!off)return version;assert(off>=0x800 && off<0xc00 && !(off&3));unsigned i=(off-0x800)/4;
 if(i==7)return ((missing==1?0x200:after&&change==4?0x202:0x201)<<8);
 if(i==9)return ((missing==2?0x215:after&&change==5?0x217:0x216)<<8);
 if(i==8&&duplicate)return (duplicate==1?0x201:0x216)<<8;
 return 0;
}
static bool ri_power_read(vm_offset_t obs,unsigned reg,unsigned size,uint32_t *out){assert(ri_power_busy==1 && size==1);reads++;if(reads==fail_read)return false;
 static const uintptr_t banks[]={2,2,5,4,4,3,3,3,3,4,4,5,2,2};
 static const unsigned offsets[]={4,5,0xb,6,0x42,4,5,0x51,0x53,0x42,6,0xb,4,5};
 assert(reads<=14 && obs==banks[reads-1] && reg==offsets[reads-1]);
 uint32_t val=0;
 if(obs==2)val=reg==4?chiptype:chipsub;
 else if(obs==3)val=reg==4?0xa1:reg==5?0xb2:reg==0x51?wdvalue:bitevalue;
 else if(obs==4)val=reg==6?7:0;
 else val=0x95;
 if(reads>=10 && ((change==1&&obs==4&&reg==0x42)||(change==2&&obs==4&&reg==6)||(change==3&&obs==5)))val^=1;
 if(reads>=13&&((change==6&&reg==4)||(change==7&&reg==5)))val^=1;
 if(reads==14)after=true;*out=val;return true;
}
static int sysctl_handle_string(void *o,char *s,int n,struct request*r){(void)o;(void)n;(void)r;assert(!ri_power_busy);copies++;assert(strlen(s)<sizeof(output));strcpy(output,s);return copy_error;}
#include "river_charge_misc_observe.h"
static void reset(void){root=true;ri_power_ready=1;ri_power_busy=0;ri_charge_chgr=4;ri_charge_dcdc=5;ri_charge_misc_consumed=0;maps=mmio=reads=copies=fail_read=fail_map=duplicate=missing=change=0;chiptype=0x51;chipsub=0x25;version=0x30000000;wdvalue=bitevalue=0;after=false;copy_error=0;output[0]=0;}
static int run(void *write,void *read,size_t len){struct request req={write,read,len};return river_charge_misc_observe_sysctl(NULL,NULL,0,&req);}
int main(void){unsigned cases=0;
 reset();root=false;assert(run(NULL,(void*)1,512)==EPERM&&!maps&&!reads);cases++;
 reset();assert(run((void*)1,(void*)1,512)==EPERM&&!maps);cases++;
 reset();assert(run(NULL,NULL,512)==EINVAL&&!maps);cases++;
 reset();assert(run(NULL,(void*)1,511)==EINVAL&&!maps);cases++;
 reset();ri_power_ready=0;assert(run(NULL,(void*)1,512)==ENXIO&&!maps);cases++;
 reset();ri_charge_chgr=0;assert(run(NULL,(void*)1,512)==ENXIO&&!maps);cases++;
 reset();ri_power_busy=1;assert(run(NULL,(void*)1,512)==EBUSY&&!maps&&!ri_charge_misc_consumed);cases++;
 for(unsigned n=1;n<=3;n++){reset();fail_map=n;assert(run(NULL,(void*)1,512)==EIO&&!ri_power_busy&&ri_charge_misc_consumed&&!copies);cases++;}
 for(unsigned n=1;n<=2;n++){reset();duplicate=n;assert(run(NULL,(void*)1,512)==ENXIO&&!reads&&maps==1&&!ri_power_busy);cases++;reset();missing=n;assert(run(NULL,(void*)1,512)==ENXIO&&!reads&&maps==1);cases++;}
 for(unsigned n=1;n<=14;n++){reset();fail_read=n;assert(run(NULL,(void*)1,512)==EIO&&reads==n&&!copies&&!ri_power_busy&&ri_charge_misc_consumed);cases++;}
 for(unsigned n=1;n<=7;n++){reset();change=n;assert(run(NULL,(void*)1,512)==EAGAIN&&!copies&&!ri_power_busy);cases++;}
 for(unsigned n=0;n<256;n++){
  reset();chiptype=n;if(n!=0x51){assert(run(NULL,(void*)1,512)==ENOTSUP&&reads==2&&!copies&&!ri_power_busy);cases++;}
  reset();chipsub=n;if(n!=0x25){assert(run(NULL,(void*)1,512)==ENOTSUP&&reads==2&&!copies);cases++;}
  reset();wdvalue=n;bitevalue=255-n;assert(run(NULL,(void*)1,512)==0&&reads==14&&maps==3&&mmio==259&&copies==1&&!ri_power_busy);
  char field[64];snprintf(field,sizeof(field),"wd_cfg=%#x snarl_bark_bite=%#x",n,255-n);assert(strstr(output,field)&&strstr(output,"chip_type=0x51 chip_subtype=0x25")&&strstr(output,"misc_type_raw=0xa1 misc_subtype_raw=0xb2"));
  unsigned oldmaps=maps,oldreads=reads;assert(run(NULL,(void*)1,512)==EALREADY&&maps==oldmaps&&reads==oldreads&&!ri_power_busy);cases++;
 }
 reset();version=0;assert(run(NULL,(void*)1,512)==ENOTSUP&&!reads&&!ri_power_busy);cases++;
 reset();ri_charge_dcdc=0;assert(run(NULL,(void*)1,512)==ENXIO&&!maps);cases++;
 reset();copy_error=EFAULT;assert(run(NULL,(void*)1,512)==EFAULT&&reads==14&&!ri_power_busy&&ri_charge_misc_consumed);unsigned old=reads;assert(run(NULL,(void*)1,512)==EALREADY&&reads==old);cases++;
 printf("%u actual-handler cases pass; production REVIDidentity,14readallowlist,PPIDunique/brackets/no-repeat\n",cases);
}
'''
(a.output/'test.c').write_text(h);subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(header.parent),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True);r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip());(a.output/'result.txt').write_text(r.stdout);s=header.read_text();assert all(token not in s for token in ['ri_wr(', 'ri_spmi_write(', 'ri_reset_wr(', '0x43,', 'PE_parse_boot_argn'])
# Patch exact0377, including actual candidate header, no native tree clone.
base=repo.parents[1]/'work/build/river-1e35632bc8f3-sK2ZGx/dxb/xnu';old=(base/'bsd/dev/sweet_keys.c').read_text();start=old.index('static bool\nri_power_read(');end=old.index('\n}\n',start)+3;new=old[:end]+'\n#include "river_charge_misc_observe.h"\n'+old[end:];name='bsd/dev/sweet_keys.c';hn='bsd/dev/river_charge_misc_observe.h';patch='diff --git a/'+name+' b/'+name+'\n'+''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/'+name,tofile='b/'+name))+'diff --git a/'+hn+' b/'+hn+'\n'+''.join(difflib.unified_diff([],s.splitlines(True),fromfile='/dev/null',tofile='b/'+hn));(repo/'xnu/candidates/river-charge-misc-observe.patch').write_text(patch)
folder=a.output/'patchcheck/bsd/dev';folder.mkdir(parents=True);(folder/'sweet_keys.c').write_text(old);subprocess.run(['patch','--batch','--fuzz=0','-p1','-d',str(a.output/'patchcheck')],input=patch,text=True,capture_output=True,check=True);assert (folder/'sweet_keys.c').read_text()==new and (folder/'river_charge_misc_observe.h').read_text()==s
report={'passed':True,'device_access':False,'native_kernel_build':False,'pmic_writes':False,'cases':int(r.stdout.split()[0]),'default_off':'Explicit fixed512bytebuffer rootread only; no init/bootflag/probe','pmic_reads_max':14,'arbiter_mmio_reads_max':259,'header_sha256':hashlib.sha256(header.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'patch_base_fb_boot':'exact0377','stdout':r.stdout};(a.output/'report.json').write_text(json.dumps(report,indent=2))
