# River 0370 dark-state timer candidate

This is an offline, opt-in screen-off idle change. It is not platform suspend,
and it has not run on River. The isolated integration branch starts at exact0372/e3f182ff and numbers the
new patch0373 after that source. Candidate boot image0377 is separately reserved
by the coordinator. Bluetooth0375 and the rejected fit-copy0376 remain excluded. The source baseline is commit
`0ce802f6c2bc96327cfe105429338cf12ca75125`, kernel SHA256
`84fa4ce06395a45f780fc05836ccf4f5ec4f78205bc0f230b9004812c14cee1f`.
The full preserved 0370 framebuffer source hashes to
`594bf4f5917c07c8c32abfc966253945005a59e60522f4b9ef75f2b7d325a155`.

## What the measured trial establishes

The saved November 23 original0370 trial shows about63.76 seconds of visible
screen darkness, a readable Lock Screen after power-button wake and touch return
to Home. The paired same-boot endpoints span355.035471 seconds; continuous-minus-
absolute elapsed time lies within±625ns. There was no Darwin-accounted sleep in
that interval. Wired battery readings of4019/4020mV and0mA with external power do
not measure battery-only standby drain. Power-button contact was obscured, so
button-to-panel latency is unavailable.

USB SSH failed after filming while Wi-Fi reached the same running boot. The
saved route/ARP rows cannot locate the USB failure or prove its onset during the
dark hold. Do not treat USB access loss as suspend or wake attribution. The new
candidate changes no USB, network, PHY, reset, audio or input behavior.

Evidence remains in the performance milestone:
`outputs/river-0370-screen-off-wake-result.md`,
`outputs/river-0370-usb-after-wake-audit.md`, and
`work/river-power-sleep/screen-off-0370-20261123T193454762543Z/interval.json`.
The handoff manifest pins these local source reports and endpoint summary.

## Exact source audit and change

In 0370, `AppleCLCD::vsyncFired` notifies all clients before checking `fPowerOff`.
The dark branch completes its cached30-step fade (or six-step fallback), then
continues rearming virtual vsync at the normal cadence. That still invokes the
timer, notification loop and periodic status logic while black. Selector12 sets
power state and marks the frame dirty; the original timer never needed a wake
rearm because it continued at full cadence.

Patch `xnu/patches/0373-river-dark-vsync-idle.patch` adds `rdi=1`, default off.
It keeps every existing fade step at normal cadence, then schedules one callback
per second. It retains a live timer and the existing notification semantics on
those callbacks. It does not stop hardware scanout or change backlight commands,
normal presents, pending/show/retire ownership or surface lifetime.

On a changed display-on request, the driver sets the fixed clock's due time to
now and explicitly requests a1us timer, while holding the existing framebuffer
lock. The scheduling decision and actual timer arm use that same lock. Thus a
callback that began while dark cannot subsequently overwrite display-on with a
stale one-second arm. A callback already executing can still finish existing
work before the wake callback runs;1us is the requested timer delay, not measured
wake latency. The next ordinary arm is bounded by one normal virtual frame.
Dark callbacks are counted separately so a one-second dark tick is not reported
as a badly late60Hz callback. The normal fixed-deadline helper is unchanged.

The pure policy requires both display-off and fade completion. Disabling `rdi`,
or booting original0370, reverses the behavior. Existing599-byte original0370
arguments would become605 bytes with ` rdi=1`; recompute capacity for the actual
integrated image, since other candidates consume command-line space.

## Wake dependencies and hardware suspend boundary

`bsd/dev/sweet_keys.c::ri_thread` reads PMIC PON state and services touch, then
waits10ms. Exact0370 uses `rivertouchlatch=0`, so touch reports are read on that
polling cadence. The optional GPIO65 edge latch explicitly leaves routing-to-GIC
bit0 clear. `SweetHID.cpp` turns a first dark touch into a power-key input and
swallows that finger until release. These wake mechanisms need the running CPU
and input worker. This patch deliberately preserves them.

`SweetCPU::quiesceCPU` and `haltCPU` panic as unimplemented. A true suspend effort
must first establish a wake-capable PMIC key interrupt and/or touch IRQ route,
GIC configuration and pending-event handling, boot-core wait/return, secondary
CPU quiesce/restart, and RPM/clock/interrupt restoration. Storage, panel/input,
USB PHY/DWC3/ECM, WCNSS and ADSP/codec state then need explicit resume contracts.
Slowing input polling or stopping the CPU before proving those routes risks
removing the existing wake mechanism. It is outside this change.

## Host verification and limits

`tools/river-dark-idle/test-dark-idle.py BASELINE_XNU NEW_OUTPUT` copies only the
framebuffer and clock header, applies the patch with zero fuzz, then host-compiles
the actual scheduler and wake bodies plus the actual callback accounting fragment.
ASan/UBSan passed167 policy checks and20000 concurrent operations. The same
harness passed ThreadSanitizer. Cases cover opt-out and opt-in, fixed and legacy
cadence, both fade limits, stale-arm ordering around wake, repeated concurrent
power/callback activity, and an hour-long dark interval without catch-up or bogus
lateness. The existing fixed-frame-clock regression also passed. Source reversal
confirms presentation, fade, ownership and all unrelated code are byte-identical.
A source check ensures the user-client wake hook has public access.

The mature-dark model schedules60 callbacks instead of3600 over60 seconds
(98.33% fewer virtual-vsync callbacks in that model). It does not model device
power, backboardd expectations or the other100Hz/1kHz polling workers. This is
not an energy, temperature, battery or hardware-suspend result. A full native
kernel compile, linked image and live qualification are still required. No native
build tree was copied or mutated for these tests.

## Pass/fail criteria for a future single cycle

These are test acceptance limits, not claimed measurements:

| Check | Pass | Fail or indeterminate |
| --- | --- | --- |
| Physical power-button wake | One press produces a readable Lock Screen within10s, then one unlock restores responsive Home/edge touch and original brightness. | No wake by10s, a spontaneous wake during the hold, repeated input needed, wrong brightness, failed touch, crash or boot change. Stop and retain ownership. |
| First visible frame | Film unobscured button contact and the whole display with original timestamps. Require a monotonic, bounded first-light/contact interval and compare opt-out versus opt-in at matched settings. | Obscured contact, dropped/edited timing or no matching control makes latency indeterminate. A measured opt-in delay more than one1Hz fallback period (1s) beyond its matched control fails the rearm qualification; a<=1s difference is only a coarse acceptance gate, not proof of equal responsiveness. |
| Post-wake USB | Keep cable fixed. Same ECM identity enumerated on the host; paired host/device snapshots retain the expected address/route/link, and one bounded trusted USB read completes after wake. | First timeout, enumeration loss, route/neighbor failure or changed device identity fails USB restoration. Preserve host snapshot and the first failure; separately coordinated Wi-Fi can recover evidence but cannot convert USB failure into pass. |
| Dark callback count | Same-boot enabled1, one matched enter/wake pair, unchanged entry counter across the hold, rearm counter increments once, and callback delta roughly one per mature-dark second. For a filmed60s hold after fade, accept57–63 dark callbacks to allow landmark/fade quantization. | No enter, disabled mode, crossed boots, multiple cycles, missing wake row, wrong rearm count, callback growth near60Hz, or count outside the chosen interval is failure/indeterminate. Use observed mature-dark duration when the filmed hold differs from60s. |
| Post-wake cadence | First ordinary timer scheduling returns within one normal virtual period after the explicit wake arm; visible UI continues normally with stable service PIDs. A later instrumented timing trace must establish this separately from request-time logs. | A remaining1Hz UI/callback cadence, catch-up burst, stale dark arm, or missing timing evidence blocks a cadence claim. |

The original filmed63.76s trial cannot meet contact-to-first-frame timing criteria
because the button contact was hidden. The new1us request and host tests do not
supply that missing physical timestamp. The callback acceptance band is intended
for a single controlled60s trial and is not a battery or hardware-residency metric.

## Minimal future diagnostic and rollback

This plan is not authorization for device access. Integrate separately from the
frame-pacing patch: both touch `armVsync` and the callback's frame-clock accounting.
Keep source and kernel/image/boot-argument hashes together. Build in a coordinated
shared incremental tree after source commit; retain a verified original0370 image.

Start with the candidate opt-out to check unchanged fit, touch edges, services and
frame cadence. A separately coordinated opt-in boot then uses one ordinary filmed
power-button dark hold and wake, with cable, radios, brightness and audio fixed.
No probing runs during the dark hold. On wake, read one bounded kernel tail and
match the enabled/enter/wake `RIVER FB IDLE` lines from the same boot. The entry
counter and cumulative dark-callback count, differenced across the one cycle,
make the reduced scheduling measurable without a new polling thread. A hold that
never reached an `enter` record does not qualify dark throttling.

Check readable Lock Screen, original brightness, Home, edge touch, current kernel
and boot identity, stable service PIDs, audio and Wi-Fi, and both host/device USB
snapshots. If USB fails, preserve the first failure and use only separately
coordinated trusted transport recovery; do not infer suspend or reset the USB
controller. Stop after the single cycle; no automatic second power input or retry.
A missing wake within10s or unexpected lit interval retains ownership for recovery.

Coordinate return to exact original0370 on any failure, prove original current
kernel/renderer and candidate exclusion as applicable, Home/fit/touch/health and
exact owned-file cleanup before release. A separate matched battery-only lit/dark
energy measurement is needed before claiming standby savings. Hardware suspend
requires additional residency and wake-source evidence beyond these endpoint
clocks and virtual-vsync counters.

## Isolated 0377 packaging

The 0377 integration starts at exact on-device-proven0372 source commit
e3f182ff0d877e90774ce8dee526a05f37609582 and image
3f635c85bafdf1a5f25f30c65ed5003683fa2578d9f25fa09f52e42c9ba9f1a4.
Only the dark-idle patch is added. The rejected fit-copy optimization and Bluetooth
changes are absent. The native kernel is built in one APFS clone of the exact0372
seed through the committed incremental build workflow; the seed remains untouched.

The existing0372 command line is607 bytes. Adding ` rdi=1` alone would overflow.
The candidate uses the exact XNU boot parser's equivalent numeric spellings
`msgbuf=1M` for1048576 and `debug=12` for0xc, retaining the same numeric values and
all other tokens including `rfast=1`. These encodings free exactly six bytes, so
the candidate with opt-in remains607 bytes. Parser equivalence is compiled and
host-tested from the exact0372 source; it is not inferred from a shell parser.
Rollback is the unchanged original0372 image/hash and does not depend on rebuilding
or removing the opt-in from a generated image. Temporary boot only; no deployment
authorization or River access is implied by this package.


0377 native packaging completed offline: imageSHA256
7d1d76f1abc47a8e2cdab7aafaa956a84a44fc7f3b4cbf7c751211af4a31da65,
33122304bytes/607args; kernel2a4c29da90a280513c29e79ed19d8ec8a5cc18f29eaceff6b3c404f0941a019f,
UUID F297B3D3-620F-3681-8E5F-29A5F5A1BAA7. Native reset source matches0372;
actual reset-header fault model passed ASan/UBSan. Symbols and native framebuffer
disassembly contain dark scheduler/wake code; packed kernel segments independently
match. Firmware/RiverFiles/shim/ADT configuration are exact0372. The exact boot
parser numeric equivalence passed ASan/UBSan. Live validation remains pending.
The one cloned incremental job reused existing ccache; remaining disk8.7GiB.
