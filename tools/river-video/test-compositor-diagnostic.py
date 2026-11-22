#!/usr/bin/env python3
"""Compare complete old/diagnostic helper verdicts with task API fixtures offline."""
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True);repo=Path(__file__).resolve().parents[2]
harness='''#include <mach/mach.h>
#include <mach-o/dyld_images.h>
#include <mach-o/loader.h>
#include <sys/sysctl.h>
#include <errno.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static int mock_sysctl(int *,u_int,void *,size_t *,void *,size_t);
static kern_return_t mock_task_for_pid(mach_port_name_t,int,mach_port_name_t *);
static kern_return_t mock_task_info(task_name_t,task_flavor_t,task_info_t,mach_msg_type_number_t *);
static kern_return_t mock_read(vm_map_read_t,vm_address_t,vm_size_t,vm_address_t,vm_size_t *);
static kern_return_t mock_deallocate(ipc_space_t,mach_port_name_t);
#define sysctl mock_sysctl
#define task_for_pid mock_task_for_pid
#define task_info mock_task_info
#define vm_read_overwrite mock_read
#define mach_port_deallocate mock_deallocate
#define main helper_main
#include SOURCE_PATH
#undef main
#undef sysctl
#undef task_for_pid
#undef task_info
#undef vm_read_overwrite
#undef mach_port_deallocate
static const char *fault;
static struct {uint32_t version,count;uint64_t array;} prefix;
static struct dyld_image_info list[2];
static struct {struct mach_header_64 h;struct uuid_command u;} headers[2];
static char paths[2][64];static unsigned prefix_reads;
static int mock_sysctl(int *m,u_int n,void *out,size_t *len,void *in,size_t size){
 (void)m;(void)n;(void)in;(void)size;if(!strcmp(fault,"process_sysctl")){errno=EPERM;return -1;}
 struct kinfo_proc kp={0};strcpy(kp.kp_proc.p_comm,!strcmp(fault,"process_name")?"other":"backboardd");memcpy(out,&kp,sizeof(kp));*len=sizeof(kp)-(!strcmp(fault,"process_size")?1:0);return 0;
}
static kern_return_t mock_task_for_pid(mach_port_name_t self,int pid,mach_port_name_t *out){
 (void)self;(void)pid;if(!strcmp(fault,"deadline"))sleep(6);*out=mach_task_self();return !strcmp(fault,"task_port")?KERN_FAILURE:KERN_SUCCESS;
}
static kern_return_t mock_task_info(task_name_t task,task_flavor_t flavor,task_info_t out,mach_msg_type_number_t *count){
 (void)task;(void)flavor;if(!strcmp(fault,"task_info"))return KERN_FAILURE;
 struct task_dyld_info info={0};info.all_image_info_addr=!strcmp(fault,"dyld_header")?0x1234:(uint64_t)&prefix;info.all_image_info_size=sizeof(prefix);info.all_image_info_format=!strcmp(fault,"dyld_format")?TASK_DYLD_ALL_IMAGE_INFO_32:TASK_DYLD_ALL_IMAGE_INFO_64;memcpy(out,&info,sizeof(info));*count=TASK_DYLD_INFO_COUNT;return KERN_SUCCESS;
}
static kern_return_t mock_read(vm_map_read_t task,vm_address_t address,vm_size_t size,vm_address_t output,vm_size_t *got){
 if(address==(vm_address_t)&prefix){++prefix_reads;if(!strcmp(fault,"snapshot") && prefix_reads==2)++prefix.count;}
 kern_return_t rc=vm_read_overwrite(task,address,size,output,got);if(!strcmp(fault,"short_read") && address==(vm_address_t)&prefix && rc==KERN_SUCCESS)--*got;return rc;
}
static kern_return_t mock_deallocate(ipc_space_t space,mach_port_name_t name){(void)space;(void)name;return KERN_SUCCESS;}
int main(int argc,char **argv){
 if(argc!=3)return 2;fault=argv[1];int selected=!strcmp(argv[2],"candidate")?0:1;
 strcpy(paths[0],"/private/var/tmp/river-video-nv12-v1.dylib");strcpy(paths[1],"/usr/local/lib/sweetgl-p0340.dylib");
 const char *uuids[]={"1e63a102bc6733728171ad3b03f2e508","e2a0bceb3ceb3b15b33a6d06d8a84698"};
 for(unsigned i=0;i<2;++i){headers[i].h.magic=MH_MAGIC_64;headers[i].h.cputype=CPU_TYPE_ARM64;headers[i].h.ncmds=1;headers[i].h.sizeofcmds=24;headers[i].u.cmd=LC_UUID;headers[i].u.cmdsize=24;for(unsigned j=0;j<16;++j)sscanf(uuids[i]+2*j,"%2hhx",&headers[i].u.uuid[j]);}
 list[0].imageFilePath=paths[selected];list[0].imageLoadAddress=(const struct mach_header *)&headers[selected];prefix.version=15;prefix.count=1;prefix.array=(uint64_t)list;
 if(!strcmp(fault,"both_loaded")){list[0].imageFilePath=paths[0];list[0].imageLoadAddress=(const struct mach_header *)&headers[0];list[1].imageFilePath=paths[1];list[1].imageLoadAddress=(const struct mach_header *)&headers[1];prefix.count=2;}
 if(!strcmp(fault,"none_loaded"))strcpy(paths[selected],"/usr/lib/other.dylib");
 if(!strcmp(fault,"wrong_uuid"))headers[selected].u.uuid[0]^=1;
 if(!strcmp(fault,"macho_header"))headers[selected].h.magic=0;
 if(!strcmp(fault,"macho_command"))headers[selected].u.cmdsize=0;
 if(!strcmp(fault,"macho_uuid_missing"))headers[selected].u.cmd=LC_SEGMENT_64;
 if(!strcmp(fault,"dyld_count"))prefix.count=513;
 if(!strcmp(fault,"null_array"))prefix.array=0;
 if(!strcmp(fault,"image_array"))prefix.array=0x1234;
 if(!strcmp(fault,"image_path"))list[0].imageFilePath=(const char *)0x1234;
 if(!strcmp(fault,"budget"))read_budget=0;
 char *input[]={"helper","61",argv[2],NULL};return helper_main(3,input);
}
'''
binaries={}
for name in ['identity','diagnostic']:
 source=repo/'phone-tools'/('river-video-compositor-'+name+'.c');fixture=a.output/('fixture-'+name+'.c');fixture.write_text(harness.replace('SOURCE_PATH',json.dumps(str(source))));binary=a.output/('fixture-'+name)
 subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(fixture),'-o',str(binary)],check=True);binaries[name]=binary.resolve()
cases=[]
faults=['success','process_sysctl','process_size','process_name','task_port','task_info','dyld_format','dyld_header','dyld_count','null_array','image_array','image_path','macho_header','macho_command','macho_uuid_missing','wrong_uuid','none_loaded','both_loaded','snapshot','short_read','budget','deadline']
for mode in ['candidate','rollback']:
 for fault in faults:
  results={name:subprocess.run([str(binary),fault,mode],capture_output=True,timeout=8) for name,binary in binaries.items()}
  expected=0 if fault=='success' else (124 if fault=='deadline' else 21)
  assert all(result.returncode==expected and not result.stderr for result in results.values()),(mode,fault,[(k,v.returncode,v.stderr) for k,v in results.items()])
  output=results['diagnostic'].stdout.decode();assert len(output)<=1024 and '0x' not in output
  if expected==21:assert 'compositor_identity_indeterminate stage=' in output and 'compositor_identity_ok' not in output
  if expected==0:assert results['identity'].stdout.decode().strip() in output
  cases.append({'mode':mode,'fault':fault,'old_exit':results['identity'].returncode,'diagnostic_exit':results['diagnostic'].returncode,'diagnostic_output':output,'passed':True})
report={'original_source_sha256':hashlib.sha256((repo/'phone-tools/river-video-compositor-identity.c').read_bytes()).hexdigest(),'diagnostic_source_sha256':hashlib.sha256((repo/'phone-tools/river-video-compositor-diagnostic.c').read_bytes()).hexdigest(),'test_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cases':cases,'actual_old_new_helper_control_flow':True,'task_apis_mocked':True,'memory_read_actual_on_host_fixtures':True,'sanitizers':'address,undefined','device_access':False}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print(f'{len(cases)} old/diagnostic policy comparisons passed with identical verdicts; no device access')
