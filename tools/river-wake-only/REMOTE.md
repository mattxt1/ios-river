# Remote-user activity variant and awake IRQ next step

For autonomous trustedSSH wake, use the separately signed river-wake-remote
prototype first. It passes documented kIOPMUserActiveRemote=1, rather than claiming
a physically local user. It otherwise preserves the local prototype's exact
single-declaration/immediate-successful-ID-release, root/noargs, native3s/host5s/
2KiB limits and no retry/fallback policy. It has no HID, unlocking, framebuffer
writes, persistent hold or new kernel hook. The original local artifact remains
unchanged for separately scoped user-present tests; do not substitute it when
remote policy does not wake the panel.

Remote activity can receive different power treatment from local activity. The
SDK documents both enum choices but neither symbol export nor API success proves
that remote activity wakes River's display. Immediate release can limit efficacy.
Live LockScreen/authentication semantics and powerd behavior remain unverified.
A release error/hang/timeout is indeterminate; server-side cleanup/expiry cannot
be guaranteed by this prototype. Do not retry or fall back to local activity,
Power toggles or raw replay. Use the same one-dark/one-already-awake procedure in
README, with remote output/type identity and separately authorized coordination.
Require visible wake and preserved locked state independently from API returns.

## Relayed live read-only wake diagnostic

Coordinator reportsGPIO65 irq_cfg0xe2, irq_enable0, irq_status0, PONstarted7058,
PONfinished7058, deferred0 and sourcepolled_input, with the helper cleaned up.
These are one live endpoint, not a delivery trace. The enable bit is clear; no
latched status was observed at that instant. Balanced counters establish no
observed PONtransaction in progress across those particular separate counter reads,
not absence of all polling races or interrupts. They do not identify a PMIC/GIC
hardware wake source. Physical touch wake can still work through the running
poller -> sweet_hid_touch -> synthetic Power input while the platform is awake.

## Smallest missing awake IRQ-delivery instrumentation

No IRQ route should be enabled as part of a read-only snapshot. Next offline
implementation should first resolve exact River board TLMMparentIRQ/domain,
GPIO65 target routing and trigger from pinned stock board DTS/pinctrl and existing
XNU GIC dispatch code. Do not guess an INTID from GPIO number or write the0xe2
config wholesale. Existing virtualtimer/IPI delivery proves only those routes.

The minimum first diagnostic should be a passive, fixed read-only report of the
known TLMMparentIRQ's distributor enable/pending/active/config and target route,
using only already validated mappings, plus registered-handler ownership. Exclude
IAR/EOIR/acknowledge/clear registers because reading/using them changes interrupt
ownership. If no handler or parent mapping exists, report that blocker explicitly.
This is a prerequisite for safely arming GPIO65, not a suspend experiment.

After that source mapping is reviewed, an independent default-off awake-only
candidate may register exactly one board-proven handler, instrument entry count,
lastCPU/absolute timestamp, matchingGPIOstatus and handled/spurious counts, and
provide a bounded disarm/restore path. Registration and counter increment alone
do not authorize enabling the route. Any GPIO/GIC mask/routing change must be
explicit opt-in with original state captured and restored, serialize against the
existing poller clearingGPIOstatus, and refuse conflicting IRQ ownership. The
poller's periodic status clear can race a new IRQ handler, so that lifecycle must
be resolved before testing. Never modify CPU idle/suspend paths in that candidate.

Awake test acceptance: a separately coordinated single physical touch generates
a matchingGPIOevent and exactly attributed handler delivery without storm, stuck
pending/active state, lost touch or unexpected Power toggle, while timer/IPIs,
Home/USB/network remain healthy. Missed delivery or unproven route retains the
blocker. Only after awake delivery and restoration are proven should a distinct
CPU-idle/wake integration be scoped. This document implements no such route,
new readout, counter hook or kernel build.
