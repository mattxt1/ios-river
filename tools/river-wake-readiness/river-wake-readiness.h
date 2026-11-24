/* On-demand read-only observation of already mapped River wake-input state.
 * GPIO65 addresses/register meanings match exact0372 ri_thread. No new mapping,
 * PMIC observer transaction, IRQ acknowledge, pin mux or routing writes. */
static int
river_wake_readiness_sysctl SYSCTL_HANDLER_ARGS
{
 if (req->newptr) return EPERM;
 if (!kauth_cred_issuser(kauth_cred_get())) return EPERM;
 if (!ri_touch_ok || !ri_touch) return ENXIO;
 uint64_t begin = mach_absolute_time();
 uint32_t pon_started = __atomic_load_n(&ri_pon_started, __ATOMIC_SEQ_CST);
 uint32_t pon_finished = __atomic_load_n(&ri_pon_finished, __ATOMIC_SEQ_CST);
 uint32_t cfg = ri_rd(ri_touch, 0x1000);
 uint32_t inout = ri_rd(ri_touch, 0x1004);
 uint32_t irq_cfg = ri_rd(ri_touch, 0x1008);
 uint32_t irq_status = ri_rd(ri_touch, 0x100c); /* read only, never acknowledge */
 uint64_t end = mach_absolute_time();
 char note[512];
 snprintf(note, sizeof(note),
  "protocol=1 begin_abs=%llu end_abs=%llu gpio=65 cfg=%#x inout=%#x irq_cfg=%#x irq_status=%#x irq_enable=%u irq_raw=%u irq_detect=%u irq_polarity=%u pon_started=%u pon_finished=%u pon_deferred=%u source=polled_input suspend_ready=0",
  begin, end, cfg, inout, irq_cfg, irq_status, irq_cfg & 1u,
  (irq_cfg >> 4) & 1u,
  (irq_cfg >> 2) & 3u, (irq_cfg >> 1) & 1u,
  pon_started, pon_finished,
  __atomic_load_n(&ri_pon_deferred, __ATOMIC_SEQ_CST));
 return sysctl_handle_string(oidp, note, 0, req);
}
SYSCTL_PROC(_debug, OID_AUTO, river_wake_readiness,
 CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED, NULL, 0,
 river_wake_readiness_sysctl, "A", "Read-only mapped River wake input observation");
