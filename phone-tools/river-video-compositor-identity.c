/* SPDX-License-Identifier: MIT
 * Bounded read-only backboardd dyld path+UUID check. No stacks/threads/suspend.
 */
#include <mach/mach.h>
#include <mach-o/dyld_images.h>
#include <mach-o/loader.h>
#include <sys/sysctl.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static size_t read_budget=262144;
static void deadline(int sig){(void)sig;_exit(124);}
static int rd(task_t task,uint64_t address,void *out,size_t size){
 if(size>read_budget || address>UINT64_MAX-size)return 0;read_budget-=size;
 vm_size_t got=0;
 return vm_read_overwrite(task,(vm_address_t)address,size,(vm_address_t)(uintptr_t)out,&got)==KERN_SUCCESS && got==size;
}
static int image_uuid(task_t task,uint64_t address,unsigned char uuid[16]){
 struct mach_header_64 h;if(!rd(task,address,&h,sizeof(h)) || h.magic!=MH_MAGIC_64 || h.cputype!=CPU_TYPE_ARM64 || h.ncmds>512 || h.sizeofcmds>65536)return 0;
 unsigned char *commands=malloc(h.sizeofcmds?h.sizeofcmds:1);if(!commands)return 0;
 int okay=0;size_t at=0;unsigned found=0;
 if(!rd(task,address+sizeof(h),commands,h.sizeofcmds))goto done;
 for(unsigned i=0;i<h.ncmds;++i){
  struct load_command c;if(at>h.sizeofcmds || h.sizeofcmds-at<sizeof(c))goto done;memcpy(&c,commands+at,sizeof(c));
  if(c.cmdsize<8 || c.cmdsize>h.sizeofcmds-at)goto done;
  if(c.cmd==LC_UUID){if(c.cmdsize!=24 || ++found!=1)goto done;memcpy(uuid,commands+at+8,16);}
  at+=c.cmdsize;
 }
 okay=at==h.sizeofcmds && found==1;
 done:free(commands);return okay;
}
int main(int argc,char **argv){
 if(argc!=3 || (strcmp(argv[2],"candidate") && strcmp(argv[2],"rollback")))return 2;
 char *end=NULL;long parsed=strtol(argv[1],&end,10);if(!end || *end || parsed<=0 || parsed>INT32_MAX)return 2;pid_t pid=(pid_t)parsed;
 signal(SIGALRM,deadline);alarm(5);
 struct kinfo_proc kp;size_t length=sizeof(kp);int mib[]={CTL_KERN,KERN_PROC,KERN_PROC_PID,pid};
 if(sysctl(mib,4,&kp,&length,NULL,0) || length!=sizeof(kp) || strcmp(kp.kp_proc.p_comm,"backboardd"))return 21;
 task_t task=MACH_PORT_NULL;if(task_for_pid(mach_task_self(),pid,&task)!=KERN_SUCCESS)return 21;
 struct task_dyld_info dyld;mach_msg_type_number_t count=TASK_DYLD_INFO_COUNT;int result=21;
 struct {uint32_t version,count;uint64_t array;} before,after;
 if(task_info(task,TASK_DYLD_INFO,(task_info_t)&dyld,&count)!=KERN_SUCCESS || dyld.all_image_info_format!=TASK_DYLD_ALL_IMAGE_INFO_64 || !rd(task,dyld.all_image_info_addr,&before,sizeof(before)) || !before.array || before.count>512)goto done;
 struct dyld_image_info images[512];if(!rd(task,before.array,images,before.count*sizeof(images[0])))goto done;
 const char *paths[]={"/private/var/tmp/river-video-nv12-v1.dylib","/usr/local/lib/sweetgl-p0340.dylib"};
 const unsigned char expected[2][16]={{0x1e,0x63,0xa1,0x02,0xbc,0x67,0x33,0x72,0x81,0x71,0xad,0x3b,0x03,0xf2,0xe5,0x08},{0xe2,0xa0,0xbc,0xeb,0x3c,0xeb,0x3b,0x15,0xb3,0x3a,0x6d,0x06,0xd8,0xa8,0x46,0x98}};
 unsigned found[2]={0,0};
 for(unsigned i=0;i<before.count;++i){
  char path[64];if(!rd(task,(uint64_t)images[i].imageFilePath,path,sizeof(path)))goto done;
  for(unsigned j=0;j<2;++j)if(!strncmp(path,paths[j],strlen(paths[j])+1)){
   unsigned char uuid[16];if(!image_uuid(task,(uint64_t)images[i].imageLoadAddress,uuid) || memcmp(uuid,expected[j],16))goto done;++found[j];
  }
 }
 if(!rd(task,dyld.all_image_info_addr,&after,sizeof(after)) || memcmp(&before,&after,sizeof(before)))goto done;
 if(!strcmp(argv[2],"candidate") ? (found[0]!=1 || found[1]!=0) : (found[0]!=0 || found[1]!=1))goto done;
 printf("compositor_identity_ok process=backboardd mode=%s candidate_loaded=%u baseline_loaded=%u uuid_verified=1\n",argv[2],found[0],found[1]);result=0;
 done:mach_port_deallocate(mach_task_self(),task);return result;
}
