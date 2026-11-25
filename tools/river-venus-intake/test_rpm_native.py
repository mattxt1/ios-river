#!/usr/bin/env python3
"""Exercise exact0294/0298 plus native Venus adapter, and strict arm64 compile."""
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('native_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent

def header(patch,name):
 s=(a.native_source/'xnu/patches'/patch).read_text().split('diff --git a/bsd/dev/'+name,1)[1]
 return '\n'.join(l[1:] for l in s.splitlines() if l.startswith('+') and not l.startswith('+++'))+'\n'
reply=header('0294-river-rpm-exact-replies.patch','river_rpm_reply.h');transport=header('0298-river-rpm-shared-transport.patch','river_rpm_transport.h');native=(here/'river_venus_rpm_native.h').read_text()
for name,s in [('rpm-reply-actual.h',reply),('rpm-transport-actual.h',transport),('venus-native-actual.h',native)]:
 (a.output/name).write_text(s.replace('__asm__ volatile("dmb sy" ::: "memory");','host_barrier();'))
prefix=(a.native_source/'tools/tests/river-rpm-transport-host.c').read_text().split('static struct ri_rpm_kv kv[]',1)[0]
prefix=prefix.replace('(head-84+28)&1023','(submitted_start+28)&1023').replace('unsigned head=mem[40/4];','')
prefix=prefix.replace('static uint32_t ri_rd(', 'static unsigned read_count;\nstatic uint32_t ri_rd(').replace('assert(!(offset&3));', 'read_count++; assert(!(offset&3));')
prefix+='\n#include "venus-native-actual.h"\n'
body=r'''
static void layout(void){memset(smem,0,sizeof(smem));unsigned info=0xd0+18*16,fifo=0xd0+342*16;smem[info/4]=smem[fifo/4]=1;smem[(info+8)/4]=88;smem[(info+12)/4]=smem[(fifo+12)/4]=0x60000;smem[(fifo+4)/4]=smem[(fifo+8)/4]=0x800;}
static struct ri_venus_rpm_native provider(void){layout();return (struct ri_venus_rpm_native){.smem=(uintptr_t)smem,.aux=(uintptr_t)mem,.ipc=(uintptr_t)ipc_words,.registered=true,.owners_qualified=true,.baselines_qualified=true};}
static int req(struct ri_venus_rpm_native*p,unsigned t,unsigned set,enum ri_venus_rpm_phase phase,uint64_t v,bool q){return ri_venus_rpm_native_request_locked(p,t,set,phase,v,q);}
int main(void){unsigned cases=0;
 for(unsigned target=0;target<RI_VRPM_TARGETS;target++)for(unsigned set=0;set<2;set++)for(unsigned head=0;head<1024;head+=4){
  reset(0,head);ri_rpm_channel.ready=true;struct ri_venus_rpm_native p=provider();bool wide=ri_venus_rpm_targets[target].width==8;uint64_t value=wide?0x100000020ULL:1234;
  assert(req(&p,target,set,RI_VRPM_ACQUIRE,value,false)==RI_VRPM_ACK&&request_count==1&&p.held[target][set]);
  uint32_t expected[16]={wide?44u:40u,0,0,0,0,0x716572,wide?36u:32u,0x52490001,set,ri_venus_rpm_targets[target].type,ri_venus_rpm_targets[target].id,wide?16u:12u,ri_venus_rpm_targets[target].key,wide?8u:4u,(uint32_t)value,(uint32_t)(value>>32)};
  unsigned bytes=wide?64:60;for(unsigned i=0;i<bytes;i+=4)assert(mem[(0x800+((head+i)&1023))/4]==expected[i/4]);
  unsigned w=writes,reads_before=ticks,reads=read_count;uint32_t next=ri_rpm_channel.next_id;
  assert(req(&p,target,set,RI_VRPM_ACQUIRE,value,false)==RI_VRPM_ACK&&writes==w&&ticks==reads_before&&read_count==reads&&ri_rpm_channel.next_id==next);
  assert(req(&p,target,set,RI_VRPM_ACQUIRE,value+1,false)==RI_VRPM_REFUSED&&writes==w);
  assert(req(&p,target,set,RI_VRPM_RELEASE,0,false)==RI_VRPM_REFUSED&&request_count==1);
  assert(req(&p,target,set,RI_VRPM_RELEASE,0,true)==RI_VRPM_ACK&&!p.held[target][set]&&request_count==2);
  cases++;
 }
 for(unsigned wide=0;wide<2;wide++)for(unsigned variant=0;variant<8;variant++){
  reset(variant,0);ri_rpm_channel.ready=true;struct ri_venus_rpm_native p=provider();unsigned t=wide?RI_VRPM_EBI_S:RI_VRPM_BIMC;
  int want=variant==0||variant==1||variant==6?RI_VRPM_ACK:variant==2?RI_VRPM_NACK:RI_VRPM_UNCERTAIN;
  assert(req(&p,t,1,RI_VRPM_ACQUIRE,1234,false)==want);if(want==RI_VRPM_UNCERTAIN||want==RI_VRPM_NACK){assert(p.poisoned&&p.failed);unsigned w=writes;assert(req(&p,t,1,RI_VRPM_ACQUIRE,1234,false)==want&&writes==w);assert(req(&p,t,0,RI_VRPM_ACQUIRE,1234,false)==RI_VRPM_REFUSED&&writes==w);}cases++;
 }
 for(unsigned target=0;target<RI_VRPM_TARGETS;target++){
  reset(0,0);ri_rpm_channel.ready=true;struct ri_venus_rpm_native p=provider();p.baseline[target][0]=100;
  assert(req(&p,target,0,RI_VRPM_ACQUIRE,99,false)==RI_VRPM_REFUSED&&!writes);
  assert(req(&p,target,0,RI_VRPM_ACQUIRE,100,false)==RI_VRPM_BORROWED&&!writes&&p.held[target][0]);
  assert(req(&p,target,0,RI_VRPM_RELEASE,100,true)==RI_VRPM_BORROWED&&!writes&&!p.held[target][0]);cases++;
 }
 /* Full TX: exact shared helper leaves id0 and does not publish. */
 for(unsigned wide=0;wide<2;wide++){reset(0,0);ri_rpm_channel.ready=true;mem[36/4]=4;struct ri_venus_rpm_native p=provider();unsigned t=wide?RI_VRPM_EBI_S:RI_VRPM_BIMC;assert(req(&p,t,0,RI_VRPM_ACQUIRE,1234,false)==RI_VRPM_NOT_SENT&&!writes&&!p.poisoned&&p.failed&&ticks==500);assert(!p.record[t][0][0].request_id);cases++;}
 for(unsigned bit=0;bit<3;bit++){reset(0,0);ri_rpm_channel.ready=true;struct ri_venus_rpm_native p=provider();if(bit==0)p.registered=false;if(bit==1)p.owners_qualified=false;if(bit==2)p.baselines_qualified=false;assert(req(&p,0,0,RI_VRPM_ACQUIRE,1,false)==RI_VRPM_REFUSED&&!writes);cases++;}
 reset(0,0);struct ri_venus_rpm_native p=provider();assert(req(&p,0,0,RI_VRPM_ACQUIRE,1,false)==RI_VRPM_REFUSED&&!writes);ri_rpm_channel.ready=true;smem[0xd0/4+18*4]^=1;assert(req(&p,0,0,RI_VRPM_ACQUIRE,1,false)==RI_VRPM_REFUSED&&!writes);cases+=2;
 reset(0,0);ri_rpm_channel.ready=true;p=provider();assert(req(&p,RI_VRPM_TARGETS,0,RI_VRPM_ACQUIRE,1,false)==RI_VRPM_REFUSED);assert(req(&p,0,2,RI_VRPM_ACQUIRE,1,false)==RI_VRPM_REFUSED);assert(req(&p,0,0,RI_VRPM_ACQUIRE,0x100000000ULL,false)==RI_VRPM_REFUSED&&!writes);cases+=3;
 /* Confirmed earlier acquisition may release after a later definitely-unsent failure. */
 reset(0,0);ri_rpm_channel.ready=true;p=provider();assert(req(&p,0,0,RI_VRPM_ACQUIRE,10,false)==RI_VRPM_ACK);mem[36/4]=(mem[40/4]+4)&1023;assert(req(&p,1,0,RI_VRPM_ACQUIRE,10,false)==RI_VRPM_NOT_SENT);mem[36/4]=mem[40/4];assert(req(&p,0,0,RI_VRPM_RELEASE,0,true)==RI_VRPM_ACK);cases++;
 /* Failed release retains the live owner and prevents all new mutations. */
 reset(0,0);ri_rpm_channel.ready=true;p=provider();assert(req(&p,0,0,RI_VRPM_ACQUIRE,10,false)==RI_VRPM_ACK);mode=3;assert(req(&p,0,0,RI_VRPM_RELEASE,0,true)==RI_VRPM_UNCERTAIN&&p.held[0][0]&&p.poisoned);cases++;
 /* Read-back API has no descriptor/ring reads on cached first outcome. */
 reset(0,0);ri_rpm_channel.ready=true;p=provider();assert(req(&p,0,0,RI_VRPM_ACQUIRE,10,false)==RI_VRPM_ACK);unsigned w=writes;mem[0]=0;memset(smem,0,sizeof(smem));assert(req(&p,0,0,RI_VRPM_ACQUIRE,10,false)==RI_VRPM_ACK&&writes==w);cases++;
 reset(0,0);ri_rpm_channel.ready=true;uint32_t id=99;
 assert(ri_venus_rpm_bw_locked((uintptr_t)mem,(uintptr_t)ipc_words,0,0x616f646c,9,0x7762,1,&id)==RI_RPM_REPLY_BAD&&!id&&!writes);
 assert(ri_venus_rpm_bw_locked((uintptr_t)mem,(uintptr_t)ipc_words,0,0x73616d62,9,0x7762,1,&id)==RI_RPM_REPLY_BAD&&!writes);cases+=2;
 printf("%u actual native Venus adapter cases pass; shared0294/0298 and mocked MMIO only\n",cases);
}
'''
(a.output/'test.c').write_text(prefix+body)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-I',str(a.output),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
# Compile actual untouched AArch64 barriers and native header dependency context.
arm=r'''
typedef unsigned int uint32_t;typedef unsigned long long uint64_t;typedef unsigned long vm_offset_t;typedef _Bool bool;
#define true 1
#define false 0
static unsigned ri_rpm_lock;
#define LCK_MTX_ASSERT_OWNED 1
extern void lck_mtx_assert(void*,unsigned);
extern uint32_t ri_rd(vm_offset_t,unsigned);extern void ri_wr(vm_offset_t,unsigned,uint32_t);extern void delay(unsigned);
'''+reply+transport+native+r'''
int venus_native_compile_entry(struct ri_venus_rpm_native*p,unsigned target,unsigned set,uint64_t value){return ri_venus_rpm_native_request_locked(p,target,set,RI_VRPM_ACQUIRE,value,false);}
'''
(a.output/'native-arm64.c').write_text(arm)
subprocess.run(['xcrun','clang','-target','arm64-apple-ios12.0','-isysroot','/','-ffreestanding','-nostdinc','-O1','-Wall','-Wextra','-Werror','-Wno-unused-function','-c',str(a.output/'native-arm64.c'),'-o',str(a.output/'native-arm64.o')],check=True)
print('Actual barriers/native adapter arm64 iOS freestanding strict compile PASS (not a full XNU build)')
(a.output/'report.json').write_text(json.dumps({'passed':True,'stdout':r.stdout.strip(),'native_arm64_strict_compile':True,'full_XNU_build':False,'hardware_access':False,'files':{str(f):hashlib.sha256(f.read_bytes()).hexdigest() for f in [a.native_source/'xnu/patches/0294-river-rpm-exact-replies.patch',a.native_source/'xnu/patches/0298-river-rpm-shared-transport.patch',here/'river_venus_rpm_native.h',Path(__file__)]}},indent=2)+'\n')
