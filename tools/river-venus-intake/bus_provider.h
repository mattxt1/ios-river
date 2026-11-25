/* Isolated fixed stock PIL9+SCM client provider. No RPM/MMIO adapter is wired.
 * Caller serializes all operations. Backend owns full graph, aggregation,
 * context votes, clocks/regulators/QoS and bounded correlated RPM ACKs.
 */
#ifndef RIVER_VENUS_BUS_PROVIDER_H
#define RIVER_VENUS_BUS_PROVIDER_H
#include <stdint.h>
#include <stdbool.h>
enum vbp_outcome { VBP_APPLIED, VBP_REJECTED_UNCHANGED, VBP_UNKNOWN };
enum vbp_result { VBP_REFUSED, VBP_OK, VBP_FAILED_CLEAN, VBP_QUARANTINED };
struct vbp_request { uint32_t src,dst;uint64_t ab,ib;bool active_only; };
/* Source IDs are graph IDs, NOT RPM IDs. Both stock clients have active_only=0.
 * Exact DT KBps conversion is1000, not1024. SCM mas-crypto overrides SPS ID.
 */
static inline struct vbp_request vbp_request_for(unsigned client)
{
 return client==0 ? (struct vbp_request){63,512,0,304000000,false} :
  (struct vbp_request){55,512,393600000,3936000000ULL,false};
}
struct vbp_backend {
 void *ctx;
 enum vbp_outcome (*set_client)(void *,unsigned,struct vbp_request,bool enable);
 bool graph_and_ids_verified,shared_aggregation_owned,clocks_regulators_qos_owned;
 bool context_and_ack_contract_verified;
};
struct vbp_provider { uint32_t owners;unsigned active_clients;bool registered,busy,poisoned; };
static inline bool vbp_owner(uint32_t o){return o&&!(o&(o-1));}
static inline enum vbp_result vbp_poison(struct vbp_provider*p){p->poisoned=true;p->busy=false;return VBP_QUARANTINED;}
static inline bool vbp_register(struct vbp_provider*p,struct vbp_backend*b)
{
 if(!p||!b||!b->set_client||p->registered||p->owners||p->active_clients||p->poisoned||p->busy||
  !b->graph_and_ids_verified||!b->shared_aggregation_owned||!b->clocks_regulators_qos_owned||
  !b->context_and_ack_contract_verified)return false;
 p->registered=true;return true;
}
/* Backend APPLIED means every relevant node/context is committed and ACKed.
 * A generic stock error/timeout cannot mean REJECTED_UNCHANGED: stock mutates
 * multiple nodes before returning. Translate such failures to UNKNOWN.
 */
static inline enum vbp_result vbp_acquire(struct vbp_provider*p,struct vbp_backend*b,uint32_t owner)
{
 if(!p||!b||!b->set_client||!p->registered||p->busy||!vbp_owner(owner)||(p->owners&owner))return VBP_REFUSED;
 if(p->poisoned)return VBP_QUARANTINED;
 if(p->owners){p->owners|=owner;return VBP_OK;}
 p->busy=true;
 for(unsigned i=0;i<2;i++){
  enum vbp_outcome r=b->set_client(b->ctx,i,vbp_request_for(i),true);
  if(r==VBP_UNKNOWN||(r!=VBP_APPLIED&&r!=VBP_REJECTED_UNCHANGED)){
   p->active_clients|=1u<<i;return vbp_poison(p);
  }
  if(r==VBP_REJECTED_UNCHANGED){
   /* Only definitely unchanged failure permits unwinding the known prefix. */
   for(unsigned j=i;j>0;j--){unsigned k=j-1;
    if(b->set_client(b->ctx,k,vbp_request_for(k),false)!=VBP_APPLIED)return vbp_poison(p);
    p->active_clients&=~(1u<<k);
   }
   p->busy=false;return VBP_FAILED_CLEAN;
  }
  p->active_clients|=1u<<i;
 }
 p->owners=owner;p->busy=false;return VBP_OK;
}
static inline enum vbp_result vbp_release(struct vbp_provider*p,struct vbp_backend*b,uint32_t owner,bool quiesced)
{
 if(!p||!b||!b->set_client||!p->registered||p->busy||!vbp_owner(owner)||!(p->owners&owner)||!quiesced)return VBP_REFUSED;
 if(p->poisoned)return VBP_QUARANTINED;
 if(p->owners&~owner){p->owners&=~owner;return VBP_OK;}
 p->busy=true;
 for(unsigned j=2;j>0;j--){unsigned k=j-1;
  if(b->set_client(b->ctx,k,vbp_request_for(k),false)!=VBP_APPLIED)return vbp_poison(p);
  p->active_clients&=~(1u<<k);
 }
 p->owners=0;p->busy=false;return VBP_OK;
}
#endif
