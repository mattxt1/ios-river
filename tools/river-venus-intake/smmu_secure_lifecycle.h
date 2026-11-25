/* Fixed APPS static-SMMU secure prerequisites. No hardware callback or ABI guess.
 * Caller serializes the lifecycle and separately proves admission facts.
 */
#ifndef RIVER_VENUS_SMMU_SECURE_LIFECYCLE_H
#define RIVER_VENUS_SMMU_SECURE_LIFECYCLE_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
enum vss_action {VSS_IDLE,VSS_QUERY_RESTORE,VSS_QUERY_FORMAT,VSS_RESTORE,
 VSS_HANDOFF,VSS_DOMAIN_PREPARATION,VSS_FORMAT,VSS_SECURE_CALLS_DONE,VSS_STOPPED,VSS_QUARANTINED};
enum vss_completion {VSS_RETURNED,VSS_UNKNOWN};
struct vss_call {uint32_t svc,cmd;uint64_t arginfo,a0,a1,a2;};
struct vss_record {bool consumed,pending;enum vss_completion completion;int64_t status;uint64_t result;};
struct vss_state {enum vss_action action;bool consumed;uint32_t cb;
 struct vss_record record[7];bool restore_confirmed,format_call_accepted,translation_installed,dma_ready;};
enum vss_admission {VSS_BOARD=1,VSS_POWER=2,VSS_RESTORE_SCOPE=4,VSS_EXCLUSIVE_SCM=8,
 VSS_ARMV8_SIP64=16,VSS_NO_DMA=32,VSS_RETAIN_ON_UNKNOWN=64,VSS_PLATFORM_FLOOR=128};
#define VSS_REQUIRED 255u
static inline bool vss_begin(struct vss_state*s,uint32_t admitted)
{
 if(!s||s->consumed||s->action!=VSS_IDLE||admitted!=VSS_REQUIRED)return false;
 s->consumed=true;s->cb=0xffffffffu;s->action=VSS_QUERY_RESTORE;return true;
}
static inline bool vss_issue(struct vss_state*s,struct vss_call*out)
{
 if(!s||!out||!s->consumed)return false;
 struct vss_call c;
 switch(s->action){
 case VSS_QUERY_RESTORE:c=(struct vss_call){6,1,1,0x02000c02,0,0};break;
 case VSS_QUERY_FORMAT:c=(struct vss_call){6,1,1,0x02001501,0,0};break;
 case VSS_RESTORE:c=(struct vss_call){0xc,2,2,17,0,0};break;
 case VSS_FORMAT:if(s->cb>=128)return false;c=(struct vss_call){0x15,1,3,17,s->cb,1};break;
 default:return false;
 }
 struct vss_record*r=&s->record[s->action];if(r->consumed)return false;
 r->consumed=r->pending=true;*out=c;return true;
}
static inline bool vss_finish(struct vss_state*s,enum vss_action issued,enum vss_completion completion,int64_t status,uint64_t result)
{
 if(!s||s->action!=issued||(issued!=VSS_QUERY_RESTORE&&issued!=VSS_QUERY_FORMAT&&issued!=VSS_RESTORE&&issued!=VSS_FORMAT)||!s->record[issued].pending||(completion!=VSS_RETURNED&&completion!=VSS_UNKNOWN))return false;
 struct vss_record*r=&s->record[issued];r->pending=false;r->completion=completion;r->status=status;r->result=result;
 if(completion==VSS_UNKNOWN){s->action=VSS_QUARANTINED;return true;}
 if(issued==VSS_QUERY_RESTORE||issued==VSS_QUERY_FORMAT){
  if(status||(uint32_t)result!=1){s->action=VSS_STOPPED;return true;}
  s->action=issued==VSS_QUERY_RESTORE?VSS_QUERY_FORMAT:VSS_RESTORE;return true;
 }
 if(status||(issued==VSS_RESTORE&&(uint32_t)result)){s->action=VSS_QUARANTINED;return true;}
 if(issued==VSS_RESTORE){s->restore_confirmed=true;s->action=VSS_HANDOFF;}
 else{
  /* Exact stock format API checks transport only. Preserve ret0 as opaque;
   * do not invent a secure-error interpretation or claim translation readiness. */
  s->format_call_accepted=true;s->action=VSS_SECURE_CALLS_DONE;
 }
 return true;
}
static inline bool vss_accept_handoff(struct vss_state*s,unsigned cb,unsigned count,bool dedicated_candidate,bool owner_granted)
{
 if(!s||s->action!=VSS_HANDOFF||!s->restore_confirmed||!count||count>128||cb>=count||!dedicated_candidate||!owner_granted)return false;
 s->cb=cb;s->action=VSS_DOMAIN_PREPARATION;return true;
}
/* Mirrors stock ordering: owned context/table setup precedes format service.
 * No table/CB access is performed by this event; the caller supplies evidence. */
static inline bool vss_domain_prepared(struct vss_state*s,bool confirmed)
{
 if(!s||s->action!=VSS_DOMAIN_PREPARATION||!confirmed)return false;
 s->action=VSS_FORMAT;return true;
}
static inline void vss_quarantine(struct vss_state*s)
{if(s&&s->consumed)s->action=VSS_QUARANTINED;}
#endif
