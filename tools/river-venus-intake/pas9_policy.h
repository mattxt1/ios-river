/* Host-tested, unwired PAS9 diagnostic lifecycle policy. No hardware callbacks. */
#ifndef RIVER_VENUS_PAS9_POLICY_H
#define RIVER_VENUS_PAS9_POLICY_H
#include <stdint.h>
#include <stdbool.h>
enum v9_action { V9_IDLE, V9_ACQUIRE, V9_STAGE_MDT, V9_INIT_IMAGE, V9_MEM_SETUP,
 V9_STAGE_SEGMENTS, V9_AUTH_RESET, V9_SHUTDOWN, V9_CONFIRM_ACCESS, V9_CLEAR_STAGING,
 V9_RELEASE_RESOURCES, V9_COMPLETE, V9_QUARANTINE };
enum v9_completion { V9_RETURNED, V9_COMPLETION_UNKNOWN };
/* External qualification only; no caller mask can itself prove these facts. */
enum v9_prerequisite { V9_STOCK_BUNDLE=1, V9_RESERVED_EXCLUDED_RAM=2,
 V9_RESOURCE_OWNERS=4, V9_EXCLUSIVE_PAS9_REQUESTER=8, V9_TRANSPORT_RESULT_CONTRACT=16,
 V9_CACHE_MAPPING_CONTRACT=32, V9_RECOVERY_RESERVATION=64, V9_NO_SESSION_DMA=128 };
#define V9_REQUIRED 255u
struct v9_state { enum v9_action action; bool consumed, failed;
 int64_t first_status, first_secure_result; };
static inline bool v9_begin(struct v9_state *s, uint32_t qualified)
{
 if (!s || s->consumed || s->action!=V9_IDLE || qualified!=V9_REQUIRED) return false;
 s->consumed=true;s->action=V9_ACQUIRE;return true;
}
/* All results must identify the expected issued action. Unknown completion
 * (SMC did not return, interrupted-resume exhaustion, lost result) quarantines
 * resources/RAM: no second call, shutdown, unmap, clear or release is allowed.
 * Ordinary returned errors preserve the original status and use one shutdown
 * after any PAS attempt, or local release before PAS. Cleanup failures retain
 * resources; normal completion never returns the boot reservation to XNU. */
static inline bool v9_result(struct v9_state *s, enum v9_action issued,
 enum v9_completion completion, int64_t status, int64_t secure_result)
{
 if (!s || !s->consumed || s->action!=issued || issued<=V9_IDLE || issued>=V9_COMPLETE)
  return false;
 if (completion!=V9_RETURNED && completion!=V9_COMPLETION_UNKNOWN) return false;
 if (completion==V9_COMPLETION_UNKNOWN) {
  if (!s->failed) {s->first_status=status;s->first_secure_result=secure_result;}
  s->failed=true;s->action=V9_QUARANTINE;return true;
 }
 bool error=status!=0 || secure_result!=0;
 if (error) {
  if (!s->failed) {s->first_status=status;s->first_secure_result=secure_result;}
  s->failed=true;
  if (issued>=V9_SHUTDOWN) s->action=V9_QUARANTINE;
  else if (issued>=V9_INIT_IMAGE) s->action=V9_SHUTDOWN;
  else s->action=issued==V9_STAGE_MDT ? V9_CLEAR_STAGING : V9_RELEASE_RESOURCES;
  return true;
 }
 switch (issued) {
 case V9_ACQUIRE:s->action=V9_STAGE_MDT;break;
 case V9_STAGE_MDT:s->action=V9_INIT_IMAGE;break;
 case V9_INIT_IMAGE:s->action=V9_MEM_SETUP;break;
 case V9_MEM_SETUP:s->action=V9_STAGE_SEGMENTS;break;
 case V9_STAGE_SEGMENTS:s->action=V9_AUTH_RESET;break;
 case V9_AUTH_RESET:s->action=V9_SHUTDOWN;break; /* No decode/HFI/session. */
 case V9_SHUTDOWN:s->action=V9_CONFIRM_ACCESS;break;
 case V9_CONFIRM_ACCESS:s->action=V9_CLEAR_STAGING;break;
 case V9_CLEAR_STAGING:s->action=V9_RELEASE_RESOURCES;break;
 case V9_RELEASE_RESOURCES:s->action=V9_COMPLETE;break;
 default:return false;
 }
 return true;
}
#endif
