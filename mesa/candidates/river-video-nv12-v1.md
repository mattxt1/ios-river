# River NV12 renderer candidate v1

This corrects the selected p0340 adapter's measured rejection of both valid
NV12 planes. It is a candidate, not yet a verified visible-playback fix.
The first test is isolated offscreen; no system renderer replacement is implied.

## Source and behavior

Apply `river-video-nv12-v1.patch` to exact p0340-era Mesa source: Mesa 26.2.5
commit `ddaf85e353442d9d7f192fdcf1823e652e3f2ee3` (the recorded
`f9ce5e81f30cd694726bff6d8197e509a8374ea7` is its annotated tag object), then
`river-0339-full.patch` and `river-0340-profile-report.patch`. Do not stack the
older `mesa/patches/0001-*` export. Baseline eagl.c SHA256 is
`0720209c17788dc30ee4659f499af22a0529030cda571945eeda893f4a4a362a`.
The independent isolated reconstruction matches all 28 preserved River source
inputs before adding this candidate. Only eagl.c and its new plane helper differ.

The packed import/copy bodies remain byte-identical except one cache-kind flag.
The new early branch handles linear 8-bit `420v`/`420f` with exactly two planes,
explicit RED/RG or LUMINANCE/LUMINANCE_ALPHA mappings and unsigned bytes. Both
plane dimensions, unit elements, bpe1/2, pitch, allocation reach and nonoverlap
are checked. Whole-plane full-pitch bounds are required, but only visible row
bytes are copied/uploaded; padding is neither sampled nor uploaded. Unsupported
formats, odd image dimensions, non-sampling attachments and untrackable texture
IDs are refused. This initial checked fallback caps each plane at 16 MiB.

River measured Y offset64 and UV offset32832, with plane pitch128 and root
pitch196. The helper uses full plane-base displacement and plane pitch, never
root pitch, a page mask or whole-surface fallback. Unaligned and odd chroma row
pitches work because tight rows are assembled into an owned temporary buffer.
This does not add direct multi-plane BO import, YUV color conversion or a
hardware video decoder. The caller's selected GL component format is preserved.

A read-only lock supplies the pre-copy seed. A seed change during copying or
unlock failure refuses the upload. GL unpack row length/alignment/skips and
pixel-unpack-buffer binding are restored. Successful copies retain the surface
and exact plane/layout/format/seed per texture. Seed refresh reuses that plane's
geometry, with no reimport or root-geometry fallback. Failed refresh invalidates
that copied texture through the existing deletion wrapper, dropping its surface
hold and binding shadows so stale plane data is not silently sampled. This
follows the current IOSurface lock/seed contract; no new GPU-producer fencing
mechanism is added. Initial qualification uses controlled CPU-written planes.

## Verification and build

```
python3 tools/test-river-nv12-renderer.py /absolute/local/candidate-mesa
python3 tools/test-river-renderer-overhead.py /absolute/local/candidate-mesa
```

The regression compiles actual bind/copy/refresh/delete bodies and the actual
helper under ASan/UBSan with mocks only at IOSurface/GL boundaries. It checks
observed128x256 offsets64/32832 and a synthetic320x180 movie-size layout; both
component mapping forms; Y-only/UV-only updates; unchanged seeds; odd/padded
pitches and excluded padding; full bounds/overlap/count/type/element failures;
allocation/GL/lock/seed-race failures; producer-release and final destruction;
GL unpack/PBO restoration; refresh failure invalidation; packed GPU import and
packed copy/refresh. It source-compares both packed bodies to pinned p0340.
Host mock uploads validate bytes/state, not actual GPU component sampling.

The full local native Mesa build passed using `mesa/ios-arm64.cross`, the
preserved Meson/Mako/PyYAML environment, Bison3 and Ninja, wrap downloads disabled,
release, freedreno/River, GLES2 enabled, Vulkan/GLX/EGL/GBM/LLVM/shader-cache/zstd/
expat/valgrind/libunwind disabled, zlib enabled. Build inputs/logs are private
under `work/renderer-nv12-v1`; no Apple artifacts or binaries belong in Git.
The original p0340 library is byte-exact rollback SHA256
`e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc`.
Candidate/rollback signatures pass; dynamic dependencies match except own ID.

## Exact isolated scope

Candidate SHA256 `68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715`,
20,091,616 bytes, UUID `1E63A102-BC67-3372-8171-AD3B03F2E508`.
Unique temporary path `/private/var/tmp/river-video-nv12-v1.dylib`.
Pinned probe SHA256 `457ec128ab230cc391b0f82d1f1bd6c771c2c8ed331227acbf6398bee4e39edd`.
`build-plane-import.py RENDERER NEW_OUTPUT --candidate-manifest MANIFEST` builds
that separately pinned process, preserving original-renderer mode by default.
It validates candidate and rollback hashes before building.

The guarded runner is offline by default, requires a new coordinator slot and
exact current0370 boot/Home/alignment/launchd/original-renderer/health checks.
It stages only three narrow verification helpers, candidate library and probe.
Preexisting paths are refused without removing them. One process loads this
library only in itself and exercises the same controls/components/update phases.
Native12s/32KiB own JSON, host20s/64KiB readback; no retry. Original p0340 hash
is verified before/after. Exact files/processes/Home/health are checked before
release; uncertainty retains ownership for main. No boot, app, Safari, HTTP or
backboardd replacement. Offscreen success would not establish visible playback.

Research, source revisions, licensing and transfer limits are recorded in
[river-video-nv12-research.md](river-video-nv12-research.md).
