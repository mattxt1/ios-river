# Next step toward River system power: read-only wake readiness

Coordinator relayed the 0377 live result:55 dark callbacks over55.33811s, one
wake rearm after a physical Power-button cycle, readable Lock Screen, same boot,
first post-wake USB SSH success, and no Darwin-accounted sleep within−156to+417ns
endpoint uncertainty. This corroborates screen-off timer throttling and recovery.
It does not establish CPU retention, platform collapse, a hardware wake interrupt,
or battery-only savings. The physical proof and unchanged0372 return path remain
separate from this new offline diagnostic.

## Selected actionable observation

Patch0374-river-readonly-wake-readiness.patch adds a root-only read-only sysctl to
exact0377 sources. It uses the already validated and mapped Novatek GPIO65 page
at physical0x01040000, with existing offsets0x1000/1004/1008/100c for GPIO config,
input, interrupt config and latched status. These offsets and enable/raw/detection/
polarity bits are the ones already used by exact River ri_thread. It performs
exactly four fixed32-bit reads, no loops, new mappings or interrupt acknowledgement.
The GPIO latched-status register is read only; it is not cleared. It reports raw
registers as well as the existing decoded bits; target/GIC routing is not decoded
or assumed. These observations must not be confused with actual IRQ delivery.

The handler also atomically reads existing PON transaction started/finished/
deferred counters and brackets its reads with absolute clock ticks. It sends no
SPMI observer command, writes no PMIC state, and doesn't serialize or delay the
input worker. Counter values are observations taken separately, not an atomic
snapshot of a PMIC transaction. A mismatch can simply mean a poll in progress.
It rejects writes and nonroot access before any MMIO; missing/unvalidated touch
mapping returnsENXIO. It makes no suspend-ready claim even if IRQ enable is1.

The standalone signed iOS arm64 helper river-wake-readiness has a3s native alarm,
reads the fixed sysctl once plus bootargs/boottime, records continuous/absolute
clock brackets/timebase and host CPU scheduler ticks, prints at most about2KiB,
and exits. No argument controls, writes, retries or polling. Bound its future host
capture to5s/4096bytes. It is not useful on a kernel without the new sysctl and
fails with21 rather than silently substituting a different source.

## How this narrows the implementation dependency

Exact River's optional GPIO65 latch leaves IRQ-enable bit0 clear; exact0377
bootargs retain rivertouchlatch=0, and PON/touch are serviced by a10ms input loop.
If observed enable remains0, that touch path cannot be relied upon to interrupt
an idle/suspended CPU. Changing hardware target routing without a registered GIC
handler would be unsafe. If enable is1, inspect raw config and the actual GIC
routing/handler ownership next; this sysctl does not read interrupt acknowledge
registers or infer an interrupt number. A latched pulse shows a GPIO event, not
CPU wake attribution. PON poll-count increments show the existing worker ran,
not that PMIC PON is armed as a wake source.

The CPU scheduler-idle delta can show substantial idle accounting while those
polls continue. It cannot identify whether the scheduler used WFE, WFI, retention
or power collapse. Paired continuous-minus-absolute brackets distinguish Darwin
accounted sleep only. A true suspend effort still requires a tested PMIC/GPIO to
GIC wake route, boot-core wait/return, secondary-core quiesce/restart and RPM/clock
restoration. Current SweetCPU::quiesceCPU and haltCPU still panic. This patch
leaves those entry points untouched and never requests PSCI CPU_SUSPEND/CPU_OFF.

## Future bounded measurement, separately authorized

No River or OBS access is authorized by this document. First native-compile/link
the committed patch in the existing incremental tree, preserving the unchanged
0372 reset code and proving sysctl inclusion. Build a separately named candidate
and rollback manifest; no new boot image has been generated here. The0377 image
and kernel remain untouched by this offline diagnostic preparation.

In a coordinated slot, positively identify the expected kernel, bootargs, Home,
fit/touch/services and both routes; use a unique staged signed helper and exact
hash/no-writer checks. Run one snapshot awake, let the helper exit, then make one
ordinary filmed dark/Power-button cycle with no diagnostic probes during dark.
After visible wake, take one snapshot; use analyze.py on the saved endpoints.
Require same boot/timebase, monotonic nonoverlapping clock intervals, positive
helper exits, healthy Home/USB/services and exact cleanup. A transport failure is
not a sleep result and needs separately coordinated recovery. Do not repeat or
change IRQ routes, GPIO mux, touch firmware, PMIC masks, CPU state or reset controls.

Record raw GPIO IRQ enable/config/status at both endpoints, PON started counter
delta, scheduler ticks and clock-gap uncertainty. Disabled GPIO65 enable is a
concrete blocker for that route. Missing maps, version mismatch or incomplete
readback are indeterminate. GPIO65 enabled, a latched event or high idle ticks
never suffice to authorize suspend. The next development step should register
and instrument one proven board IRQ route with ownership and delivery counters,
then validate delivery while fully awake before any CPU low-power entry.

## Offline validation

The actual handler passed261ASan/UBSan host cases: writes/nonroot/missing mappings
perform zero reads; all256 low-byte IRQ configs decode correctly; copyout errors
propagate; all positives perform four fixed reads and one bounded copyout. The
patch applies with zero fuzz to the exact0377 sweet_keys.c, changing only one
include plus the new header. Paired analyzer tests cover normal/wrapped counters,
boot mismatch, reversed intervals, invalid timebase/GPIO and extra output. The
native iOS helper compiled warnings-as-errors and passed strict signing. No full
new kernel compile/link or live diagnostic was performed. Source/header identity,
helper hash and tests are pinned in the local diagnostic manifest.

## Native diagnostic artifact completed

The exact523c0d1 source compiled/linked successfully from oneAPFSclone of verified
0377, with sharedcache. Temporary descriptive test image (no newly reserved image
number) SHA256d93496d81bdff9148cdc3ae1177fc5557203a049df35a6e79ea6288522bce937,
33122304bytes/607args, kernelUUID741EA8A5-D8E3-3C7B-ACBF-625885E3736D,
kernelSHA6094ee77e0e0a50970d342060d79a7f5c51d4329514ddae9f38d2ac76ae2b664.
Packedkernelsegments independently match; original0377 bootargs/firmware/RiverFiles/
shim/ADTconfiguration remain exact. Dark-idle/reset sources remain exact0377;
linked diagnostic/reset/wake symbols and inputobject disassembly were verified.
The signedhelper is bundled alongside PAIRING.md and analyze.py in local outputs/
river-wake-readiness-test. No live diagnostic, River or OBS action occurred.

## Separate Mac-driven wake investigation

Existing phone-tools/wake_display.c calls framebuffer selector12 with value1.
That is idempotent at the framebuffer state level, but it bypasses system power/
LockScreen policy and alone cannot prove a proper UI wake. It is not selected as
the coordinator command. Raw touch replay guards against locked targets and is
also not selected: replay would be downstream of the physical touch-to-wake hook.

The installed SDK's local IOPMLib.h documents IOPMAssertionDeclareUserActivity as
a display-power-on activity declaration; the installed iPhoneOS IOKit.tbd exports
that symbol and IOPMAssertionRelease. This is a concrete existing API lead, not
proof of its behavior or policy on River's iOS userland. Its header documentation
is macOS-facing. No new kernel hook is justified before testing that existing
power-manager path in isolation. Caller location (local versus remote), assertion
lifetime/release, iOS error behavior and whether it notifies the native Lock Screen
need qualification. A display-on request must not be treated as authentication.

The next command prototype should make one bounded activity declaration, accept
only known return codes, never fall back to Power-toggle/rawHID/framebuffer-only
writes, preserve the lock state, and avoid repeated assertions or an indefinite
prevent-sleep hold. Host mocks should prove one call/no retry/timeout cleanup and
already-awake non-toggle behavior at the command boundary. A separately authorized
live one-shot test must compare locked/awake state and visible LockScreen before
claiming support; static export/header evidence cannot prove those UI semantics.
This investigation made no live call or new kernel wake hook.
