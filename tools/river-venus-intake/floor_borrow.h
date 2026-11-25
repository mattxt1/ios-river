/* Pure conditional borrowing of existing0299 retained boot votes. No requests. */
#ifndef RIVER_VENUS_FLOOR_BORROW_H
#define RIVER_VENUS_FLOOR_BORROW_H
#ifndef KERNEL
#include <stdint.h>
#include <stdbool.h>
#endif
struct vfb_policy {bool exact_source_verified,same_rail_verified,no_overwriters_verified;uint32_t venus_hz,crypto_hz;};
struct vfb_snapshot {bool same_boot,attempted,rpm_ready;unsigned attempt_mask,ack_mask,boot_ack_mask;int last_rpm;uint32_t last_id,next_id;};
enum vfb_status {VFB_INDETERMINATE,VFB_UNAVAILABLE,VFB_BORROWED};
struct vfb_result {enum vfb_status status;unsigned cx_level,required_level;bool xo_active,xo_sleep,supply_request_issued,physical_voltage_verified;};
static inline struct vfb_result vfb_check(struct vfb_policy p,struct vfb_snapshot s)
{
 struct vfb_result r={.status=VFB_INDETERMINATE};
 if(!p.exact_source_verified||!p.same_rail_verified||!p.no_overwriters_verified||p.venus_hz!=114290000||p.crypto_hz!=80000000||!s.same_boot)return r;
 r.status=VFB_UNAVAILABLE;
 if(!s.attempted||!s.rpm_ready||s.boot_ack_mask!=3||s.attempt_mask!=15||s.ack_mask!=15||s.last_rpm!=1||s.last_id<2||s.next_id<2||s.last_id>=s.next_id)return r;
 /* VDD_DIG114.29MHz LOW_SVS64 and crypto80MHz SVS128; existing CX384
  * and XO1 were exact-ACKed active+sleep and are retained through failures. */
 r.status=VFB_BORROWED;r.cx_level=384;r.required_level=128;r.xo_active=r.xo_sleep=true;return r;
}
#endif
