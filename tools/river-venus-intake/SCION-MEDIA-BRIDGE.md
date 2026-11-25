# Scion media bridge audit and River patch handoff

Public kernel source pinned to Scion-Project/scion-kernel
`05c5148b1b9235519c8733a0586e984603c3cd82`; device record pinned to
scion-starlte `077d97f29fbbba873ce4f6235b5f293530f421af`.
Only targeted text sources were downloaded into outputs/scion-media-audit;
no clone, firmware, device, camera, OBS, native build or signature changes.
Scion code was inspected, not copied into River. Its LICENSE identifies
userland/src as MIT and drivers as APSL-2.0; preserve the appropriate notices
if later importing any implementation. No proprietary Apple code is needed
or provided by this handoff.

## Real route, and what the evidence establishes

The [project page](https://scion-project.github.io/) reports hardware H.264
and HEVC on iOS16.5 on4 November2026. The pinned [device record](https://github.com/Scion-Project/scion-starlte/blob/077d97f29fbbba873ce4f6235b5f293530f421af/README.md#L40)
adds that Safari video was observed smooth. These are maintainer reports,
not tests this worker ran and not a claim for River or iOS27.

The source implements a genuine custom VideoToolbox decoder path, rather
than an app merely displaying independently decoded frames:

1. The media library's mediaserverd constructor starts a bounded waiter for
   /dev/hakios-mfc. When available it calls the decoder registration function.
   See [constructor](https://github.com/Scion-Project/scion-kernel/blob/05c5148b1b9235519c8733a0586e984603c3cd82/userland/src/inject_media.c#L772).
2. [mfc_decoder.c](https://github.com/Scion-Project/scion-kernel/blob/05c5148b1b9235519c8733a0586e984603c3cd82/userland/src/mfc_decoder.c)
   resolves private VideoToolbox/CoreMedia functions. It registers avc1 and
   hvc1 factories with VTRegisterVideoDecoderWithInfo, builds a CM derived
   object, implements start/decode/finish/finalize, and leaves software codecs
   available. Creation/open failure refuses the hardware factory. A later
   malfunction needs session recreation; it is not automatic transparent
   migration of an already-running hardware session.
3. Format parameter sets precede length-prefixed access units converted to
   AnnexB. The decoder uses the [MFC ioctl contract](https://github.com/Scion-Project/scion-kernel/blob/05c5148b1b9235519c8733a0586e984603c3cd82/userland/src/hakios.mfc.h),
   with one client, input/display tags, drain, visible dimensions and strides.
4. The [kernel driver](https://github.com/Scion-Project/scion-kernel/blob/05c5148b1b9235519c8733a0586e984603c3cd82/drivers/media/mfc/hakios.exynos_mfc.c)
   separately owns domain/clocks/SysMMUs/firmware and real MFC commands. It
   publishes the device only after the enabled bring-up phase succeeds.
   Kernel self-test compares six hardware-output CRCs to expected software
   output; this source path is inspectable but no captured run was supplied
   in the targeted source set.
5. The copy path obtains a VideoToolbox-pool NV12 CVPixelBuffer, locks its
   planes, asks the kernel to copy visible rows, unlocks it, propagates color
   metadata, and emits through VTDecoderSessionEmitDecodedFrame. Input
   frameRefCons are retained logically until display/drain/error emission.
   The optional zero-copy path instead uses MFC-owned IOSurfaces and keeps
   references to firmware-held slots.

[mfc_vt.m](https://github.com/Scion-Project/scion-kernel/blob/05c5148b1b9235519c8733a0586e984603c3cd82/userland/src/mfc_vt.m)
exercises plain/paced/two-session/seek/continue modes and compares visible
NV12 pixel CRCs to ffmpeg reference frames. Its printed hardware-property
answer is not the proof by itself: registration metadata, successful session
creation or IOSurface presence can also occur without proving MFC execution.
End-to-end evidence needs the kernel hardware path and correct returned
pixels correlated to that session. The source checks below verify that these
paths exist; they do not reproduce the phone observations.

## Portability boundary

The ordinary media concepts are portable: compressed CMSampleBuffers,
parameter-set extraction, exact AnnexB conversion, NV12 CVPixelBuffer pools,
IOSurface-backed output, color/timing propagation, reordered completion,
drain, and refusal/fallback. River already has checked H264.c and Frame.c in
the coordinator's venus-userland-src/phone-tools/river-venus-video tree;
this audit does not duplicate or edit them.

The private registration ABI is explicitly pinned by Scion to iOS16.5 build
20F66. Its CM base table version is1 and decoder table version3; the source
lists exact method order and derived-storage accessors. River's repository
identifies iOS16.7.16. Exported names resolving on that image does not prove
vtable shape, class IDs, factory callback signatures, registration priority,
or object lifetime. No private callback ABI is approved for River yet.

Exynos-specific components cannot be transplanted: MFC firmware/commands,
its128MiB reservation, two SysMMUs, DTZPC handling, clocks and ACPM requests,
MFC frame sizes/crop/slot masks, and its custom HakiosMFCFrame IOSurface
allocator. In particular, a River IOSurface ID is not a Venus IOVA. Start with
River's already-tested completed-linear-NV12 copy bridge; no zero-copy DMA
import, cache policy, or lease is implied by Scion.

Two lifetime details need independent River design. Scion keeps six recently
emitted buffers because its observed cross-process delivery could otherwise
recycle them too early; that finite heuristic is not a general ownership
proof. Its64-entry tag-modulo pending table is also not permission to reuse
a River token while stale completions can exist. River's current HFI input
client tag correlates compressed-buffer completion, whereas primary output
is matched by owned IOVA and carries presentation timestamp. Input-buffer
return does not mean the displayed picture is ready. Do not copy the MFC
shown_tag association into the HFI path or assume FIFO for reordered video.

## Exact patch handoff

No registration plug-in is installed by this milestone. The smallest useful
integration proceeds at these explicit interfaces:

* Keep Venus resource ownership and real SYS_INIT/SESSION_INIT/decode work in
  the existing coordinator path. The prerequisites and retained RPM evidence
  remain unchanged. Do not expose a functional decoder merely because its
  userspace wrapper can be built.
* For the first app result, take a validated RiverHFICompletedFrame plus its
  owned, CPU-synchronized output allocation into existing
  RiverCreateVenusNV12Sample. Use that retained CMSampleBuffer directly with
  the normal AVSampleBufferDisplayLayer app path. This uses public media
  interfaces and avoids guessing any VideoToolbox provider ABI. Test frame
  hashes first, then bounded visible playback; neither is claimed done here.
* Before a system-wide factory, qualify the exact16.7.16 local framework
  exports and CM base/decoder tables against the builder's own image. Required
  functions are VTRegisterVideoDecoderWithInfo, VTVideoDecoderGetClassID,
  VTVideoDecoderGetCMBaseObject, VTDecoderSessionSetPixelBufferAttributes,
  VTDecoderSessionGetPixelBufferPool, VTDecoderSessionEmitDecodedFrame,
  CMDerivedObjectCreate and CMBaseObjectGetDerivedStorage. Required data keys
  include the decoder ID/name list keys. Check structure version/slots,
  callbacks, ownership and failed-create fallback, not just dlsym success.
  This is ABI qualification, not an exploit or signature-bypass task.
* Once qualified, add RiverVTDecoder.c alongside the existing H264/Frame code
  with a backend interface that accepts only negotiated H264/8-bit420 and
  genuine hardware-ready state. Do not register HEVC merely because Scion
  does. Refuse unsupported/missing/busy hardware at factory/start time.
* startSession sets NV12/IOSurface pool requirements and stores timing/color
  format metadata. decodeFrame uses existing checked H264 conversion and
  records the original frameRefCon with a non-reused completion identity.
  A negotiated, source-proven output correlation is required before emission;
  ambiguous duplicate PTS or stale generation must not emit the wrong sample.
* For a completed copy, obtain the image with CMSampleBufferGetImageBuffer
  from River's retained sample, hold it through the qualified private emit
  contract, and release only under the proven ownership rules. VT emission
  takes a CVImageBuffer, not River's CMSampleBuffer. Preserve matrix, primaries,
  transfer, full/video range and original presentation timing only where
  supplied/qualified; do not invent missing metadata.
* finish/drain resolves every accepted frameRefCon exactly once with output,
  drop or failure. Flush invalidates old completions without releasing DMA
  still owned by firmware; finalization closes/retains buffers according to
  actual shutdown acknowledgement, independently of frontend callbacks.
* Attach registration only through the coordinator's existing authorized
  media initialization after hardware admission and exact-image ABI checks.
  Do not import Scion's general process-hook/injection machinery or unrelated
  media/camera hooks. No changes to signatures or authentication are needed
  by this proposed API boundary.

The app path can consume the existing Frame.c today as software plumbing;
a real Venus completion is the hardware gate. System-wide VideoToolbox
registration additionally needs exact-image ABI evidence. This is why no
blind Scion-derived private vtable patch accompanies this handoff.

## Reproducible artifact checks

verify_scion_media_source.py checks fifteen downloaded files against both
SHA256 manifest values and Git blob IDs from the complete pinned tree, then
asserts seventeen source-path facts. Two integrity-negative fixtures pass.
Report: outputs/scion-media-audit/verification.json. Separate source and
starlte manifests record immutable raw URLs/hashes. No upstream hardware tests,
Scion decoder ABI calls, native kernel build, or device operations were run.
This source audit is independent of the retained RPM cap/log analysis in
STOCK-RPM-AUTHORITY.md; no new RPM authority is inferred from another SoC.
