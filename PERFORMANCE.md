# River performance

## Near-term priorities (November 19)

1. Capture and eliminate recurring pauses in repeatable normal-use flows.
   Spotlight's persistent freeze is the current case. Track Today View,
   App Library and scroll deceleration separately.
2. Measure presentation timing and evaluate a lower-resolution GPU-scaled
   profile against the same gestures at the existing resolution. Log
   individual presentation intervals and missed refreshes.
3. Finish automatic audio and Wi-Fi startup and recovery.
4. Complete normal brightness control, accurate battery and charging behavior,
   and system haptics.
5. Expand app compatibility through complete Files, media, notification and
   sensor workflows.

### Display fit

Display fit is an explicit usability priority alongside presentation timing.
The default River path crops the 1125×2436 iPhone X canvas to the 1080×2270
panel. A centered aspect-preserving fit would display approximately
1048×2270, with about 16 pixels per side. Validate the full canvas, edge touch
and gestures, safe-area and notch placement, portrait and landscape, and
lock/wake on device. Test the lower-resolution profile with the same fit and
input transform so rendering load can be compared independently.

The prior CPU probe fit a still frame but flickered during scrolling. The
VIG0 test produced a blue screen. The A5xx scaler probe left its destination
unchanged. See the October 23 display-fit entry in NOTES.md. These results
favor validating a GPU composition pass and corresponding touch geometry
before enabling a new display mode.


### 0350 RGB fit candidate

The 0350 image selects fit with `riverblit=2`. The existing A5xx copy writes
logical layers into a cached 1125×2436 staging buffer and waits for its fence.
The CPU resamples that owned buffer into the existing RGB flip buffer with
an aspect-preserving 1048×2270 viewport. This keeps the old panel pipe and
avoids reading the live render surface on the CPU. It handles successive
partial logical layers with the same viewport. A failed layer leaves the
last panel frame visible and requires a full layer to recover the staging
buffer. The default `riverblit=1` crop stays available.

The [Pixel 5 port's status-bar hook](https://github.com/DenialOfGravity/ios-redfin/blob/74fac586427ec79484eb1c9ba21a22c35341848c/phone/fps/SweetSB.m)
moves UIKit's leading region because the Pixel hole is on the left.
[River's cutout overlay](https://github.com/LineageOS/android_device_motorola_river/blob/f9b320caf51d7c75041d921ff63f9116f6065001/overlay/frameworks/base/core/res/res/values/config.xml)
places the cutout at the top center with a maximum width of 160 px and a
depth of 110 px. River retains UIKit's split status bar, with the clock
in its left region. The stock 44-point portrait status-bar band maps
to about 123 panel pixels in the fitted viewport. On 0350 the user confirmed
clock clearance, both top and bottom edges visible, and restored physical
touch after an earlier unresponsive period. Text appeared rougher with the
nearest-neighbor fit. The agent verified left and right edge swipes into
Spotlight and edge backdrop taps back to Home over Wi-Fi SSH.

The replay now checks the running viewport before sending gestures.
`gesture --from-state spotlight` allows an edge tap on a verified Spotlight
backdrop to be tested as a transition to Home. Capture screenshots and
presentation reports around each edge gesture. Software-injected touch
verifies the transformed coordinates and iOS gesture behavior. A physical
touch check verifies the actual digitizer's alignment.

## River UI replay over SSH

`tools/river-ui-replay.py` checks the installed SpringBoard library SHA,
stages and verifies its private helper, and replays a mid-screen pull into
Spotlight followed by a tap on the empty backdrop to return to Home. It uses a fresh
framebuffer trace to pick the latest full-canvas, single-layer IOSurface.
It saves a downsampled visual checkpoint and checks it against known Home
and Spotlight reference frames. A mismatch or timed-out observation stops
the flow and captures the kernel log, process list, userspace stacks and
PID-scoped kernel stackshots. The runner never restarts services or the phone.
A transport failure, an idle screen with no new presents, and a UI freeze
are distinct outcomes. Inspect the evidence before classifying a failure.

Build into a local work directory:

```sh
xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=16.0 \
  -Wall -Wextra -Werror phone-tools/river-ui-replay.c \
  -framework IOKit -framework CoreFoundation -framework IOSurface -lz \
  -o "$RIVER_REPLAY_WORK/river-ui-replay"
codesign -s - --entitlements phone-tools/river-ui-replay-ents.plist \
  "$RIVER_REPLAY_WORK/river-ui-replay"
codesign --verify "$RIVER_REPLAY_WORK/river-ui-replay"
```

Run from the repo with River awake and unlocked. Use trusted SSH and a new
private capture directory. Use the `observe` mode with no reference arguments
to collect new reference frames and verify their states visually. A quiet
screen may require capturing immediately after it changes. Save the exact
Home layout and Spotlight with the keyboard visible at a matching theme and
orientation. References and captures may contain private screen content.

```sh
python3 tools/river-ui-replay.py spotlight --runs 2 \
  --helper "$RIVER_REPLAY_WORK/river-ui-replay" \
  --identity /Users/matttyson/Developer/Codex/.device-ssh/id_ed25519 \
  --home-reference "$RIVER_REPLAY_WORK/home.pgm" \
  --spotlight-reference "$RIVER_REPLAY_WORK/spotlight.pgm" \
  --output "$RIVER_REPLAY_WORK/replay-01"
```

Use `--confirmed-home` only after a fresh physical Home observation. It covers
the case where idle Home produces no new frame. Use `capture` for read-only
diagnostics without reference images. Wi-Fi is the default trusted SSH
transport. Use `--host 192.168.7.2` when USB SSH is healthy.

For edge checks, use the `gesture` mode with `--points X Y X2 Y2 MS` and
`--expect home|spotlight`. The points are physical 1080×2270 panel pixels.
Equal endpoints produce a tap. A gesture starting within 48 pixels of an
edge carries the digitizer edge flag. Crop is the 0349 default. The separate
`--viewport fit` transform is for a candidate using the centered 1048×2270
fit. Selecting it in the runner does not change the phone's display mode.
An unchanged screen with the expected baseline does not prove a tap landed.
Use a visible state change or a calibration target for that check.

For physical-panel video, aim a Mac-connected camera at River and pass its
AVFoundation video index with `--camera INDEX`. List the inputs with
`ffmpeg -f avfoundation -list_devices true -i ""`. The runner records silent
H.264 to `panel.mp4` and writes host UTC gesture and camera markers to
`events.jsonl`. Use the camera to check clipping and physical touch alignment.
Frame comparisons inside the runner use logical compositor pixels and the
presentation trace describes attempts. Neither measures the physical panel.

### Bounded resampling after a zero-attempt gesture

For a specific stall follow-up, add `--stall-resample` to a bounded
Spotlight or gesture run. A gesture that finishes with zero presentation
attempts still stops replay. After the normal diagnostics, the runner
reads the process list again and captures one extra SpringBoard and
backboardd stackshot each, provided the corresponding PID is unchanged.
An idle preflight with no attempts or a trace showing attempts with no
scanout does not trigger the second sample. No additional gesture or
restart is sent. Compare the stackshot timestamps and unique task IDs
as well as thread IDs and wait owners.

On the saved 0358 failure, the primary display thread of backboardd
held a mutex needed by two workers and slept in `vm_object_destroy`
during the last-unmap vnode reclaim path. The exact kernel puts the
sleep in `vm_object_paging_wait`, whose condition combines in-progress
paging and activity. A repeated capture can show whether the same wait
chain is present later. It cannot identify the owner of either counter.

For the next controlled holder capture on the currently running boot,
use `--stall-system-stackshot` instead of `--stall-resample`. This takes
one system-wide KCData sample on the same zero-attempt gesture trigger,
before the usual targeted capture. Build and sign the updated helper;
the original helper only supports PID-scoped stackshots. The new helper
caps stackshot output at 4 MiB and the host allows 16 seconds for the
system sample. If it fails, the original diagnostics still run. Check
the display thread's wait event and owner links across all captured
tasks and symbolize contemporaneous pager, memdesc and River storage
paths. A shared wait event establishes a shared wait, not a reference
holder. The capture may leave a dormant long-lived I/O wire
unattributed. This experiment requires no new boot image.

For the cross-port vnode pressure check, build the updated replay helper
and add `--vnode-pressure` to the controlled run. It saves
`baseline-vnode-pressure.txt` before replay and `stall-vnode-pressure.txt`
after a zero-attempt gesture. With `--stall-system-stackshot`, the
system stackshot comes first. The optional counter reads have a
four-second host timeout. An unavailable counter leaves the normal
stackshot and kernel diagnostics in place. Compare active, free and
deallocable counts with the desired and actual maximum. A count near
the desired target alone does not establish saturation.

## Wallpaper lifecycle capture

For an authorized diagnostic slot, stage the signed `oslog` helper at a
separate path over trusted USB and run `oslog -w -t 420` as soon as SSH
responds. Keep the original helper available. Save the boot acceptance and
SSH capture times on the host, the bounded stream and stderr, and the
kernel ring. Allow for setup and use a host timeout. Record the period
before SSH as uncovered. Let the wallpaper window finish before the
Spotlight replay when comparing transition timing.

The focused mode retains wallpaper framework and RunningBoard client
messages from PosterBoard and SpringBoard, plus wallpaper-related
SpringBoard log formats. It filters before composing unrelated messages.
It emits event `CT` ticks when available, reader receipt `RX` ticks and the
event's full `UTC` epoch time. The 0367 live stream provided wall stamps
and left all event continuous ticks unset. The reader prints `CT=-` in
that case. For either continuous clock, use two ticks from the same
field and boot and the activation timebase. Elapsed milliseconds are
`(last - first) * numer / denom / 1_000_000`. Receipt intervals include
delivery and batching delay. Wall intervals require a stable clock
segment.
The `active` line appears after stream activation returns. Use it for the
unlock cue when River is still locked. The activation and deadline lines
describe capture coverage. A missing
deadline, a failed SSH command or an invalidated stream leaves a partial
window. Device wall times remain for reading the log and can jump.
Keep host times, kernel uptime and continuous ticks in their own clocks.

The offline launchd overlay supports starting without an SSH upload.
Use the existing RiverFiles repack workflow to carry the signed helper
as `/usr/local/bin/river-wallpaper-log` and the generated configuration
as `/System/Library/xpc/launchd.plist`. Both files are available with
the original plist in the private `work/wallpaper-early` directory for
the fit baseline. Arm this one-shot job with the exact `rwt=1` boot
argument. It fits the known 599-byte arguments at 605 bytes. The reader
exits before opening a file when the flag is absent.

The launch job runs `-b -w -t 420` and saves a mode-0600
`/private/var/tmp/river-wallpaper-boot.*` file. It retains classified
markers, skips repeated queue status rows, and caps the file at 1,024
event records with bounded message lengths. Pull the completed file
later over trusted USB. Validate the activation and deadline markers
on hardware. Startup timing depends on when diagnosticd supplies
the stream. RiverFiles writes the launchd plist persistently. Verify
that any authorized return image carries the original plist and
check restoration after that return.

The local iOS 16 binaries show two different callers of
`acquirePrewarmRuntimeAssertionForReason:target:invalidationHandler:`.
The snapshot manager checks queue suspension before requesting its
`Snapshotter is snapshotting` assertion. After a successful acquisition
it kicks off the next snapshot operation. Separately, the changed
descriptor reload completion can request a `Push To Proactive` assertion
and enqueue a new gallery update when the push completes. The gallery
configuration has its own observer callback.

The active configuration observer goes through PosterBoard's XPC service
glue and publishes selected and active Lock and Home paths through the
wallpaper publisher. In SpringBoard, `SBWallpaperController` registers
for `PRSServiceDidUpdateActivePosterConfigurationNotification`. Its
`_activePostersDidChange:` handler extracts the Lock and Home configurations,
and `_updateForLockScreenPosterConfiguration:homeScreenPosterConfiguration:`
calls into PaperBoardUI to apply the configuration. That code can update
the remote view or the provider image and signal that the variant changed.

Record the snapshot assertion separately from the Proactive assertion.
The `active-home-notice` marker requires SpringBoard's active
configuration notification with the Home configuration key present.
`active-config-notice` preserves the same notification when the Home
key is absent or redacted. A separate `associated-home-notice` identifies
the associated-configuration notification. Gallery markers and generic
PaperBoardUI snapshot updates have distinct labels.
Compare those markers with visible Home wallpaper when a panel observation
is available. A gallery update alone supplies no active-config timestamp.
Without an active-config marker, record the capture gap or missing marker
before assigning a delay to SpringBoard.

### Process-filtered boot reader

The original boot reader requested all processes. In the local iOS 16
LoggingSupport, live activation sends `all_procs` and optionally a
`stream_filter` to diagnosticd. The latter is built by
`setFilterPredicate:`. The filter compiler supports exact `process`
comparisons. The receiver fills an Objective-C event proxy from each
delivered XPC dictionary before it checks the local predicate or invokes
the client callback. The old client then resolved the process path and
composed messages from selected senders before dropping most of them.
The 152.14 CPU seconds were for the reader process and cover all of that
work. The run recorded neither incoming counts nor profile samples, so
it cannot apportion device CPU between dispatch, decoding and filtering.

The new candidate requests only SpringBoard and PosterBoard at stream
activation. The boot reader exits if that API is missing or explicitly
disabled. It checks exact, known PosterBoard noise formats before
composing them and preserves the content-based fallback if the format
is missing. It logs counts for callbacks, composed messages and retained
records, and reader process CPU time. The callback count is measured
after LoggingSupport's own predicate check. It cannot independently
reveal how many events diagnosticd sent.

The capture checks a continuous deadline once per second and samples the
reader's user-plus-system CPU time on the same watchdog. It ends with a
partial marker at the first check at or above 30 CPU seconds, or on
emitting 1,024 records. Each boot message is capped at 960 bytes.
Requested duration is at most 600 seconds, with 420 seconds in the
prepared launch configuration. Timer checks can be delayed by scheduling
or suspend. Daemon CPU is outside the reader's limit. A capped run can
end before a Home notice. Device-side filter behavior and CPU savings
require hardware validation.

Keep physical first-visible timing tied to recorded panel frames or a
compositor measurement that identifies the correct content and ties it
to scanout. The active Home notice, variant snapshot and reader receipt
times characterize earlier stages.

## Matched measurements in fit mode

Start with one measured 0358 baseline boot and one measured candidate boot.
Return to 0358 afterward and film that rollback boot if practical. One
matched pair gives a first comparison; a second pair tests repeatability.

Use 0358 as the baseline, with RGB fit, the same wallpaper, portrait
orientation, and the same locked startup state. Record the physical panel
continuously for each temporary boot at the same camera angle and frame
rate. Keep the Motorola bootloader screen in the recording. Measure from
the last video frame showing that screen to the first frame on which the
actual iOS wallpaper is recognizable. Retain both frame timestamps and
the host log of the verified temporary boot command. Use recorded video
timestamps, including any camera gaps. Measure all images this way.
First SSH, wallpaper process startup, and a framebuffer attempt have
different meanings from wallpaper visibility.

Once the phone is responsive on Home, use the same verified Home and
Spotlight reference images and the same trusted SSH transport for both boot
images. Use `spotlight --viewport fit --runs 3 --edge-checks` to run three center
cycles followed by edge replays at x=40 and x=1039. For each side, swipe down
from y=635 to y=1450 over 320 ms, then tap the Spotlight backdrop at
y=990 for 50 ms. Record the physical screen for both boot images. Check the
clock against the notch, the top and bottom edges, and physical touch near
both sides under the same conditions. Use replay separately to verify that
the coordinate mapping triggers the expected app transitions.

An optional signed arm64 `river-fb-trace` built against the applied XNU
`iokit/Kernel/arm` headers can be passed as `--trace-helper`. It also
reads the original metadata from baseline kernels. Replay writes attempt
counts and inter-attempt gaps per checkpoint. On the fitted timing kernel
it also records successful scanout submissions and their gaps. Submission
means programming the display controller for the next hardware refresh.
Use panel video for visible changes, repeated frames, pauses and timing
comparisons against 0358. Compare matched transition windows and record
reference misses separately from SSH or trace failures. Quiet periods at a
settled screen are expected and do not establish a pause.

If a replay stalls or fails, retain the replay diagnostics before asking
for a restart. Check the kernel ring, process state, userspace stacks and
PID-scoped stackshots for both SpringBoard and backboardd. Keep raw
recordings, traces and screenshots out of Git.

## Current checkpoint: image 0345, November 19

The user confirms Spotlight, the settled home-screen Search pill and folders
look good on 0345. The capsule-clipping change is visually validated. The
switcher source cache passes its host model; an animation or FPS improvement
has not been established. Other icons still appeared late on 0344.

No more audio testing tonight, at the user's request. Image 0345 has not had
its once-only audio setup/enable; the latest clear/quicker playback and working
navigation confirmation is from 0344. No microphone retest is needed solely
for these UI changes. Commit and push this checkpoint before further changes.

## 0342 device result and folder repair

The user reports noticeably less audio delay, clear recording/playback, and
working navigation. The latest backend sample reached codec readiness at
0.620 seconds and first DMA publication at 0.769 seconds after first non-silent
PCM. Earlier 0341 samples were 1.354 and 5.226 seconds to DMA publication. These
are observations of app use, not a controlled acoustic latency benchmark.
Four playback sessions accepted/completed 963584 frames. Microphone input
completed 264 READs and delivered 521216 real frames, with zero invalid,
backwards or gapped timestamps. Cleanup passed. The normal service stays on.

The user confirms Spotlight's search field now looks right. Both closed and
open folders became transparent after removing their fallback surfaces. That
was a regression. The repair restores the closed icon's known bitmap plate and
paints one expanded folder background layer, preserving native opacity,
visibility and any positive native corner radius. It keeps FloatyFolder's
arbitrary children unpainted, avoiding the older multiple-background workaround.
The actual hook passed a small Objective-C geometry model test and an iOS build;
visual correctness still needs the next boot. Search restoration is retained.

A cued one-shot geometry trace captured 16 rounds. The sampled main icon views
were not marked hidden or zero-alpha, but the exact moment of their late
appearance and the compositor state were not established. This does not prove
an animation cause or justify forcing icon visibility. The default-off next
trace has a longer bounded window and presentation-frame/corner metadata.
The black status-bar strip remains unresolved.

## 0341 observations and 0342 candidate

The user confirmed Spotlight blur works on image 0341. App-closing animation
was unchanged. Direct captures of compositor surfaces 2/4 show a black 132-pixel
status-bar strip and overlapping rounded shapes in Spotlight's search field.
The user also reported two corner radii during folder transitions. Spotlight's
process does not load the SpringBoard compatibility library, so its static field
and top strip cannot be attributed exclusively to that library.

Audio remained delayed; navigation continued to work. Six playback sessions
accepted/completed 2497536 frames; microphone input delivered 381952 frames with
zero timestamp gaps. Cleanup passed and the normal service remains enabled.
Backend timing from first non-silent PCM to first DMA submission was 1.354 s in
one sample and 5.226 s in an earlier sample. Coordinator ownership took tens of
microseconds; most delay occurred before codec readiness. These are backend
measurements, not UI-to-speaker or acoustic measurements.

Kernel patch 0341 addresses a source-level cause of avoidable scheduling:
`delay(5)` on every software-SPI edge can block the thread when the CPU's idle
latency is unknown. A codec-local absolute-time loop now retains the same
five-microsecond minimum edge dwell without scheduler sleep. It leaves global
kernel delays, interrupt/preemption state, PLL settling, amplifier leases,
register readback and cleanup unchanged. [Cirrus DS1085F2, table 3-20](https://statics.cirrus.com/pubs/proDatasheet/CS47L35_F2.pdf)
provides the SPI timing limits; retaining five microseconds does not raise the
software bus's existing maximum clock rate. Actual-source host tests cover
64 ordered mode-0 edges, identity decoding, invalid-register refusal and
stretched/preempted edges. Native build passed; device latency benefit remains
unverified.

Image 0342 combines that kernel with removal of fixed bitmap Search-pill and
folder plates in favor of native animated shapes. A bounded, default-off,
geometry-only trace can observe SpringBoard model/presentation opacity and
animation counts during app closure. It reads no text or image contents. The
static Spotlight field, black status-bar strip and app-closing cause remain
pending; this batch does not claim to fix all three. The verified 0341 candidate
image carries both its UI library and prior kernel and can restore that known
responsive state. Earlier images that omit the UI library cannot restore it.

## 0340 validation and next combined batch

The user confirmed clear Voice Memos playback and working home navigation and
keyboard after recording on image 0340, without a system UI restart. Microphone
input delivered 770048 frames with 385 exact READ completions and zero timestamp
gaps, invalid values or backwards values. Two playback sessions accepted and
completed 710656 frames; route/clock/pin cleanup passed. The service remains on.
Camera discovery returned normally in five later processes (0.61–0.76 seconds),
including after the app test; the initial five-second timeout remains unresolved.

The next requested batch targets fully transparent Spotlight, icons appearing
late after the app-closing animation, and about one second of delay for both UI
sounds and app playback. SpringBoard loads `/usr/local/lib/libcgprobe.dylib`.
Its original SHA256 is
`a8bd7ef11fc4d53423888c8914772973b35f4fbdc39d8e71fb70586af9f28b69`.
The library is backed up locally. Source includes explicit search/feather-blur
hiding and permanent overrides of rasterization/material snapshot state.
The candidate restores native search materials and those transition choices;
actual blur appearance and animation behavior require the combined boot test.
Unused image/glyph hooks remain uninstalled.

Kernel patch 0340 lowers the normal output startup threshold from 4096 frames
(85 ms at 48 kHz) to 1024 (21 ms). This removes up to 64 ms of buffer waiting;
it does not by itself explain or promise to eliminate a one-second delay.
Stage timestamps cover first non-silent PCM acceptance, coordinator ownership,
route entry, codec readiness, output enable and first DMA publication. They are
backend timings, not a microphone measurement of speaker latency or UI-to-sound
latency. Hardware settling checks, silence preroll, mute lease, ownership and
cleanup are preserved. Native kernel and UI library builds passed. Actual-source
coordinator/race, queue/volume/rearm and microphone pipeline regressions passed.

Image revision 0341 combines those changes, retaining renderer p0340 and the
camera-service configuration from image 0340. It carries the candidate UI library
at its existing load path. A separate UI rollback image must carry the verified
original library before candidate deployment: prior images do not carry this UI
library and therefore do not restore it by themselves. The UI rollback image
retains the new kernel; after it restores the library, prior images can again be
used for a full kernel fallback. No current library is overwritten during host
preparation. Boot images remain temporary; carried files persist on root as in
the established helper workflow.

The first screenshot helper selected a stale Settings surface. The display-default
surface helper returned a black unused surface. Neither capture verifies the
current Spotlight appearance. Keep the user's report as the visual baseline;
do not label those captures as a valid live screen.

## 0339 device results and follow-up

The fresh 0339 boot passed home/navigation/keyboard checks. During the cued
Settings scrolling sample, three complete renderer windows reported 33.5,
30.1 and 29.3 flushes/s; corresponding GPU-copy windows recorded zero drops.
These are throughput proxies. The user felt scrolling was about the same;
there is no healthy previous-build control establishing an improvement.
Background `aggregated` used 76% of one core during the 45-second CPU sample;
its sampled active stack includes PowerlogCore and SQLite. One stack does not
establish the cause of that sustained work. No daemon policy was changed.

Normal Voice Memos counting was clear, confirmed by the user. Microphone input
delivered 645120 real frames (13.44 s), with 324 exact DSP completions and zero
timestamp gaps/invalid/backwards values. Playback accepted and completed
543744 frames with zero queue drops/overflows/underruns. Cleanup passed.
The normal audio service remains enabled.

Afterward navigation/keyboard stalled again. SpringBoard's main thread was in
the same synchronous camera-discovery path. A single UI-only restart restored
navigation, confirmed by the user. The earlier scrolling sample precedes this
stall; subsequent unmarked samples cannot be treated as healthy measurements.

An isolated, five-second-bounded video-device discovery probe also timed out.
Bootstrap lookup found `com.apple.coremedia.capturesource` advertised, while
all three installed MediaToolbox recorder configurations have
`StartRecorderServer=false`. This supports a targeted availability experiment;
the exact causal endpoint still needs the changed-image test.

The follow-up candidate removes only that media-job service advertisement.
It leaves all audio services, all other jobs, the disabled recorder setting,
kernel 0339 and the working audio implementation intact. The repacker rejects
any unrelated launchd edit. Booting a prior verified image restores the original
configuration. First run the bounded discovery probe and verify it returns
promptly, then repeat normal Voice Memos and navigation in that same boot.

The follow-up renderer also labels detailed GL timing as unavailable when
profiling is off. The 0339 logger's zero GL timings and implied CoreAnimation
partition must not be interpreted as measurements. Coarse counters remain valid.

Patch 0339 has passed its native kernel build. Its paired Mesa renderer has
also built for iOS arm64. Hardware performance validation is pending. Preserve
the verified 0338 image and its original renderer as the fallback.

## What the stalled session showed

SpringBoard's main thread was waiting synchronously for camera discovery
through AVFoundation, CMCapture and CoreMedia. A single SpringBoard restart
restored navigation and the keyboard, confirmed by the user. This distinguishes
that UI stall from low rendering throughput; the specific unavailable endpoint
and a permanent fix remain unverified. Audio and backboardd were not restarted.

A roughly 24-second diagnostic sample also found substantial background CPU:
aggregated 67%, coreduetd 47%, biomed 39%, where 100% means one core. These
samples came from the degraded session. They establish investigation targets,
not normal idle costs, a proven cause, or an FPS baseline. No background service
was disabled or given a CPU limit.

## Changes combined in 0339

- Schedule framebuffer callbacks against fixed deadlines. Previously the next
  16.667 ms delay began after presentation work, extending each interval.
  Skip expired deadlines rather than scheduling catch-up bursts. Retain existing
  presentation, GPU fences and pending/show/retire surface ownership. Expose
  callback/skipped/max-lateness counters; `riverframeclock=0` restores the old
  timer behavior.
- Wake the normal audio coordinator on producer requests instead of polling
  every 2 ms while idle. Register the wait before rechecking the wake generation
  to prevent missed requests. Keep short-tail drain deadlines, active DSP
  behavior, mute lease and cleanup unchanged.
- Avoid diagnostic-only GL state queries when tracing is off. Make generated
  per-call timing and atomic accounting opt-in with `SWEETGL_PROFILE=1`.
  Keep coarse renderer timing and all real drawing/synchronization operations.

Tests execute the actual deadline helper, coordinator, queue, clear body and
generated dispatch wrappers. They cover work-induced timer drift, late/long
pauses, wake registration races, playback/capture alternation, stop/fault
handling, retained audio frames, trace gates, return values and profiling
on/off. Tests and successful builds do not establish a device FPS improvement.

## Reference projects and limits

[ios-sailfish](https://github.com/joranv1/ios-sailfish) reports CPU-bound rendering
and investigates presentation overhead. Its lower logical resolution and A530
hardware differ from River's iPhone X geometry and A506. Its clock settings and
rendering rates cannot be treated as River measurements.

[Apollo's frame-scheduling change](https://github.com/aTechGeekDev/ios-apollo/blob/1f75f381e31da96de537653fbac2252d2eb80418/xnu/patches/0148-apollo-fb-vsync-schedule-ddr-top.patch)
uses fixed deadlines and a separate presentation worker. River's first batch
adopts the smaller deadline change while preserving its established surface
ownership. Moving presentation to another worker remains a separate change
requiring ownership, display-power and queue validation.

[Apollo's CPU policy](https://github.com/aTechGeekDev/ios-apollo/blob/1f75f381e31da96de537653fbac2252d2eb80418/xnu/patches/0160-apollo-cpu-budget-touch-boost.patch)
is a useful reference for budgeting persistently hot background work. River
needs fresh healthy CPU samples and foreground/audio exemptions before adapting
such a policy. Broad process blocking and another platform's clock registers
are not included. [Apollo's Metal work](https://github.com/aTechGeekDev/ios-apollo/blob/1f75f381e31da96de537653fbac2252d2eb80418/userland/metal/SWEET.md)
targets A6xx and does not provide a ready A506 acceleration path.

## Fresh-boot validation

First verify home navigation, switching apps and keyboard entry. Treat a UI
stall as invalid context for scrolling measurements and capture its stacks
before recovery. After healthy startup settles, collect separate idle and
active CPU samples. Use consistent Home page swipes and Settings scrolling,
with phase boundaries recorded by the host. Read the existing renderer and
GPU-present logs along with deadline counters. Renderer flushes and GPU
presents are throughput proxies, not unique panel frames or frame-time
percentiles; exclude idle windows from scrolling comparisons.

Initialize the normal audio service once on the fresh boot, preserving its
existing muted setup. Check a normal app recording/replay and subsequent UI
navigation without manual per-app route changes. Preserve all safety leases.
Only compare against a fresh healthy reference running the previous image.
Report observed rates and responsiveness separately from build/test results.


### Next candidate: image 0344 (kernel patch 0342)

Image 0343 is user-confirmed responsive with restored folders and Spotlight
search shapes, clear playback and reduced audio startup delay. The closing
animation and Spotlight status-bar strip remain unresolved. The 64-round
SpringBoard geometry trace did not establish a cause: icon alpha stayed positive,
but some ancestors were not included. It is not an FPS benchmark.

Kernel 0342 caches the physical-page list for each immutable, prepared surface
backing instead of allocating and walking it on every GPU presentation. The list
is borrowed only while the caller retains the surface, and freed before backing
release. Unexpected backing replacement is refused. Existing render fences,
blit-failure frame drops, scanout pins and pending/show/retire holds are unchanged.
Counters report cumulative page-list hits/builds alongside existing GPU stats.
This removes repeated work; actual FPS benefit still requires device measurement.

An optional root-only composition trace records timestamps, swap IDs, layer masks,
surface IDs and rectangles for present attempts. No pixels or app text are read.
It is off by default, retains 256 records, and self-stops after 30 seconds or
1200 attempts. `river-fb-trace --start`, `--stop`, then `--read` controls it.
Readout requires a frozen trace, uses inline chunks smaller than 4 KiB, and
returns chronological records. It does not count unique displayed frames.
Build the helper with the patch's `iokit/Kernel/arm` include directory. Tests:
`tools/test-river-surface-page-cache.py`, `tools/test-river-composition-trace.py`.

The candidate preserves the verified 0343 UI, audio, renderer and camera-service
configuration. No forced icon visibility, speculative blending or clock changes
are included. Runtime animation improvement remains unverified.


### Image 0344 runtime results and next UI candidate 0345

On 0344 the user confirms clear, quicker playback and working navigation/keyboard.
One normal playback session accepted and completed 336896 frames; cleanup restored
codec clocks/pins and muted output. Backend first-DMA timing was 773261 us, not a
UI-to-acoustic measurement. The page cache reported 17773 hits/two builds with no
GPU presentation drops or GPU-surface CPU copies in the sampled reporting periods.
There is no controlled FPS improvement claim.

The cued composition trace captured 139 present attempts over 8.466 seconds; every
record used mask 1, alternating full-screen surfaces 2 and 4. Thus the sampled
late-icon animation does not involve the kernel combining multiple enabled layers.
It does not identify why the rendered canvas omits icons. The trace is stopped.
A following 20.27-second CPU sample showed no recurrence of the earlier busy
coreduetd/biomed condition; no service cap or disable was applied.

A settled home-screen capture confirms a square Search background, despite the
native material reporting a 15-point radius. Candidate 0345 clips the existing
Search pill and its underlying page-control content to a capsule whose radius
follows layout height. It adds no painted overlay and preserves visibility and
opacity. The Spotlight field and folder repair are retained. Device validation
is pending; the exact material/clipping failure is not established.

The same UI batch avoids rescanning every window for the switcher wallpaper on
each layout. It retains the source image view on the switcher root, observes new
images on that view, and rescans when the source detaches or loses its image.
The actual-source model test covers 600 layouts/one scan, changed images, bounds
changes, detach/replacement and empty-source recovery. Expanded default-off
geometry diagnostics include home/folder/scroll ancestors and masks-to-bounds.
No app-closing animation improvement is claimed before testing.
