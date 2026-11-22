# River video playback test

The test serves one silent, four-second H.264 Constrained Baseline Level 3.0
clip at 320×180, 24 fps, and 96 frames. The source is FFmpeg's generated
`testsrc2` pattern. The native Safari page uses the MP4. The software page uses
the same compressed NAL units with Annex B framing. FFmpeg only encodes the
fixture once, then remuxes it without decoding or re-encoding video.

## Build and run

Use the local workspace for the checkout and for all generated files.
Prepare a checkout of [h264bsd](https://github.com/oneam/h264bsd) containing
commit `42bcb5d753ad86d84903354bf3c68423c28adb7b`. The preparation script
reads the WASM module, wrapper and license from that exact commit.
FFmpeg with libx264, Node and the iPhoneOS SDK are required.

```sh
tools/river-video/prepare.sh /path/to/local/h264bsd /path/to/new/test-directory
node /path/to/test-directory/test-software.cjs
node /path/to/test-directory/server.js
```

The server binds to River's USB link at `192.168.7.1:8765` and handles the
byte ranges Safari requests for an MP4. Set `RIVER_VIDEO_BIND=127.0.0.1` for
a host-only run or `RIVER_VIDEO_PORT` to change the port.

After obtaining the shared-device reservation, use Safari to open
`http://192.168.7.1:8765/` for the stock playback path or
`http://192.168.7.1:8765/software.html` for the verified software path. The
native page also links to software playback. Each software run creates a new
decoder state, presents 96 frames in a 2D canvas, and releases the decoder.
The page plays four runs and then holds the final frame. The HTTP status
messages include sampled decoded pixel hashes. To verify visible output,
compare at least two readbacks of the active full-screen compositor surfaces.

## Signed decoder probes

`prepare.sh` builds and verifies the signatures of two iOS arm64 tools.
Install them and the generated MP4 to unique temporary paths using the
existing trusted River transport. Give the synthetic MP4 a `.mp4` suffix
and a mode readable by the system media service. Verify transferred hashes.
Run the decoder as `river-video-decode FILE default bgra` for the least
disruptive known native reproduction. The first few callback errors are
printed alongside input, output and distinct pixel counts.
`river-video-pixel` checks basic local and IOSurface-backed CoreVideo buffer
creation. Native/automatic YUV decode attempts on 0358 hit an additional VM
guard during VideoToolbox cleanup. Preserve kernel diagnostics before retrying
those modes. Native Safari reproduction can restart the media daemon.

The software path is scoped to this test fixture. Native Safari MP4 playback
and system-wide VideoToolbox compatibility remain open. The test does not
modify the boot image, firmware, audio coordinator or display code.

The optional `libriver-video-cv-trace.dylib` traces at most 64 public
CoreVideo allocation calls. Apply it only to the standalone decoder
process by setting `DYLD_INSERT_LIBRARIES` for that invocation. It
forwards all calls and reports status, dimensions, format, plane count
and IOSurface presence on stderr. A host smoke test observed success
and failure statuses without changing the returned values. Calls that
bypass these public bindings will be absent from the trace. If no
allocation lines appear, record that result as inconclusive.

The local decoder mode uses the verified iOS 16.7 export
VTDecompressionSessionCreateWithOptions with AllowClientProcessDecode=true.
Symbol availability is checked before the call. This lets the standalone
probe's CoreVideo interposer observe allocations inside its decoder process.
On the Mac host, local BGRA and NV12 runs each decoded 96 changing frames,
and the local NV12 trace recorded a successful IOSurface-backed allocation.
The direct local-session path subsequently passed on River, and the UIKit
app displayed changing native clip pixels on restored0358.

The decoder probe now starts a fixed ten-second diagnostic deadline before
opening the asset. If it stalls, a worker enumerates only mach_task_self(),
records registers for at most 16 threads, and follows at most 12 frame links
per thread within a 1 MiB stack window. It reads frame links and return PCs.
A process-local SIGALRM forces exit 124 at twelve seconds even if writing
stderr blocks. Ordinary completion exits with the existing decode result.
No other process is inspected or suspended. Run test-deadline.py on the Mac
to verify own-process capture and the blocked-output hard deadline.

The progress sampler now records own-task snapshots at 2, 5 and 10 seconds,
including cumulative user/system CPU time and Mach run state for each thread.
Increasing CPU time establishes CPU consumption between samples. Repeated
return PCs help identify repeated call paths. Stable CPU time with a waiting
run state supports a wait diagnosis. These observations alone cannot prove
forward progress through the bitstream or an infinite loop. The hard process
exit remains twelve seconds. The host test exercises both a busy loop and a
waiting thread and checks that the reported CPU times distinguish them.

The elementary probe reads a pre-extracted fixture directly, without creating
an AVAssetReader. extract-fixture.py copies the compressed SPS, PPS and
access units from the MP4 into a small local packet file. It preserves NAL
bytes and writes the fixed 24 fps timing used by these fixtures. prepare.sh
also builds the signed river-video-elementary tool and clip.h264pack.
Run river-video-elementary FILE.h264pack. Reader completion, session-create
start/return, first-decode start/return and final decode timing are logged.
Setup has a 20-second diagnostic budget and 22-second hard exit. Session
creation success starts a separate 10-second decode budget and 12-second
hard exit. The maximum combined hard-exit budget is 34 seconds. Use a
40-second host cap so the probe can emit its own evidence before cleanup.
The own-task sampler remains bounded as described above.

Host compact-fixture verification produced 24 distinct BGRA outputs. The
first hash matched the AVAssetReader path, 2f282f3d8152fed0. The final compact run took about
0.130 seconds for setup, 0.019 seconds for first decode and 0.066 seconds for
full decoding. The original 96-frame clip also decoded fully with matching
sampled pixel hashes on the Mac. These times describe that host run. test-phases.py
checks independent setup/decode deadlines and blocked-output termination.
The elementary probe subsequently decoded all24 frames on0362. The UIKit
integration subsequently displayed moving clip frames on restored0358.

## Native UIKit playback app

Build the normal app with build-app.sh PACKET_FIXTURE NEW_BUILD_DIRECTORY.
It creates an ad-hoc signed RiverVideo.app and a top-level RiverVideo.tar
compatible with the existing appinstall helper. Bundle identifier is
org.codex.river.video. Installation and launch require a coordinated phone
slot. An existing app at that path must be inspected before replacement.

The app shares the packet reader with the verified elementary probe and
uses the same local VideoToolbox option. Decoded BGRA bytes are copied into
owned frame objects and converted to CGImages for a UIImageView. Playback
runs on CADisplayLink and supports Pause and Replay. A foreground launch
autoplays four passes and holds the final frame. Backgrounding pauses it.
The clip is silent. Logs contain decode counts, first-frame hash, hardware
query results and display submissions in the app's temporary RiverVideo.log.
Display-submission logs need compositor readback or physical observation
for visible-output verification.

The UI reports a decode timeout after 35 seconds and stops accepting late
results. One worker owns that decode attempt. If a native call remains
blocked, a coordinated test must terminate the app and preserve its logs.
The CLI probe's process-kill deadline is not applied to the UIKit app.

The exact shared Frames.m implementation passed a real Mac decode test with
all 24 changing frames, valid 320×180 CGImages, and matching reference pixel
hashes. test-app-frames.m exports first and last images for visual review.
The signed iOS bundle build and signature verification passed. UIKit registration, layout and changing clip pixels were subsequently
verified on restored0358 using the same signed app and compact fixture.

The concurrent capture runner starts river-video-sampler first, waits for a
valid compositor sample, then issues exactly one LaunchServices request in
a separate process. A reader continuously drains the capture output while
the launch call waits. The sampler alternates the observed full-screen
surfaces 2 and 4, hashes the app's video region, and exports a downsampled
full image every fourth read. Sampling lasts at most 15 seconds, with an
18-second process hard exit. Its initial samples can contain Home content;
keep raw output private and select app-only results for delivery.

The host dry run uses first/last images from the exact shared app decoder.
It starts sampling before a simulated launch, waits six seconds for the
launch reply, and checks that both distinct decoded frames were captured
during that wait. Run test-concurrent-capture.py FIRST_IMAGE LAST_IMAGE.
This verifies orchestration and discrimination. River sampling subsequently captured three distinct clip images while the
app displayed Playing, correlated with its decode and display logs.

The read-only river-video-boot-check helper queries kern.boottime and reads
the retained kernel buffer locally. It emits the boot timeval and the last
bounded RIVER BT stage line containing local_fstate, the lifecycle field
introduced by 0362. Missing markers or failed sysctl/proc reads fail the
check. This keeps fresh baseline output small. Full kernel logs remain
appropriate failure evidence when transport permits.

The host test build RIVER_VIDEO_BOOT_CHECK_TEST verifies formatting with a
synthetic timeval and checks current, older and truncated markers. Supplying
a retained kernel file also tests the exact parser against real 0362 data.
The retained logs did not contain a kern.boottime value, so its historical
value cannot be validated offline. The live helper must obtain it freshly.

## Stock playback boundary comparison

The elementary probe accepts an optional local or default route. The
omitted argument preserves its verified local behavior. The default route
calls public VTDecompressionSessionCreate with the same pre-extracted NALs,
format description, BGRA request, callbacks and deadlines. It logs caller
UID to retain app-versus-shell context. The public API may select a remote
service on River; the prior native failure trace did so. The Mac chooses
its own available decoder and is a host-validity check for the comparison.

Run test-route-compare.py MAC_BINARY FIXTURE to verify both real decode
paths and their sampled output hashes. Both passed the original96-frame
fixture on the Mac. River comparison remains pending. Default failing
while local passes would narrow the failure to route-specific setup,
decode or output transport, without implicating the MP4 demuxer. Both
passing would move the next test toward AVFoundation/stock-player format
and rendering behavior. A timeout must be interpreted using its phase.

The separate river-video-surface-roundtrip probe creates IOSurface-backed
BGRA and NV12 buffers, writes a known pattern, exports a Mach port, releases
the producer, imports the surface and reconstructs a CoreVideo buffer.
It checks dimensions and visible pixels with a10-second diagnostic deadline
and12-second hard exit. Both formats passed on the Mac. This is a
same-process port lifetime/reconstruction check. It does not validate
cross-process messaging. A River failure would identify an independent
surface boundary to repair before changing stock app behavior.


Patch 0367 corrects the IOSurface lock-result plane row-stride field from
plane offset 0x08 to 0x10, matching the iOS 16.7 getter. The actual serializer
regression reproduces the original zero-stride value and checks corrected
2/3/20-plane layouts with unchanged nonplanar output. The 0365 on-device
roundtrip independently failed NV12 reconstruction while BGRA passed.
The native 0367 kernel and temporary image built successfully with the
0358 payload blobs and command line preserved exactly. Device verification
of this correction and stock Safari playback is pending.

## Isolate phone HTTP reachability from Safari startup

0367 passed NV12 reconstruction and public-default native decoding of the
original96-frame fixture. The first Safari follow-up remained black and made
no HTTP request during its bounded capture. Verify page reachability before
counting another playback attempt.

`phone-tools/river-video-http-check.c` performs one plain HTTP GET to an IPv4
host and requires status200, exact body length and SHA-256. It uses a single
10-second connect/send/receive budget with a12-second process hard exit.
It accepts at most64KiB of body and16KiB of headers. It does not run Safari,
JavaScript or media. Build for iOS16 arm64 with CommonCrypto from the SDK,
then ad-hoc sign and verify with codesign. The same source builds on macOS.

`reachability-server.js HOST PORT NEW_DIRECTORY` serves a nonce-specific
HTML diagnostic page, records its exact bytes/hash in a manifest, and logs a
separate JavaScript DOM beacon. It contains no media endpoint or video element.
It closes after60seconds and should also be stopped by its owning runner.
Use the host address selected by the route to the trusted Wi-Fi SSH address.
The command-line exact-page fetch proves reachability independently of Safari.
Only a later page request and nonce DOM beacon with a WebKit user agent prove
that Safari loaded and ran that page. An accepted openurl request alone does
not establish page loading or playback.

Host integration verification takes a compiled macOS fetcher and a local
scratch root. It checks exact real-server content, mismatched fingerprints,
missing media, separation of CLI fetch from the DOM beacon, and a stalled
response deadline.

```sh
python3 tools/river-video/test-reachability.py /absolute/path/to/macos-fetcher /local/scratch
```

The next device test requires a fresh coordinator slot and atomic reservation.
Check unchanged baseline services, healthy audio/Wi-Fi and unlocked Home.
Stage only the signed fetcher and existing Home-status helper at unique paths.
Fetch and verify the exact diagnostic page first. If it fails, stop before
launching Safari. If it passes, launch the same URL once and allow20seconds
from launch for a separate WebKit DOM beacon. Record frontmost status, close
the diagnostic browser, stop the owned server, remove staged files, recheck
baseline services and release. A failure or timeout is a diagnostic result,
not a media decode failure. This diagnostic never starts video playback.

The authorized0366 diagnostic subsequently passed exact native page fetch and
recorded a late Safari page request/DOM beacon, about21.3/22.6seconds after the
host launch-log creation. The20-second observation timed out, while final logs
showed successful Safari execution during health/cleanup. Preserve both facts.
For a future playback test, wait for a positive DOM gate within its separately
authorized startup budget before counting a playback attempt or starting the
short motion-capture interval. No video was served in the0366 diagnostic.

## Gated playback after Safari startup

`gated-playback-server.js HOST PORT NEW_DIRECTORY ORIGINAL_MP4` validates the
original MP4 fingerprint, serves a unique exact-page manifest and initially
blocks media access. Safari's page reports a separate DOM beacon and polls an
unarmed gate. It does not attach the media source until the host arms playback.
The host arm endpoint rejects requests before a WebKit DOM beacon. Once armed,
the page uses a standard muted inline looping HTMLVideoElement, reports media
status every500ms and pauses after12seconds. No alternate decoder is included.
The scoped server has a90-second lifetime plus explicit runner cleanup.

`capture-after-dom.py` allows a separate40-second first-launch budget. Once
the nonce WebKit DOM beacon arrives, it starts the existing compositor sampler,
requires a valid readback within8seconds, then arms playback. The sampler
retains its15-second work budget/18-second hard exit and the host waits at most
20seconds after arming. Startup latency cannot consume this capture window.
Missing DOM or capture readiness stops without arming playback. Launch and
capture subprocesses and their streams are closed in all outcomes; timing is
saved even on failure. Only the newly loaded exact page and media events count
for this run. Previous unrelated browser state does not satisfy the nonce gate.

Host integration tests use the real scoped server, exact-page fetcher and
subprocess runner with a simulated WebKit acknowledgment. They verify delayed
startup, independent capture timing, arm-after-readback ordering, original MP4
bytes/ranges, and no arm on missing DOM or capture readiness. These are host
scheduling tests and establish no Safari or hardware coverage themselves.

```sh
python3 tools/river-video/test-gated-playback.py /local/clip.mp4 /local/macos-fetcher /local/scratch
```

The private gated-safari-0367-slot.py is offline by default. Execution requires
a fresh coordinator slot and a matching successful guarded0367 boot record.
The guarded boot records candidate fingerprint and host send/accept timestamps;
the runner checks exact runtime boot arguments and matching boot-time window.
It also checks unlocked Home and baseline health, verifies the exact served
page natively before Safari launch, and cleans up only its server/test processes
and staged tools before checking health and releasing ownership. It must run
on0367 with its verified NV12 fix. The0366 reachability checkpoint is not a
substitute for that video boot. No phone action occurred during runner prep.

## Standalone AVAssetReader discriminator after the recurring Safari abort

The gated0367 test loaded the exact page and MP4, then returned media error3,
zero frames and a mediaserverd abort. Matching-cache symbolication shows an
exception-termination path on a dispatch queue, without the originating text.
The passed default elementary route remains an independent checkpoint.

Build a separate signed diagnostic with a directly linked own-process exception
recorder and the unchanged elementary control. Build products stay in a new local work directory.

```sh
sh tools/river-video/build-asset-diagnostic.sh host /local/new-host-build
sh tools/river-video/build-asset-diagnostic.sh ios /local/new-ios-build
python3 tools/river-video/test-asset-diagnostic.py /local/new-host-build /local/original.mp4 /local/original.h264pack /local/new-host-results
```

The host test needs access to the host media services. Restricted execution can
return AVFoundation cannot-decode/-12911 before testing the intended path.
The successful host run used the original fingerprint-verified synthetic files.
Each mode is a separate process:

| Mode | Boundary and evidence |
| --- | --- |
| compressed | AVAssetReader demux only. Compare96 access units and PTS to the passed elementary fixture. Match SPS/PPS separately; omit only parameter sets/AUD from packet comparison, as the extractor does. |
| vt-bgra | Pass the reader's original compressed CMSampleBuffers and format directly to public-default VideoToolbox, requesting BGRA. Compare packet bytes and changing outputs. |
| reader-bgra | AVAssetReader requests decoded BGRA, bypassing the diagnostic's explicit VT-session code. Record reader status, errors and decoded hashes. |
| reader-nv12 | AVAssetReader requests decoded NV12. Separate this from the BGRA path and the already-passed synthetic NV12 surface check. |

The tool accepts only the exact original MP4 and packet fixture fingerprints.
It records processing phase, caller UID, format/parameter comparison, bounded
format metadata, recursive NSError domain/code/description, sample counts,
PTS checks, output hashes, and cleanup phase. Empty reader marker samples are
skipped within a bounded loop. It uses the existing20/22-second setup and10/12-
second decode budgets, with a40-second host cap.

The recorder is directly linked into the diagnostic and explicitly installs
objc_setExceptionPreprocessor in that process. The entry point is checked at
runtime and present in the matching iOS16 cache. It records the first four
Objective-C throws, bounded name/reason and16 own-thread return addresses,
preserves any prior preprocessor's result, and returns the same exception to
the runtime. Main-path exceptions are caught and return65; an own-task uncaught
handler logs async exception information before normal termination. No library
insertion environment, service, Safari, launch configuration or preference is
modified. The recorder does not catch C++ throws or remote media exceptions.
A remote-service abort with no local throw remains inconclusive for its origin.

The initial River self-check caught/logged its synthetic exception but did not
load the former inserted recorder. It stopped before decoding, cleaned up and
released with unchanged baseline. The direct linked revision removes that
loader dependency. Its successful host tests do not establish River runtime
behavior; a fresh slot must first pass the caught-exception self-check.

Host tests passed all four96-frame modes, exact compressed-packet/PTS equality,
matching sampled BGRA hashes against the default elementary control, one traced
caught exception with exit65, one traced own-task async exception with SIGABRT,
and hard exit124 at22seconds when stderr cannot drain. The directly linked runtime revision passed these tests without any library
insertion environment.

The revised private asset-runtime-0367-slot.py is offline by default. A fresh coordinator slot
is required. It checks the matching0367 boot record/runtime identity, baseline
health and input/tool fingerprints. It first verifies a caught synthetic
exception in its own process, then the default elementary control. It runs the
four asset modes in the table's order, one at a time, stops after the first
failure, and checks health after every process. It never launches Safari or
injects a service. Cleanup removes only uniquely staged tools/fixtures and
releases ownership only after baseline checks; a service restart retains the
reservation for recovery. No device execution has occurred for the direct-recorder revision.

The directly linked revision subsequently passed on fresh0367. Its synthetic
own-process throw/catch check proved runtime recording. The elementary default
control and all four real asset modes completed96 samples with no errors.
Compressed packets/SPS/PPS/PTS matched; sampled BGRA hashes matched the control.
Decoded reader BGRA reported95 consecutive hash changes across96 images; NV12
reported96. No real-mode exception was observed and media-service PID stayed28.
Stock Safari's separately observed MediaError3 is still unresolved beyond these
tested local-file reader/decode paths. No Safari rerun occurred in the asset slot.

## AVPlayerItem local/HTTP discriminator, prepared offline

All four reader/decode paths passed on River while the separately gated Safari
run still failed with a media-service exception termination. The next probe
uses a normal AVPlayerItem/AVPlayer plus AVPlayerItemVideoOutput. It changes
only the asset source between the exact local MP4 and scoped HTTP delivery of
the same bytes. It leaves buffering policy defaults unchanged, mutes playback,
adds a BGRA IOSurface output, and polls it through a main run loop. It records
player/item status, time-control/wait reason, NSError chain, bounded item-error
log, actual end-of-playback notification, changing pixel hashes and cleanup.
The directly linked own-process exception recorder is the River-verified code.
No player layer, display app, browser or alternate codec is used.

```sh
sh tools/river-video/build-player-diagnostic.sh host /local/new-player-host
sh tools/river-video/build-player-diagnostic.sh ios /local/new-player-ios
python3 tools/river-video/test-player-diagnostic.py /local/new-player-host/river-video-player-diagnostic /local/original.mp4 /local/new-results
```

The helper accepts only the exact local fixture or a scoped HTTP URL at the
verified USB/LAN host address and port8772. The separate player-server.js checks
the original MP4 SHA before serving a nonce path, supports byte ranges and logs
requests. It exposes no unrelated file or page and stops after60seconds plus
explicit runner cleanup. A host-only loopback URL is accepted for integration
tests. New LAN addresses require deliberate helper/server configuration.

Startup has the existing20/22-second diagnostic/hard limits. Ready-to-play
starts a separate10/12-second playback budget. The helper normally reports a
structured failure at19seconds of startup or9seconds after readiness, allowing
bounded teardown; signal deadlines remain active if framework cleanup blocks.
The host cap is40seconds. Success requires readiness, the actual item-end
notification, current time at least3.9seconds, at least3 images and2 hash changes,
and no bad image. Output counts are observations, not a guaranteed capture of
every presented frame. These pixel readbacks do not establish on-screen motion.

Final host checks passed local and scoped HTTP paths with96 changing BGRA
outputs each and actual item-end notifications. HTTP byte-range content matched.
A404 returned a nested URL/OSStatus error, and a deliberately stalled source
stopped at about19seconds with a structured startup timeout. No device action.

The private player-0367-slot.py is offline by default. Proposed future slot on
verified0367 checks fresh boot provenance, baseline and staged fingerprints,
runs local playback once, and stops if it fails. Only after local success does
it serve and run the identical clip through HTTP once. It preserves bounded
failure evidence, stops on service restart, cleans only its files/server, and
releases only after healthy baseline checks. It never launches Safari.

| Outcome | Next boundary supported by the evidence |
| --- | --- |
| Local player fails | Normal player/item lifecycle differs from the passed asset-reader paths; inspect its errors and own-task exception evidence before HTTP. |
| Local passes, HTTP fails | Network-backed player asset path differs with identical clip bytes. |
| Both pass | Reader/decode and tested player/output paths pass; layer presentation and WebKit's process/context remain untested. This does not prove Safari fixed. |

## Strict filtered-image shared boot

The original player-0367-slot.py identity remains unchanged. The separate
player-shared-reduced-0367-slot.py uses a fixed coordinator-pinned profile for
filtered image5c8c9863c7fbb04f9a25c32f37b052ff0810c9c04cbc64a4ee85bfb847f55f0b.
The previous high-CPU7e6ac9b9 image is explicitly rejected. shared-player-handoff.py
checks the pinned manifest/image and independently verifies identical0367
kernel/firmware bytes, the exact appended rwt=1 and only the bounded logger/job.
It also validates successful same-boot capture evidence and runtime identity.

Required boot record fields are accepted=true, image_sha256, started and
acceptedAt from the actual guarded diagnostic boot. Capture handoff fields are
image_sha256, helper_sha256, integer exit_status=0, complete=true,
cleanup_verified=true, boot_seconds, capture_file, capture_sha256 and
baseline_pids with SpringBoard/mediaserverd. Preserve actual source evidence;
missing fields must not be fabricated. The raw capture hash and normal active/
deadline markers are verified; abnormal/CPU-budget endings fail closed.
Runtime checks require exact diagnostic arguments, matching boot time, pinned
installed launchd/helper digests, no river-wallpaper process and healthy stable
services before any playback. Results retain the filtered diagnostic identity,
not ordinary0367 or baseline timing equivalence. Fresh authorization is required.

Host guard tests use synthetic handoffs and never authorize phone operations:

```sh
python3 tools/river-video/test-shared-player-handoff.py /local/scratch
```

The approved reduced-overhead image and real pin-mutation checks passed offline.
No shared hardware test has run. A variant-only failure needs original0367
confirmation before root-cause attribution. Restoration of the original launchd
job list requires a separately authorized original0367 temporary boot.

The standalone player was subsequently tested on fresh original0367. Local-file
mode failed before readiness/output with AVFoundation-11819 (media services
reset) and mediaserverd SIGABRT. The normalized PC/LR/ten-frame backtrace exactly
matched Safari's failure. The diagnostic's recorder was armed but logged no
own-task throw. HTTP was correctly skipped and no server/Safari ran. Cleanup
and bounded Home/service recovery checks passed before release. This gives a
smaller browser/network-independent reproducer; the originating service-side
exception and normal playback fix remain unresolved.

## Capture the existing fatal exception's stderr

The matched iOS16 abort_message writes stderr immediately before aborting.
The saved dispatch/ObjC termination path has already unwound the originating
callback. Exact0367's mediaserverd job has no stderr capture destination; the
existing diagnostic's own-process handler cannot see a service-side throw.
A normal host exception fixture proved default name/reason/first-throw output
without adding a runtime handler or injection.

prepare-mediaserver-stderr.py accepts only exact0367 launchd bytes and adds one
unique StandardErrorPath to the existing mediaserverd job. It preserves every
other field, program, user, environment and job lifecycle. The required boot
repacker now accepts --mediaserver-stderr-launchd-plist only for the exact0367
base/kernel/clock, rejects combined changes and validates that single field.
It emits a separate diagnostic image; no new kernel is built.

```sh
python3 tools/river-video/prepare-mediaserver-stderr.py /local/exact-launchd.plist /local/new-overlay
python3 tools/river-video/test-mediaserver-stderr.py /local/exact-launchd.plist /local/new-host-results
```

The prepared image's kernel, firmware,599-byte arguments and other files/tree
were independently checked against original0367. Original-image rollback and
candidate guards pass offline. The next proposed slot requires a fresh guarded
diagnostic boot, exact installed launchd/service-binary fingerprints and health,
then one unchanged local AVPlayer test with bounded exception-only readback.
HTTP/Safari and repeated attempts are excluded. A service restart retains the
reservation for recovery review. The unique log is evidence, and the stderr
configuration remains until a separately authorized original0367 boot restores
the job list. Do not remove an actively redirected log as if it restored routing.
No device action has occurred for this diagnostic, and it is not a playback fix.

The finalized river-media-origin-readback helper reads only the exact uniquely
named diagnostic stderr file, with O_NOFOLLOW and regular-file checks. Baseline
metadata contains size/inode/device/hash only. Post-test transfer covers only
the newly appended byte window and emits recognized exception/assertion headers
plus at most16 first-throw frames. Original prefix identity is checked before
reading. A1MiB file cap,128KiB scan cap,32-line/40KiB output bounds and5-second
process alarm/8-second host cap apply. Larger windows use two64KiB ends and
explicitly report a gap. Replaced/truncated files, failed reads or excessive
sizes stop without a generic-log/raw-file fallback. No kernel or unified log
collection is used by this version. Selected text is private until reviewed.

```sh
python3 tools/river-video/test-origin-readback.py /local/host-readback /local/scratch
```

Host tests prove pre-test/unrelated/post-window exclusion, frame/scan bounds,
truncation/symlink/oversize rejection and the blocked-open hard exit. The host
build uses RIVER_ORIGIN_HOST_TEST solely to permit a local scratch directory;
the signed iOS build requires the exact private-var-tmp diagnostic naming form.
The runner additionally pins the one complete destination path from this image.
One test or any failed guard ends the attempt. A separately authorized original
0367 return is the restoration plan; no automatic extra boot is permitted.

The stderr diagnostic subsequently captured NSInvalidArgumentException because
NSNumber received objectForKey:. A separately authorized address-only read of
the same fixed byte window recovered16 compact first-throw PCs after host tests.
The revised reader emits only PC values for stacks (including compact arrays),
with the same privacy/size/time limits. Original0367 was then restored and its
job/hash/Home/baseline verified; only after redirect closure was the exact log
removed, followed by tool cleanup and reservation release.

The first contract frame resolves to FigGetAlignmentForIOSurfaceOutputToDisplayService.
It treats the DisplayPipePlaneBaseAlignment registry result as a dictionary and
reads PlaneBaseAlignmentLinear. Built0367 publishes that property as OSNumber64.
This explains the exception and supports a narrow type correction while retaining
value64. The absent stride-requirements property has an explicit framework default;
no extra property/value change is justified by this trace. A fix remains unbuilt
and unverified on River. The working UIKit route is preserved.

## Candidate0370: display-alignment dictionary contract

Patch0370 corrects the observed scalar/dictionary mismatch for River only:
DisplayPipePlaneBaseAlignment becomes a dictionary with
PlaneBaseAlignmentLinear=OSNumber64 (32-bit byte count). It leaves the absent
stride requirement's64-byte fallback, other boards, surface code and fit/timing
unchanged. Failed allocation/publication leaves the property absent for the
same framework fallback. It never publishes an invalid scalar on River.

The actual-publication regression reconstructs the source patch series and
executes its publication under ASan/UBSan, then calls real Foundation's
CFDictionaryGetValue/CFNumber consumer contract. It reproduces the old exception,
checks plane and stride dictionary byte counts/defaults, ownership and failure
paths, and unchanged other-board behavior. Existing plane-layout/composition
regressions pass. One native build passed and packaging verified original0367's
unchanged firmware/userland/599-byte commandline with its exact rollback.

```sh
python3 tools/test-river-display-alignment.py
python3 tools/test-river-surface-plane-layout.py
python3 tools/test-river-composition-trace.py
```

The signed river-video-display-contract reader checks only the two registry
properties with a5-second hard exit. A future0370 local test verifies exact boot
provenance, health and live dictionary before one unchanged local AVPlayer run.
No HTTP or Safari is bundled with this slot; on-screen app proof requires separate
coordination. Candidate0370 has not booted and is not yet a verified playback fix.
The prior working UIKit archive is preserved.

Candidate0370 subsequently passed the signed live property check on River,
then the unchanged standalone local AVPlayer reached actual end at4.000seconds.
Ready status was observed0.632seconds after start. The polling output returned
39 changing BGRA320x180 samples/bad0. This is not a96-frame capture or measured
panel cadence. SpringBoard/media-service PIDs stayed26/28, audio/Wi-Fi healthy,
all staged files removed and reservation released. No Safari/HTTP or visible
app proof was performed in that slot. The earlier local-player abort is resolved
for this reproducer; broader playback proof remains separately scoped.

### Normal AVPlayerLayer proof package

`build-player-app.py ORIGINAL.mp4 NEW_OUTPUT` builds the separate signed
RiverPlayer UIKit app/control and records exact hashes and codec metadata.
It uses AVPlayer/AVPlayerLayer with the unchanged original 96-frame MP4.
`capture-player-ready.py` launches once, waits for app readiness, then requires
a valid compositor readback before arming the one-shot gate.
`test-capture-player-ready.py SCRATCH` exercises real subprocess ordering and
refusal paths. `test-player-capture-analysis.py ORIGINAL.mp4` checks movie-region
motion selection and rejects changing status text over a static movie.
`analyze-player-capture.py --help` describes private candidate extraction.
Candidates require visual review; host fixtures are not device proof.
Future device execution needs a fresh coordinator slot and exact0370 identity.

The0370 AVPlayerLayer test completed but compositor movie pixels stayed green.
[GREEN-LAYER.md](GREEN-LAYER.md) separates capture/cache, display-layer and
NV12 import explanations. `python3 tools/test-river-video-plane-import.py`
executes actual adapter code under sanitizers and reproduces multi-plane
rejection; it also catches the unsafe gate-only offset/fallback shortcut.
The optional `--renderer-source /absolute/local/eagl.c` checks preserved source.
No graphics fix or physical playback success is inferred from host tests.
