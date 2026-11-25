/* Dormant adapter after river_adsp_probe.h. No init/sysctl or automatic action.
 * Caller serializes its lifecycle and has proved exclusive SCM/resource scope.
 */
#ifndef RIVER_VENUS_SECURE_NATIVE_H
#define RIVER_VENUS_SECURE_NATIVE_H
#include "smmu_secure_lifecycle.h"
#include "floor_borrow.h"
static inline bool
ri_venus_smmu_secure_step(struct vss_state*s)
{
 struct vss_call c;if(!vss_issue(s,&c))return false;
 enum vss_action issued=s->action;uint64_t result=0;
 int64_t status=river_scm(c.svc,c.cmd,c.arginfo,c.a0,c.a1,c.a2,&result);
 /* Retained0220 aliases returned SCM_ERROR(-1) and1024 interrupted resumes
  * exhausted. Preserve that ambiguity; no second secure call or retry. */
 return vss_finish(s,issued,status==-1?VSS_UNKNOWN:VSS_RETURNED,status,result);
}
/* Caller acquires ri_adsp_lock then ri_rpm_lock, matching existing0299 order.
 * Source state is from this boot, copied only; no RPM/PMIC/MMIO/SCM action. */
static inline struct vfb_result
ri_venus_borrow_platform_floor_locked(struct vfb_policy policy)
{
 lck_mtx_assert(&ri_adsp_lock,LCK_MTX_ASSERT_OWNED);
 lck_mtx_assert(&ri_rpm_lock,LCK_MTX_ASSERT_OWNED);
 struct vfb_snapshot snapshot={true,ri_adsp_start.attempted,ri_rpm_channel.ready,
  ri_adsp_start.vote_attempts,ri_adsp_start.vote_acks,ri_rpm_channel.boot_votes,
  ri_adsp_start.last_rpm,ri_adsp_start.last_request_id,ri_rpm_channel.next_id};
 return vfb_check(policy,snapshot);
}
#endif
