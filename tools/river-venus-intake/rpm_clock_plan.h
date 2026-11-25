/* Pure shared RPM clock plan + bounded active/local-dual application.
 * Exact resource type/ID/key and inherited votes require external qualification.
 */
#ifndef RIVER_VENUS_RPM_CLOCK_PLAN_H
#define RIVER_VENUS_RPM_CLOCK_PLAN_H
#include "rpm_command.h"
struct vrc_vote {bool known,enabled,active_only;uint64_t hz;};
struct vrc_resource {bool qualified;unsigned version;uint32_t type,id,key;};
struct vrc_baseline {bool qualified;uint32_t active_khz,sleep_khz;};
struct vrc_plan {struct vrpm_command active,sleep;};
static inline bool vrc_plan_votes(struct vrc_resource r,struct vrc_baseline inherited,const struct vrc_vote*v,size_t n,struct vrc_plan*out)
{
 if(!out||!r.qualified||!inherited.qualified||(!v&&n)||n>1024)return false;
 uint32_t active=inherited.active_khz,sleep=inherited.sleep_khz;
 for(size_t i=0;i<n;i++){
  if(!v[i].known)return false;
  if(!v[i].enabled)continue;
  uint64_t khz=v[i].hz/1000+(v[i].hz%1000!=0);if(khz>UINT32_MAX)return false;
  if(khz>active)active=(uint32_t)khz;
  if(!v[i].active_only&&khz>sleep)sleep=(uint32_t)khz;
 }
 struct vrc_plan p={{r.version,0,r.type,r.id,r.key,4,active},{r.version,1,r.type,r.id,r.key,4,sleep}};
 struct vrpm_packet check;if(!vrpm_encode(p.active,2,&check)||!vrpm_encode(p.sleep,2,&check))return false;
 *out=p;return true;
}
enum vrc_result {VRC_REFUSED,VRC_ACTIVE_ACK_DUAL_BUFFERED,VRC_NOT_SENT,VRC_QUARANTINED};
struct vrc_apply {bool consumed;enum vrc_result result;struct vrpm_transaction active;};
/* No rollback after the active vote: unknown hardware state must stay retained.
 * The result explicitly does not claim that the dual vote reached RPM.
 */
static inline enum vrc_result vrc_apply_plan(struct vrc_apply*x,struct vrc_plan p,struct vrpm_sleep_slot*s,struct vrpm_broker*b,struct vrpm_transport*t)
{
 if(!x||x->consumed||!s||s->quarantined||s->flushing||p.active.set!=0||p.sleep.set!=1||
  p.active.version!=p.sleep.version||p.active.type!=p.sleep.type||p.active.id!=p.sleep.id||p.active.key!=p.sleep.key||p.active.width!=4||p.sleep.width!=4)return VRC_REFUSED;
 /* Validate local queue admission before any active transport side effect. */
 struct vrpm_sleep_slot candidate=*s;
 if(vrpm_buffer_sleep(&candidate,p.sleep)!=VRPM_BUFFERED_LOCAL)return VRC_REFUSED;
 enum vrpm_result active=vrpm_execute(b,&x->active,t,p.active);
 if(active==VRPM_REFUSED)return VRC_REFUSED;
 x->consumed=true;x->result=VRC_QUARANTINED;
 if(active==VRPM_CONFIRMED_NOT_SENT){x->result=VRC_NOT_SENT;return x->result;}
 if(active!=VRPM_CONFIRMED_ACK)return x->result;
 *s=candidate;x->result=VRC_ACTIVE_ACK_DUAL_BUFFERED;return x->result;
}
#endif
