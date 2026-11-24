# Idempotent River host wake: source scope after remote activity did not wake

Coordinator reports the remote-type activity declaration and immediate release
both returned success, while OBS remained dark. The helper/process was cleaned
up. Record this as API success with no observed display wake. It does not prove
an API error, decoder issue, a broken physical wake path or hidden authentication
change. Neither local-type substitution nor direct-panel writes are justified as
a fallback. Existing remote/local prototypes remain separate, consumed live
attempts must not be repeated without coordination.

## Exact physical dispatch semantics

SweetHID.cpp::sweet_hid_touch checks each valid finger. A finger already marked
sweet_touch_waking is swallowed until release. A new down while sweet_fb_display_off
is true marks that finger; if no other marked finger exists it sends
sweet_hid_key(0,1) then sweet_hid_key(0,0), then returns without digitizer delivery.
The key function maps index0 to consumer-page Power. This lets physical touch wake
the normal system while the CPU/input poller is running; it does not unlock or
inject the swallowed touch into the newly visible LockScreen.

The display-off state is a volatile boolean published by framebuffer selector12,
not a generation token for SpringBoard's pending power/input transactions. The
per-finger flags coalesce overlapping touches only until lift, not arbitrary
physical key requests or queued policy transitions. The separate physical PON
poller also dispatches Power through sweet_hid_key. A host command cannot safely
borrow the touch check/key pair and claim wake-only idempotence.

A physical Power press can be queued while the framebuffer still reports dark.
A host then queues another Power pair. SpringBoard may process the first as wake
and the second as lock/display-off. Taking the framebuffer lock around the host
check/enqueue cannot control already queued system events, user activity or the
physical PON path. An atomic host one-shot claim coalesces host requests only.
Rate-limiting or waiting for selector12 acknowledgement leaves the same pending
physical-event race. Holding a kernel lock while waiting for a userland wake
acknowledgement would add deadlock/latency hazards without solving system policy.

The offline model demonstrates these orderings; it does not claim an observed
race on River. No Power-injection sysctl or hook was implemented.

## Safest concrete next investigation

The needed primitive is a wake-specific native LockScreen/system-policy request,
not a toggle or framebuffer command. It must be acknowledged/coalesced by the
same authority that owns display policy, with already-awake behavior explicitly
non-toggle. It must preserve authentication requirements, notification redaction
and locked state. A request may be rejected by policy; rejection is not a reason
to substitute local-user presence, call an unlock API or bypass backboard.

This workspace currently contains no qualified SpringBoardServices wake-only
symbol declaration/ABI or native implementation demonstrating those semantics.
The iOS IOPM remote assertion did not visibly wake in the tested immediate-release
case. Generic Desktop SystemWakeUp usage exists in SDK usage tables, but is a
different usage page than the existing consumer Power service and has no proven
River/iOS dispatch or policy handling. A usage constant alone is not grounds for
new HID injection. No guessed SBS/private selector calls should be compiled into
a supposedly safe tool based only on a name.

The smallest useful offline next input is exact iOS16.7 SpringBoardServices/
BackBoardServices exports plus symbol/interface provenance and implementation or
callsite evidence for a wake-specific request. Read already available local SDK/
source interfaces first; obtain only a separately authorized bounded symbol or
interface inventory if the exact device userland cannot be established offline.
Do not dump processes, inject a framework, attach a debugger or run control calls
to discover wake behavior. macOS power documentation is not evidence of iOS policy.

If a suitable interface is established, implement a separate noarguments command
with one bounded request, exact expected identity, no unlock/navigation/input
calls, and explicit API versus physical/UI outcomes. Host-test duplicate/awake
requests, pending physical wake/power, rejection and lost acknowledgement. A live
one-dark/one-awake test must independently observe readable LockScreen and intact
lock/authentication state; do not equate API success with wake. There is no
production-safe new implementation selected from current source evidence.

If a River kernel hook is ultimately necessary, it must request a verified
wake-specific event upstream of the same native policy, with opt-in and a
well-defined generation/acknowledgement contract. It must not manufacture Power
pairs, set fPowerOff, write brightness, or complete authentication. That larger
contract is not supplied by existing framebuffer state. Keep any such hook
separate from the working dark-idle/read-only diagnostic/reset patch series.
