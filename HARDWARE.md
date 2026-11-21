# River battery, backlight and native feedback

The November 19 candidate adds patches 0346–0349 and an opt-in SpringBoard
bridge. The prepared 0349 image was sent and accepted via temporary fastboot
boot. The user confirmed Home, navigation and typing. Trusted Wi-Fi SSH
verified the installed bridge and collected the hardware baseline. No audio
initialization, enable, playback or capture was performed.

The final **0349** kernel build, iOS arm64 library/helper builds and host checks
pass. The applied source hashes match the host-tested inputs. Local candidate:
`outputs/hardware/river-hardware-0349.img` (27,168,768 bytes, command line599).
Image SHA-256:
`9e1e80630e7eb85424f34fd08fe4beca5659137dc9c094c02361b1fc3bddf4b8`.
Kernel source commit `5f082ba2fea73f9bb35f47e50aade9efe5669768`;
full source/provenance and rollback hashes are in
`outputs/hardware/candidate-manifest.json` in this task workspace. The prior
0348 image is superseded and marked do-not-boot in its retained manifest.

| Area | Candidate implementation | Still required |
| --- | --- | --- |
| Battery reporting | QG voltage/current plus bracketed SMB5 path/state, errors, temperature status, enabled modes and enable-command observations. Publishes raw charger fields and separates external power, enabled charge capability, charging and full. Retains last complete sample on any failed read or detected transition. | Correlated cable/load/recovery traces; measured battery temperature and proper learned fuel-gauge SOC. Percentage remains the existing voltage/current estimate. |
| Charging | Reports disabled, paused, temperature-blocked and faulted charging without claiming that USB power means cell charging. Hard temperature/AFP and battery overvoltage block a capable/charging report. | An explicit charger owner with thermal/JEITA/MMI policy, verified limits and physical charge-current/temperature validation. This candidate does **not enable charging** or write charger controls. |
| Backlight | Native brightness setters/notifications feed the existing DSI DCS 0x51 driver. Driver clamps before arithmetic, reconciles sleep/wake under the DSI lock, and records a sent level only after successful DMA. | Control Center/Settings path coverage, sleep/wake races, failure/retry, brightness range and UI responsiveness on the actual phone. There is no automatic periodic DMA retry. |
| Haptics | UIKit selection, impact and success/warning/error notifications map to bounded AW8691 RAM-waveform pulses. Worker mailbox handles gain, stop and deadlines; native mode suppresses unconditional raw-touch/key pulses. | Actual system call-path coverage, user preference/suppression policy, tactile comparison, keyboard/ringer/alerts and app-wide delivery. Full Core Haptics pattern players, curves, synchronized audio and RTP streaming are **not implemented**. |

The actuator is the probed **AW8691**, chip ID 0x91, on QUP2 address **0x5b**;
older README references to AW8697/0x5a were incorrect. QUP2 remains shared
with the speaker amplifier and uses the existing transaction lock. The new
feedback endpoint does not initialize or enable the audio backend.

## 0353 physical-output diagnostic candidate

Patch 0352 verifies the AW8691 RAM waveform byte for byte before publishing
readiness and selects the same 12 kHz PWM mode as the matching Motorola
driver. It clears the read-only interrupt register by reading it before
writing GO, clears the remaining queue and loop slots, and starts one
bounded RAM waveform from standby. The first four pulses sample the
controller at start and end. The previous gain cap and bypass mode apply.
On 0353, the user clearly felt the direct pulse. The kernel reported GO=1
at gain 0x28 and DONE at the worker's end sample about 106 ms later. The
100 ms request bounds the stop deadline. The non-repeating waveform can
finish sooner.

The iOS 16.7 Sounds and Haptics Settings binary reads the system switch
from `effects-haptic` in `com.apple.preferences.sounds`. The keyboard switch
uses `UIKeyboardPreferencesController.visceral` and posts
`com.apple.keyboard.preferences.haptic-feedback.changed`. The 0349 bridge
uses a provisional key and does not yet implement the verified keyboard path.
The current candidate changes the kernel only while we isolate output.

Motorola reference: [AW869x driver](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/drivers/misc/awinic/aw869x/aw869x.c)
and [River board description](https://github.com/LineageOS/android_kernel_motorola_sdm632/blob/e098be34e94ab00ad922803492995eef75017d78/arch/arm64/boot/dts/qcom/sdm632-river-common-overlay.dtsi).

## Native actuator path review

On temporary boot 0356, the user felt the SpringBoardHome icon menu tap.
AW8691 reported the bounded pulse and DONE. The native Settings
compatibility library and original Sounds framework were both mapped in the
active Preferences process. The Sounds page still hid both controls, and
the keyboard preference read off. Keyboard and switch validation remain
open.

The reviewed HakiOS Redwood implementation selects the native closed-loop
haptics path through the product device tree. Its audio HAL registers a
mono output named `Actuator` and passes mixed signed 16-bit samples to the
actuator driver. The driver approximates the signal with board-specific
firmware waveforms and a gain envelope. Its published tests cover system
feedback, Home menus, ringtone vibration and Core Haptics. The 0356 River
device tree contains `/product` and lacks `/product/haptics`. The existing
installed HakiosAudio plug-in contains the Actuator UID and
`/dev/hakios-haptic` path. Live enumeration returned two devices and zero
Actuator devices, and the device node was missing. River needs both a
verified native route and an output implementation before activating that
capability. Keep River's tested AW8691 gain cap and pulse bounds, keep
I2C out of the audio callback, and use one owning route to prevent duplicate
pulses. Start with read-only enumeration and a silent actuator stream to
prove the iOS 16.7 route before connecting it to physical output.

[HakiOS device tree builder](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/xnuloader/mkidentity.py)
· [HAL plug-in](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/userland/src/audio_plugin.c)
· [AW86927 driver](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/drivers/haptic/hakios.haptic.c)
· [Published test sequence](https://github.com/oosexgang/hakios-xnu-kernel/blob/63fc2b4633bac3af8e57dadab9f5a8d4cb940438/userland/rc.jobs.haptic)

## 0349 device results

- **Battery.** The connected read-only sysctl reported 3719 mV, 0 mA and 16%
  estimated charge. SweetBattery and IOPS agreed on external power and no
  charging. The unplugged sample read 3550 mV, −651 mA, 5% estimated,
  external=0 and path=0x02. After reconnect, the sample read 3680 mV, −158 mA,
  13% estimated, external=1 and path=0x95. Charger state stayed 7, the enable
  command stayed zero, and charging remained off. These snapshots establish
  the external-power state transition and the estimator's load sensitivity.
- **Brightness.** The user confirmed the Settings slider dims and brightens
  the display smoothly, applies immediately and retains brightness after
  lock/wake. Kernel logs contain successful DSI panel-level transfers.
  Control Center reflects the brightness level but its brightness slider
  cannot be dragged. Its volume slider responds.
- **Haptics.** The kernel identified and initialized AW8691 and the observer
  returned native mode=1 and haptic ready=1. The user felt nothing while
  typing in Spotlight or long-pressing a Home icon. A verified standalone
  UIKit impact request and a separate direct 100 ms motor request completed,
  but the user felt neither. The direct helper confirms submission only.
  Core Haptics reports supports_haptics=false.

## Enabling the candidate

Default boot behavior stays unchanged. The combined `libcgprobe.dylib`
contains the existing 0345 UI code and the new bridge at its current
SpringBoard injection path. `riverfeedback=1` enables native bridge mode;
it does not publish `AppleARMBacklight` or turn on its previously problematic
CoreBrightness digital filter path. `riverbl=1` and `riverhaptics=1` must
already be configured for the underlying drivers.

`debug.river_native_feedback` is a read-only mode value.
`debug.river_haptic` reads readiness without touching I2C. A write encodes
`gain << 16 | milliseconds`; gain is 1–0x28, duration is 1–1000 ms, and zero
stops. Reserved/negative/overrange values are rejected. Requests are queued,
not playback acknowledgements. The existing 10 ms input worker owns AW8691
register writes. The single-slot mailbox uses the latest request, rather
than a lossless pattern queue. Native feedback is therefore an approximation
of the existing RAM waveform, not a Taptic Engine waveform renderer.

The endpoint permits bounded mobile-user requests only when native mode is
enabled. `/usr/local/bin/vibrate` retains its prior privileged interface.
Explicit `RIVER_HW_BRIGHTNESS=0` or `RIVER_HW_FEEDBACK=0` disables that part of
the bridge in an injected process; `1` explicitly enables it. Without an
override, both follow the kernel mode. An environment override does not
override the kernel endpoint's readiness/mode checks.

Only SpringBoard receives the combined candidate library. Injecting it there
does not inject third-party applications or intercept every private UIKit,
BackBoardServices or Core Haptics call. The BKS weak interposer and public
UIScreen hooks need iOS16 runtime confirmation. UIKit hooks forward original
methods, check their type encodings, avoid changing inherited parent methods
and deduplicate nested synchronous calls. The `haptic-feedback` preference
in `com.apple.preferences.sounds` is honored when present, but its exact
relationship to all iOS16 Settings and system suppression policies remains
unverified. Do not describe this as full system haptics integration.

## Build and host validation

```sh
sh tools/build-river-hardware.sh /absolute/output --with-ui
python3 tools/test-river-hardware.py /absolute/applied/xnu
python3 tools/test-river-battery.py
python3 tools/test-river-ui-library-repack.py
python3 tools/test-river-search-switcher.py
python3 tools/test-river-folder-fallback.py
```

The new host runner compiles the actual patched observation/polling,
backlight, haptic endpoint/playback and Objective-C hook functions with
ASan/UBSan, replacing hardware/IOKit boundaries. It checks nine individual
read failures, mapping contention/failure, cable/state transition rejection,
VI sentinels, all eight charger states, hard/soft thermal limits, errors,
command/mode/suspend/DC handling, first-sample absence, stale retention and
recovery. Backlight checks cover stale queued requests after sleep/wake,
duplicate suppression, DMA failure followed by a retry or a return to the
previous requested brightness, lock order and
overflow/range bounds. Feedback checks cover packet validation, stop, legacy
mailbox compatibility, all six register-write failure positions, maximum
gain/duration, forwarding, nested calls and ABI mismatch rejection.

`tools/test-river-battery.py` still reproduces the historical 0267/0290/0291
defects. The new runner tests the current 0346–0349 applied source. Host
results establish software behavior; they do not prove motor output, charger
operation, calibrated charge percentage or panel luminance.

## Device validation sequence

`tools/river-hardware-session.py preflight` verifies the pinned0349 and rollback
image hashes, helper hash and embedded XNU command line. `boot` additionally
checks the expected serial/product and issues only temporary `fastboot boot`.
It records command results under this task's outputs/hardware/device-0349.
After visually confirming fresh navigation/keyboard, `collect --home-ready`
verifies the installed bridge, stages/readback-verifies the read-only helper,
and captures battery/framework, audio status, kernel and two CPU snapshots.
It performs no audio initialization, haptic request, brightness or charger write.
`stacks --home-ready` captures SpringBoard/backboardd/Preferences stacks and
kernel logs when diagnosing a pause. It is a point-in-time sample, not a stall
detector or a frame-rate measurement. A nonzero/timeout result stops dependent
operations. Use `--manifest` outside this task's current directory layout.

The original session lacked USB access. In the continuation, approved USB
access let the guarded runner verify the expected serial and product and send
0349 on November 19. Fastboot reported success and macOS subsequently saw
River XNU USB Ethernet. SSH reached the Dropbear banner once and stalled
during key exchange. The known Wi-Fi fallback initially timed out and worked
after Home was confirmed and the user joined Wi-Fi. The authenticated
collector captured kernel, process, framework and battery evidence.

1. Verify the candidate and full 0345 rollback hashes. Verify product River;
   use temporary `fastboot boot` only, never flash. Do not initialize audio.
2. Confirm fresh home/navigation/keyboard/Wi-Fi responsiveness before controls.
3. Collect the read-only `river-hardware-check` report, plus `battcheck`/IOPS
   publication. Compare voltage/current, raw blockers and published state.
   The check's default mode creates no haptic engine or player and performs
   no brightness/feedback action. Capability flags are not playback evidence.
4. With the user ready, check Control Center/Settings brightness, minimum and
   maximum brightness, repeated lock/wake, and UI responsiveness. Read back
   the framebuffer level; visually confirm actual luminance changes.
5. Exercise selection, impact and all three notification feedback patterns,
   user disable, keyboard and real system actions. Determine which private
   paths bypass the public hooks before extending them. Confirm a stop and
   continued navigation. Do not infer app-wide/Core Haptics support from a
   successful injected-helper pulse.
6. Collect timestamped battery/cable/charger state over transitions and a
   bounded load change before modifying the estimator or enabling charging.

The standalone library and `river-hardware-check` are built separately for
controlled native API tests. Stage and hash-verify them before using
`DYLD_INSERT_LIBRARIES=/usr/local/lib/libRiverHardware.dylib` with the helper.
Only explicit `--brightness 0..1` or `--feedback selection|impact|success|warning|error`
arguments request hardware actions. Default output includes native mode,
readiness, charger sample, selected IOKit properties, framework capabilities
and relevant runtime feedback-method signatures. Keep captures private.

Sources: the pinned Motorola/Qualcomm SMB5 definitions and status driver
linked in [BATTERY-STATUS.md](BATTERY-STATUS.md), Apple's
[UIKit feedback API](https://developer.apple.com/documentation/uikit/uifeedbackgenerator)
and [Core Haptics player contract](https://developer.apple.com/documentation/corehaptics/chhapticpatternplayer),
and the original reverse-engineered
[BackBoardServices setter declaration](https://github.com/davidmurray/ios-reversed-headers/blob/master/BackBoardServices/BackBoardServices.h).
The private BKS declaration is not independent proof of its current iOS16 ABI.
