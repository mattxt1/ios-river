#!/usr/bin/env python3
"""Differential valid-ring tests against exact Motorola VIDC3xx queue routines."""
from pathlib import Path
import argparse,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
f=Path(__file__).resolve().parent;s=a.source.read_text()
def fn(sig):
 start=s.index(sig);b=s.index('{',start);depth=0
 for i in range(b,len(s)):
  depth+=(s[i]=='{')-(s[i]=='}')
  if depth==0:return s[start:i+1]
write=fn('static int __write_queue(');read=fn('static int __read_queue(')
assert 'packet_size_in_words = (*(u32 *)packet) >> 2' in write
assert 'empty_space <= packet_size_in_words' in write and 'mb();' in write
assert 'packet_size_in_words = (*read_ptr) >> 2' in read
prefix=r'''
#include <stdint.h>
#include <stdbool.h>
#include <string.h>
#include <stdio.h>
#include <errno.h>
#include <assert.h>
#include <stdatomic.h>
#include "ring_plan.h"
typedef uint32_t u32;typedef uint8_t u8;
#define dprintk(...)
#define VIDC_PKT 1
/* Test oracle cap only; valid test packets <=128bytes, not a claimed ABI value. */
#define VIDC_IFACEQ_VAR_HUGE_PKT_SIZE 4096
#define HFI_Q_ID_CTRL_TO_HOST_MSG_Q 1
#define mb() atomic_thread_fence(memory_order_seq_cst)
static unsigned msm_vidc_debug;
static void __dump_packet(void *x){(void)x;}
struct hfi_queue_header{u32 qhdr_q_size,qhdr_read_idx,qhdr_write_idx,qhdr_tx_req,qhdr_rx_req,qhdr_type;};
struct vidc_iface_q_info{struct {uintptr_t align_virtual_addr;} q_array;void *q_hdr;};
'''
main=r'''
int main(void){unsigned cases=0;uint32_t ring[64],packet[64],copied[64],expected[64];struct vr_plan p,unchanged;
 for(uint32_t n=2;n<=32;n++)for(uint32_t r=0;r<n;r++)for(uint32_t w=0;w<n;w++)for(uint32_t words=1;words<n;words++){
  struct hfi_queue_header q={n,r,w,0,1,1};struct vidc_iface_q_info info={{(uintptr_t)ring},&q};bool notify=false;
  for(unsigned i=0;i<64;i++)ring[i]=0xa5a50000+i,packet[i]=0xbbcc0000+i;packet[0]=words*4;
  uint32_t used=(w+n-r)%n,free=n-used-1;uint32_t peek_offset=0xdeadbeef,available=0xdeadbeef;
  enum vr_result peek=vr_ring_peek(n,n*4,r,w,&peek_offset,&available);
  if(used)assert(peek==VR_OK&&peek_offset==r*4&&available==used*4);else assert(peek==VR_EMPTY&&peek_offset==0xdeadbeef&&available==0xdeadbeef);
  enum vr_result res=vr_ring_plan(true,n,n*4,r,w,words*4,words*4,4096,&p);
  int stock=__write_queue(&info,(u8*)packet,&notify);
  if(words<=free){assert(res==VR_OK&&!stock&&q.qhdr_write_idx==p.next_index&&notify);assert(p.first_offset+p.first_bytes<=n*4&&p.second_bytes<=n*4&&p.first_bytes+p.second_bytes==words*4);
   memcpy(copied,(u8*)ring+p.first_offset,p.first_bytes);memcpy((u8*)copied+p.first_bytes,ring,p.second_bytes);assert(!memcmp(copied,packet,words*4));}
  else assert(res==VR_NO_SPACE&&stock==-ENOTEMPTY&&q.qhdr_write_idx==w);
  cases++;
  /* Only call unsafe stock reader with a fully published well-formed packet. */
  if(words<=used){
   for(unsigned i=0;i<64;i++)ring[i]=0;for(unsigned i=0;i<words;i++)ring[(r+i)%n]=packet[i];q.qhdr_read_idx=r;q.qhdr_write_idx=w;q.qhdr_tx_req=1;uint32_t tx=0;
   assert(vr_ring_plan(false,n,n*4,r,w,words*4,sizeof(expected),4096,&p)==VR_OK);
   assert(!__read_queue(&info,(u8*)expected,&tx)&&tx==1&&q.qhdr_read_idx==p.next_index);assert(!memcmp(expected,packet,words*4));cases++;
  }
 }
 /* Malformed firmware metadata is rejected without advancing or modifying output. */
 memset(&unchanged,0x5a,sizeof(unchanged));
 #define BAD(code,writing,n,extent,r,w,bytes,buffer,cap) do{p=unchanged;assert(vr_ring_plan(writing,n,extent,r,w,bytes,buffer,cap,&p)==code&&!memcmp(&p,&unchanged,sizeof(p)));cases++;}while(0)
 BAD(VR_BAD_INDEX,false,0,0,0,0,4,4,4096);BAD(VR_BAD_INDEX,false,1,4,0,0,4,4,4096);
 BAD(VR_BAD_INDEX,false,8,31,0,1,4,4,4096);BAD(VR_BAD_INDEX,false,8,32,8,1,4,4,4096);BAD(VR_BAD_INDEX,false,8,32,0,8,4,4,4096);
 BAD(VR_BAD_INDEX,false,UINT32_MAX,SIZE_MAX,0,1,4,4,4096);
 BAD(VR_BAD_PACKET,false,8,32,0,1,0,4,4096);BAD(VR_BAD_PACKET,false,8,32,0,1,5,8,4096);
 BAD(VR_BAD_PACKET,false,8,32,0,1,32,32,4096);BAD(VR_BAD_PACKET,false,8,32,0,1,8,8,4096);
 BAD(VR_BAD_PACKET,false,8,32,0,3,8,8,4);BAD(VR_BAD_BUFFER,false,8,32,0,3,8,7,4096);
 BAD(VR_EMPTY,false,8,32,1,1,4,4,4096);BAD(VR_NO_SPACE,true,8,32,1,0,4,4,4096);
 assert(vr_ring_plan(false,8,32,0,1,4,4,4096,NULL)==VR_BAD_BUFFER);cases++;
 uint32_t offset=9,available=9;assert(vr_ring_peek(8,32,8,0,&offset,&available)==VR_BAD_INDEX&&offset==9&&available==9);cases++;
 assert(vr_ring_peek(8,31,0,1,&offset,&available)==VR_BAD_INDEX&&offset==9&&available==9);cases++;
 assert(vr_ring_peek(8,32,0,1,NULL,&available)==VR_BAD_BUFFER);cases++;
 /* Arithmetic near the u32 allocation bound, without memory access/allocation. */
 uint32_t n=UINT32_MAX/4;assert(vr_ring_plan(true,n,(size_t)n*4,n-2,n-2,4,4,4,&p)==VR_OK&&p.next_index==n-1);cases++;
 assert(vr_ring_plan(true,n,(size_t)n*4,n-1,n-1,4,4,4,&p)==VR_OK&&p.next_index==0);cases++;
 printf("%u cases pass\n",cases);
}
'''
(a.output/'test.c').write_text(prefix+write+'\n'+read+'\n'+main)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-Wall','-Wextra','-Werror','-Wno-unused-function','-Wno-unused-parameter','-fsanitize=address,undefined','-I',str(f),str(a.output/'test.c'),'-o',str(a.output/'test')],check=True)
r=subprocess.run([str(a.output/'test')],capture_output=True,text=True,check=True);print(r.stdout.strip())
report={'passed':True,'stdout':r.stdout.strip(),'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','oracle':'unchanged extracted __write_queue and __read_queue from vidc_3x','oracle_structs':'host fixtures of used fields; no queue ABI layout asserted','oracle_packet_cap':'stub4096; tested valid packets<=128B, not an ABI constant','sanitizers':['address','undefined'],'device_access':False,'native_build':False,'firmware_authenticated':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [a.source,f/'ring_plan.h',Path(__file__)]}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n')
