# 0370 green AVPlayerLayer: offline discriminator

The captured movie area is solid green while AVPlayer advances and completes.
Normal visible playback has not been proved. Physical panel pixels were not
observed during this test. No additional device action is authorized by this
document.

## What the source establishes

The exact 0370 image selects `/usr/local/lib/sweetgl-p0340.dylib` in backboardd.
The preserved p0340 artifact has SHA-256
`e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc`.
Its saved source is reconstructible from the retained batch340 base plus
`mesa/candidates/river-0340-profile-report.patch`; that patch only changes
profiling. Local binary disassembly corroborates the multi-plane gate in
`_bind_surface` at unslid `0xcc60`: the plane-count/plane-index result gates
format selection. The visible-proof slot did not rehash this installed library
or record actual compositor import calls, so path selection and historical
artifact provenance are not a fresh loaded-library identity proof.

`bind_surface` explicitly labels YUV unsupported. For either `planeCount > 1`
or `plane != 0`, it leaves `img.format = PIPE_FORMAT_NONE`, skips GPU import and
the copy fallback, and returns false. It does so even if the caller supplies
correct `GL_RED`/`GL_RG` or `GL_LUMINANCE`/`GL_LUMINANCE_ALPHA` formats. Successful
IOSurface serialization and VideoToolbox decoding do not exercise this adapter.

The 0367 IOSurface layout correction preserves each plane's width, height,
stride, offset, size and element fields. Earlier device NV12 round-trip checks
verified producer-release/import/reconstruction and known plane bytes. That
does not establish GL plane import, shader component selection or color range.

The current framebuffer's `presentPanelFit` copies packed four-byte logical
layers with a fenced RGB GPU blit into staging, resamples and scans BGRX. It
has no NV12 luma/chroma sampling or YUV-to-RGB conversion. Multi-plane surfaces
are ineligible for the direct scanout pool. Its four logical swap slots are
not four independently configured hardware video overlays. The other legacy
presentation branches also use packed RGB. An unsupported YUV display layer
would need explicit handling; changing a plane-alignment registry property
does not implement it.

## Keep these explanations separate

| Explanation | Existing evidence | What remains unknown |
| --- | --- | --- |
| Capture is stale or samples a canvas rather than displayed output | Sampler looks up surfaces 2/4, treats them as BGRA and reads CPU memory. `trapLock` only returns a seed; it performs no GPU fence wait or cache invalidation. Current display uses a fenced GPU copy. | These canvas reads do not prove current physical scanout pixels. No swap trace or scanout readback was taken in this slot. |
| Video lives in a separate display layer omitted from canvas capture | Sampler does not enumerate active presentation slots. Framebuffer has four logical layer IDs but only packed-RGB composition support. | Whether this AVPlayer run submitted a separate YUV layer is unrecorded. The source does not provide a working hidden NV12 scanout path. |
| YUV plane texture import fails | Actual adapter rejects all multi-plane imports before GPU mapping. Preserved p0340 binary agrees. | Actual AVPlayer surface fourcc, formats, call returns and sampling shader were not captured. This is a concrete missing capability, not yet a proven sole cause of the green region. |
| Bad NV12 plane offset, component mapping, color conversion or updates | Existing offset expression keeps only low page bits; copy/refresh paths assume whole-surface geometry/base. | Current gate prevents these paths from being exercised for NV12. They become additional correctness requirements when multi-plane support is added. Green alone cannot distinguish them. |

Seventeen full captures all have the same solid-green interior movie pixels.
The 66 metadata reads alternate canvases 2/4. For each canvas, 31 of 33 hashes
match the dominant green-region hash; two transient hashes per canvas differ.
Those hashes cover a slightly larger rectangle, and are not proof of motion.
Full image output occurs every fourth read, so all 17 full images are surface2.
Surrounding status changes show that some UI updates reached capture, which
does not establish freshness of the video texture or other regions.

## Executable host discriminator

```sh
python3 tools/test-river-video-plane-import.py
python3 tools/test-river-video-plane-import.py --renderer-source /absolute/local/eagl.c
```

The test extracts and compiles the real `bind_surface` body with ASan/UBSan.
Mocks stop at IOSurface metadata and Mesa resource boundaries. Packed RGB import,
unaligned-row copy and render-target marking pass; both NV12 planes fail before
import, for both common GL component format pairs. Three-plane rejection is
also checked. It runs against the tracked export and can run the exact preserved
renderer source. This tests adapter control flow, not GPU rendering or live CA.

A deliberately incomplete experimental edit only removes the explicit-format
gate. The test shows why this is not a fix: a UV plane starting 65536 bytes after
the surface base gets offset `0x123`, rather than `0x10123`, because the current
expression masks the plane pointer with `vm_page_mask`. The kernel imports the
whole memory descriptor. The same edit still cannot reach a per-plane copy
fallback for a non-64-byte pitch. No experimental edit is applied to production.

## Smallest next device discriminator, subject to a new slot

Prepare an isolated, signed offscreen EAGL test; no AVPlayer, UIKit window,
display presentation, Safari, HTTP or boot. Use the selected renderer only in
the probe process, verifying its hash and the relevant EAGL method's owning
image before creating a context. Require the expected Mesa/FD506 renderer.
Use only tiny, self-created nonprivate IOSurfaces and process-owned resources.

1. Create a known BGRA image and a two-plane `420v` image with distinct luma
   bands and distinct interleaved Cb/Cr bytes. Check creation, plane geometry,
   strides, allocation bounds and CPU round-trip first. Do not use decoder data.
2. Import BGRA as a texture as the control, then each NV12 plane through the
   exact EAGL `texImageIOSurface:...plane:` interface. Record bounded metadata
   and return/error codes. Test a fixed, announced matrix of RED/RG and legacy
   LUMINANCE/LUMINANCE_ALPHA component mappings, not an adaptive retry loop.
3. Render into the probe's own RGBA FBO and `glFinish`/`glReadPixels`. Validate
   luma and both chroma components separately before any YUV-to-RGB shader.
   Use a CPU reference with the declared video range/matrix for final color
   checks. Change only UV, then only Y, to detect wrong offset, stale caching,
   swapped components and copy-refresh failure. These readbacks bypass the
   canvas sampler and hardware overlays entirely.
4. Bound the entire process with a 12-second hard exit, output cap and no broad
   logs; preserve baseline and exact cleanup. A refused import proves that
   component cannot reach the GL texture; a correct offscreen color render
   moves investigation to actual CA arguments, synchronization and presentation.

If the separate-layer question remains afterward, use an explicitly authorized
short composition metadata trace aligned with one later visible test. Resolve
only IDs present in that test's swap records, recording geometry/fourcc/plane
count rather than scanning the surface table or other applications. The current
trace records present attempts, not displayed frames, and omits those formats.
Fenced scanout comparison or a coordinator-relayed physical observation would
be needed to settle a capture-only explanation. Do not add global screenshot
cache flushing or kernel scanout changes based only on this green capture.

## Requirements for a later renderer correction

- Support only validated linear 8-bit NV12 initially, with plane bounds, exact
  component formats, per-plane bpe/dimensions/stride and overflow checks.
- Preserve the kernel BO import's returned starting byte offset and add the
  plane's full memory-descriptor displacement. Do not mask away whole pages or
  infer the BO offset solely from a task virtual address. Validate against the
  imported BO's size and free handles on rejected layouts.
- Preserve caller-required component swizzles; distinguish RED/RG from legacy
  luminance/alpha semantics. Let CA's actual shader handle its declared color
  matrix/range once plane sampling is correct; avoid double conversion.
- Either implement plane-aware unaligned copies and seed refresh (including
  plane/geometry/format in cached state) or refuse them explicitly. The current
  whole-surface `copy_surface`/`copy_refresh` cannot be reused unchanged.
- Preserve packed RGB resources, render targets, fences, cache ownership,
  baseline fit/touch, successful default/headless decode and the verified
  UIImageView software clip. Use a separately named renderer candidate and
  rollback; no replacement of the working library or native build is implied.

No fix, candidate renderer, device execution or physical playback success is
claimed by this offline investigation.

## Isolated discriminator implemented

`phone-tools/river-video-plane-import.m` now implements the offscreen test;
`river-video-plane-pattern.h` contains shared native pattern/check logic.
Build with `python3 tools/river-video/build-plane-import.py PRESERVED_P0340 NEW_OUTPUT`.
It refuses a renderer whose full SHA differs from the selected p0340 artifact,
extracts/pins its UUID, compiles arm64 with warnings as errors and signs/verifies.
`python3 tools/river-video/test-plane-import.py` runs native helper sanitizers,
adversarial host-only evidence fixtures and actual subprocess cap/deadline tests.
`analyze-plane-import.py MANIFEST CAPTURE EXIT_CODE` independently validates output.
`run-bounded-probe.py` supplies a one-invocation host cap/deadline.

The probe validates same-library GL symbols and the hash-pinned macro dispatch
slots5/59/65 (bind/delete/draw), so binding state and copied-texture seed refresh
follow the adapter. It checks loaded UUID/method ownership and FD506. It renders
direct RGBA and imported BGRA controls into its own16x16RGBA FBO, then tests
128x256NV12 through both explicit component mappings. Accepted imports are reused
for Y-only/UV-only changes, with CPU pattern/seed checks and per-component GPU
samples. A rejected initial import skips that mapping's update phases. It does
not perform YUV-to-RGB conversion or claim an actual CA shader/scanout test.

Exit0 is validated offscreen component/update support; exit20 is explicit
rejection of both mappings with passing controls;21 is indeterminate;124 is a
hard deadline. Native cap12s/32KiBJSON, host20s/64KiBcombined output. Missing or
contradictory records, stale/swapped channels and cleanup errors fail closed.
Both the code and source tests are prepared; EAGL/GPU runtime remains untested.
Use a new main-chat slot and the private exact0370 guarded runner, never a direct
uncued invocation. Renderer/kernel fixes remain outside this preparation.

## Read-only geometry and boolean revision after the first one-shot

The first River invocation verified renderer identity and exact RGBA control
samples, then returned21 before any BGRA/NV12 import. Allocations succeeded, but
its old geometry gate emitted no mismatch. That artifact is consumed; its exact
stop is unproven. The revised probe now snapshots BOTH allocations read-only and
emits root/plane metadata and failure flags before deciding whether to import.
The shared snapshot/gate is `river-video-plane-geometry.h`; it avoids CoreVideo
per-plane accessors when the view is nonplanar or the plane is unavailable.

CoreVideo's SDK declares planeCount0 for nonplanar buffers. IOSurface's SDK
allows planeCount0 with plane0 getters falling back to header geometry. A real
host test also creates explicit one-plane BGRA storage and wraps it as a CV
nonplanar buffer: CV0/IOSurface1 is valid with identical packed root/plane fields.
The project's actual serializer regression now verifies packed BGRA plane1
through the iOS16 getter offsets. Retained0367 device round-trip proves CV0
BGRA and CV2NV12 pixels, but did not log the BGRA IOSurface count. Host evidence
does not prove River used that representation during the stopped run.

The revised BGRA count gate accepts IOSurface0/1 with CVnonplanar0 only when
all existing geometry/base checks and stricter packed-root checks agree. No
additional formats, tiled layouts, nonzero packed offsets or mismatched strides
are permitted. NV12 remains CVplanar2/IOSurface2 with full allocation checks,
correct component sizes/element geometry, nonoverlap and whole-page UV offset.
Failure bits are missing1,lock2,dimensions4,format8,counts16,components32,bounds64,
overlap128,packedRoot256. Both read-only lock/unlock statuses are recorded.

`river-video-plane-json.h` emits explicit boolean literals; real Foundation
serialization reproduces old comparison values as integer0/1. The parser now
normalizes only booleans and exact integer0/1 in declared logical fields. Other
numbers, strings, null, arrays/objects and JSON float literals fail closed.
A Foundation NSNumber1.0 may serialize as wire1; JSON cannot retain the source
NSNumber type, so this is deliberately a wire-type contract.

`test-plane-import.py` now also builds/runs `test-plane-geometry.m` against real
host CoreVideo/IOSurface/Foundation with sanitizers. This may require permission
for macOS IOSurface allocation outside the filesystem sandbox; it does not
connect to River or run EAGL. Native helper tests, host views0/1/2, negative layout
mutations, canonical/legacy boolean success and invalid values, output faults
and caps pass. The revised signed probe still requires a new coordinated slot.
