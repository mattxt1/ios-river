/* Inactive Venus-only adapter after river_rpm_transport.h. No entrypoint,
 * mapping, bootstrap, registration or request runs merely by including this.
 * Caller holds existing ri_rpm_lock; all maps/ownership must be qualified.
 */
#ifndef RIVER_VENUS_RPM_NATIVE_H
#define RIVER_VENUS_RPM_NATIVE_H
/* Append one8-byte KVP capability without changing0298's existing4-byte API.
 * Shared lock, readiness, ID allocator, ring protocol and exact reply consumer
 * are the existing implementation. set1 is physically sent, not locally queued.
 */
static inline int
ri_venus_rpm_bw_locked(vm_offset_t aux,vm_offset_t ipc,uint32_t set,
 uint32_t type,uint32_t resource,uint32_t key,uint64_t value,uint32_t *request_id)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 if(!request_id)return RI_RPM_REPLY_BAD;
 *request_id=0;
 if(!ri_rpm_channel.ready)return RI_RPM_REQUEST_GATED;
 if(!aux||!ipc||set>1||key!=0x00007762||ri_rpm_channel.next_id<2||ri_rpm_channel.next_id==0xffffffffu)return RI_RPM_REPLY_BAD;
 if(!((type==0x73616d62&&(resource==86||resource==29||resource==76))||
      (type==0x766c7362&&(resource==115||resource==45||resource==104||resource==0))))return RI_RPM_REPLY_BAD;
 uint32_t packet[16]={44,0,0,0,0,0x00716572,36,0,set,type,resource,16,key,8,(uint32_t)value,(uint32_t)(value>>32)};
 uint32_t head=0;bool space=false;
 for(unsigned wait=0;wait<500;wait++){
  if(ri_rd(aux,0)!=2||ri_rd(aux,44)!=2)return RI_RPM_REPLY_BAD;
  head=ri_rd(aux,40);uint32_t tail=ri_rd(aux,36);
  if(head>=1024||tail>=1024||((head|tail)&3))return RI_RPM_REPLY_BAD;
  if(((tail-head-4)&1023)>=sizeof(packet)){space=true;break;}
  delay(1000);
 }
 if(!space)return RI_RPM_REQUEST_TIMEOUT;
 uint32_t id=ri_rpm_channel.next_id++;*request_id=id;packet[7]=id;
 for(unsigned off=0;off<sizeof(packet);off+=4)ri_wr(aux+0x800,(head+off)&1023,packet[off/4]);
 __asm__ volatile("dmb sy" ::: "memory");
 ri_wr(aux,40,(head+sizeof(packet))&1023);ri_wr(aux,24,0);ri_wr(aux,20,1);
 __asm__ volatile("dmb sy" ::: "memory");
 ri_wr(ipc,0,1);
 for(unsigned wait=0;wait<500;wait++){
  uint32_t response=0;int result=ri_rpm_take_reply(aux,aux+0xc00,ipc,id,&response);
  if(result!=RI_RPM_REPLY_WAIT&&result!=RI_RPM_REPLY_STALE)return result;
  delay(1000);
 }
 return RI_RPM_REQUEST_TIMEOUT;
}
enum ri_venus_rpm_target {RI_VRPM_PCNOC,RI_VRPM_SNOC,RI_VRPM_SYSMMNOC,RI_VRPM_BIMC,RI_VRPM_PCNOC_INT1_M,RI_VRPM_PCNOC_INT1_S,
 RI_VRPM_PCNOC_SNOC_S,RI_VRPM_PCNOC_SNOC_M,RI_VRPM_SNOC_BIMC1_S,RI_VRPM_SNOC_BIMC1_M,RI_VRPM_EBI_S,RI_VRPM_TARGETS};
struct ri_venus_rpm_target_info {uint32_t type,id,key;unsigned width;};
static const struct ri_venus_rpm_target_info ri_venus_rpm_targets[RI_VRPM_TARGETS]={
 {0x316b6c63,0,0x007a484b,4},{0x316b6c63,1,0x007a484b,4},
 {0x316b6c63,2,0x007a484b,4},{0x326b6c63,0,0x007a484b,4},
 /* Only remote nodes on the pinned routes; no AP-owned master/port votes. */
 {0x73616d62,86,0x00007762,8},{0x766c7362,115,0x00007762,8},
 {0x766c7362,45,0x00007762,8},{0x73616d62,29,0x00007762,8},
 {0x766c7362,104,0x00007762,8},{0x73616d62,76,0x00007762,8},
 {0x766c7362,0,0x00007762,8}
};
enum ri_venus_rpm_phase {RI_VRPM_ACQUIRE,RI_VRPM_RELEASE};
enum ri_venus_rpm_result {RI_VRPM_REFUSED,RI_VRPM_ACK,RI_VRPM_BORROWED,RI_VRPM_NOT_SENT,RI_VRPM_UNCERTAIN,RI_VRPM_NACK};
struct ri_venus_rpm_record {bool consumed;enum ri_venus_rpm_result result;uint32_t request_id;int transport;uint64_t requested;};
struct ri_venus_rpm_native {
 vm_offset_t smem,aux,ipc;
 /* All route clients, rates, contexts, floor clocks, QoS and shared writers
  * must actually be coordinated. Neither this mask nor ready=1 proves that. */
 bool registered,owners_qualified,baselines_qualified,failed,poisoned;
 uint64_t baseline[RI_VRPM_TARGETS][2];
 bool held[RI_VRPM_TARGETS][2];
 struct ri_venus_rpm_record record[RI_VRPM_TARGETS][2][2];
};
/* Cached first result is returned before any descriptor/MMIO observation.
 * Release is baseline-only, exactly once, after independent confirmed quiescence.
 * id0 proves no request publication in these exact helpers; nonzero is issued.
 */
static inline enum ri_venus_rpm_result
ri_venus_rpm_native_request_locked(struct ri_venus_rpm_native*p,unsigned target,
 unsigned set,enum ri_venus_rpm_phase phase,uint64_t value,bool quiesced)
{
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 if(!p||target>=RI_VRPM_TARGETS||set>1||(phase!=RI_VRPM_ACQUIRE&&phase!=RI_VRPM_RELEASE))return RI_VRPM_REFUSED;
 struct ri_venus_rpm_record*r=&p->record[target][set][phase];
 if(r->consumed)return r->requested==value?r->result:RI_VRPM_REFUSED;
 if(!p->registered||!p->owners_qualified||!p->baselines_qualified||p->poisoned||
  !p->smem||!p->aux||!p->ipc)return RI_VRPM_REFUSED;
 const struct ri_venus_rpm_target_info*t=&ri_venus_rpm_targets[target];
 if((t->width==4&&(value>0xffffffffULL||p->baseline[target][set]>0xffffffffULL))||value<p->baseline[target][set])return RI_VRPM_REFUSED;
 if(phase==RI_VRPM_ACQUIRE&&(p->failed||p->held[target][set]))return RI_VRPM_REFUSED;
 if(phase==RI_VRPM_RELEASE&&(!quiesced||!p->held[target][set]||value!=p->baseline[target][set]))return RI_VRPM_REFUSED;
 if(!ri_rpm_channel.ready||!ri_rpm_layout(p->smem))return RI_VRPM_REFUSED;
 r->consumed=true;r->requested=value;
 if(value==p->baseline[target][set]&&
  (phase==RI_VRPM_ACQUIRE||p->record[target][set][RI_VRPM_ACQUIRE].result==RI_VRPM_BORROWED)){
  p->held[target][set]=phase==RI_VRPM_ACQUIRE;r->result=RI_VRPM_BORROWED;return r->result;
 }
 if(t->width==4){struct ri_rpm_kv kv={t->key,(uint32_t)value};
  r->transport=ri_rpm_request_locked(p->aux,p->ipc,false,set,t->type,t->id,&kv,1,&r->request_id);
 }else r->transport=ri_venus_rpm_bw_locked(p->aux,p->ipc,set,t->type,t->id,t->key,value,&r->request_id);
 if(r->transport==RI_RPM_REPLY_ACK&&r->request_id){r->result=RI_VRPM_ACK;p->held[target][set]=phase==RI_VRPM_ACQUIRE;return r->result;}
 p->failed=true;
 if(!r->request_id){r->result=RI_VRPM_NOT_SENT;return r->result;}
 p->poisoned=true;r->result=r->transport==RI_RPM_REPLY_NACK?RI_VRPM_NACK:RI_VRPM_UNCERTAIN;return r->result;
}
#endif
