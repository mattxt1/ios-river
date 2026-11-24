# Bounded wake-only local-activity prototype

The signed arm64 iOS16 prototype declares user activity through
IOPMAssertionDeclareUserActivity using kIOPMUserActiveLocal (enum value0), then
immediately calls IOPMAssertionRelease on the returned successful assertion ID.
The installed macOS IOPMLib.h documents the local-activity type and display-on
semantics; the installed iPhoneOS IOKit.tbd exports both functions. iPhoneOS omits
the power-management header, so the prototype reproduces the narrow ABI and
resolves both functions before any declaration. Missing framework/symbols fail
closed; no direct framebuffer fallback or new kernel hook is used.

This is a prototype, not proven River wake support. A local declaration is
appropriate only for the coordinated test with the actual user physically present;
it is not a remote-session policy override. It contains no HID/event injection,
Power toggle, lock-screen gesture, unlock call, framebuffer write, kernel control,
prevent-sleep assertion, background service or repeated activity declaration.
Already-awake behavior is non-toggle at the API boundary: the same activity call
may refresh the idle timer, so it is not a no-op for idle-deadline accounting.

Native deadline3s, host recommendation5s/2048bytes. Root-only/noarguments. Strict
signing passed. The name identifies the one coordinated activity. It prints API
return evidence only, never physical-wake or authentication success. A successful
declaration always gets one immediate release, even if the returned ID is0.
Immediate release avoids retaining a deliberate prevent-sleep hold, but may also
reduce wake efficacy; that is a live test question. It does not deliberately wait
for a display frame before releasing.

No output means no success claim. Missing symbols exit20, declaration failure21,
release failure22, native timeout124; badarguments2/nonroot77. A native timeout
exits via _exit and reports indeterminate. The timeout handler cannot safely call
power-manager APIs, and if release hangs/fails the tool cannot prove assertion
cleanup. Do not retry: retain the failure evidence and verify process/power-manager
assertion state through a separately coordinated recovery check. Process-death
cleanup and iOS user-activity expiry are not host-tested here, so no guarantee of
server-side cleanup is made on an ambiguous failure. There is no persistent
assertion requested by design, and all normal successful paths release explicitly.

## One dark and one awake check, coordinator only

No live action is authorized by this document. Keep a working physical touch/
Power wake path and exact current boot/reset recovery available. Coordinator
reserves River and verifies kernel/boot/Home/health/USB/known display and lock state.
Use a unique root0700 temporary helper path, exact signed hash and exclusive staging.

1. Start from a known awake but still locked Lock Screen, with authentication
   required and no active app gesture. Record visible lock status and timestamp.
   Let the display go dark by one ordinary coordinated Power press; no injected
   gesture or unlock. User remains physically present and watches the camera.
2. Send exactly one helper invocation over the already trusted transport,
   stdinDEVNULL/host5s/output2KiB. Record full output/exit and camera time. Require
   begin, declared and released with exit0; then independently verify the panel
   wakes to the readable Lock Screen within10s without unlock/app navigation.
   Same boot, same lock state/authentication requirement, no UI dismissal and
   stable Home/services/network after normal authorized unlock are required.
3. If the dark test passes with full assertion release, use one separately
   coordinated invocation while the same Lock Screen is already awake. It must
   remain awake and locked, without a toggle, gesture or navigation. Expect only
   one declaration/release again. This tests non-toggle behavior; an idle timer
   refresh is expected and is not a lock-state change.
4. On failure/timeout, do not issue another activity call or try direct-selector/
   HID fallback. Preserve the first evidence and retain coordination for physical
   recovery. A success return without visible wake is API-only success and fails
   wake qualification. A changed lock state fails authentication-preservation
   qualification regardless of API returns.
5. Stop after those two approved invocations. Verify helper process gone and
   assertion release evidence, exact unique helper removal/absence, normal
   automatic display idle behavior and baseline health before release. If API
   release did not complete, do not claim cleanup or a restored idle deadline.

Host tests compile the actual prototype with mocked dynamic-loader/API boundaries
and real child-process alarms (3s scaled to1s). Thirteen cases cover success,
modeled dark/awake, ID0, unavailable framework/symbols, bad args/nonroot, declare
and release errors/hangs, and no repeat calls. These mocks cannot prove native UI
lock-state semantics, powerd behavior or hardware wake latency. No River/OBS/API
live calls or kernel build were performed.
