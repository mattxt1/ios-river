/* Unwired resource-reference policy. Caller serializes; no hardware callbacks. */
#ifndef RIVER_VENUS_RESOURCE_LEASE_H
#define RIVER_VENUS_RESOURCE_LEASE_H
#include <stdint.h>
#include <stdbool.h>
enum vrl_action { VRL_REFUSED, VRL_BORROW, VRL_ENABLE, VRL_DISABLE, VRL_NO_CHANGE, VRL_QUARANTINED };
struct vrl_resource {
 uint32_t owners, pending_owner, requirement;
 bool provider_contract, baseline_on, on, enabled_here, poisoned;
 enum vrl_action pending;
};
/* Provider registration means independently proved coordination with ALL
 * writers, plus correct status/readback/timeout/rate/vote semantics. A raw
 * on bit or this boolean alone does not prove ownership. Default refuses. */
static inline enum vrl_action vrl_acquire(struct vrl_resource *r,uint32_t owner,uint32_t requirement)
{
 if(!r||!owner||(owner&(owner-1))||!r->provider_contract)return VRL_REFUSED;
 if(r->poisoned)return VRL_QUARANTINED;
 if(r->pending!=VRL_REFUSED||(r->owners&owner))return VRL_REFUSED;
 if(r->owners&&r->requirement!=requirement)return VRL_REFUSED;
 /* Existing enabled/shared baseline cannot be reprogrammed to fit a caller. */
 if(r->on&&r->requirement!=requirement)return VRL_REFUSED;
 if(r->on){r->owners|=owner;return VRL_BORROW;}
 r->requirement=requirement;r->pending_owner=owner;r->pending=VRL_ENABLE;return VRL_ENABLE;
}
/* Completion is caller-provided typed hardware outcome, never guessed from a
 * timeout/old bit. Failed or ambiguous mutation is never automatically retried. */
static inline bool vrl_complete(struct vrl_resource*r,enum vrl_action action,bool confirmed)
{
 if(!r||r->poisoned||(action!=VRL_ENABLE&&action!=VRL_DISABLE)||r->pending!=action)return false;
 if(!confirmed){r->poisoned=true;return true;}
 if(action==VRL_ENABLE){r->on=true;r->enabled_here=true;r->owners|=r->pending_owner;}
 else{r->on=false;r->enabled_here=false;r->owners&=~r->pending_owner;}
 r->pending_owner=0;r->pending=VRL_REFUSED;return true;
}
static inline enum vrl_action vrl_release(struct vrl_resource*r,uint32_t owner,bool quiesced)
{
 if(!r||!owner||(owner&(owner-1))||!(r->owners&owner)||r->pending!=VRL_REFUSED)return VRL_REFUSED;
 if(r->poisoned)return VRL_QUARANTINED;
 if((r->owners&~owner)||r->baseline_on||!r->enabled_here){r->owners&=~owner;return VRL_NO_CHANGE;}
 if(!quiesced)return VRL_REFUSED;
 r->pending_owner=owner;r->pending=VRL_DISABLE;return VRL_DISABLE;
}
#endif
