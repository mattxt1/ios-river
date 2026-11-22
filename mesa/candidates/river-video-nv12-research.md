# NV12 cross-port research — November 21, 2026 Eastern

Inspected primary repository source with the GitHub connector and used
r/hackios to locate demonstrations/source. These findings concern the pinned
revisions below, not all future branches or every device. No externally copied
NV12 implementation was added: River's new helper is independently written from
its measured layout and API contracts. Existing inherited code is preserved.

| Primary source and revision | Inspected code / evidence | What transfers to River |
| --- | --- | --- |
| [ios-sweet](https://github.com/dipa-studio/ios-sweet/tree/45263bee51df4a0f55cdf9c649af886399488ddb), `45263bee…` | `xnu/patches/0046-sweet-iosurface-iomfb.patch`; project README describes CPU-composited UI. Root LICENSE is MIT; XNU retains its own notices. | IOSurface/display bootstrap is not evidence of native video support. No ready NV12 GLES import fix identified in the inspected scope. |
| [Pixel Sailfish adapter](https://github.com/joranv1/ios-sailfish/blob/6f27e41ff249f2680540ebe8ee5ab982c5e641c9/tools/sweetgl/eagl.c), `6f27e41f…` | `bind_surface` explicitly excludes planeCount>1 / plane!=0. `copy_surface` is whole-surface; its resource offset keeps only page-low bits. README separately says video does not decode. No root license file/detected repository license at this pin; no new source transplanted. | It corroborates the inherited gap, not a solution. Keep its packed fast path; do not remove only the format gate. |
| [HakiOS common / Mayfly branch](https://github.com/cotunjr/hakios-xnu-kernel/tree/9d3c291a9f9f4082d9571f9b2984d0026778a36b), `9d3c291a…` | `userland/src/gl_osmesa.c` and `tools/mesa/freedreno-darwin.patch`: `osmesa_surface_resource` accepts BGRA and planes0, then passes explicit offset/row bytes. License distinguishes MIT userspace/tools from APSL2 kernel/drivers. [Mayfly](https://github.com/cotunjr/hakios-mayfly/tree/de73cdbe5dba410ed198456c6737bf383f900eaa) documents GPU UI; that is not native-video proof. | Preserve plane offsets, but its direct BGRA resource helper does not implement NV12. Its different hardware/BO ABI cannot replace River's import unchanged. |
| [Scion GLES bridge](https://github.com/ananjaser1211/scion-kernel/blob/f22bf8ec5f78c1d0706baf55d353c0ff35a7ffee/userland/src/eagl.c), `f22bf8ec…` | `surface_to_texture` (~998) selects per-plane base/pitch and takes the seed in the read-only lock before copying. `my_glBindTexture` (~1695) refreshes on seed change OR a content check. `surface_changed` excludes planar checksums, but that does **not** remove the seed-change branch. `LICENSE`: userspace MIT, kernel/drivers APSL2. | Plane-specific cache metadata and pre-copy seed timing transfer. River additionally compacts rows (avoids stride/bpe integer truncation), validates full reach and checks seed stability. No full function copied. |
| [Scion historical notes](https://github.com/ananjaser1211/scion-kernel/blob/f22bf8ec5f78c1d0706baf55d353c0ff35a7ffee/docs/metal.md#L1753) | Notes describe a `420f` two-plane application snapshot drawn black and a suspected missing refresh. Current source has a seed refresh path; the dated note is not a current whole-player success/failure proof. Its MFC decoder work is for Exynos. | Retain separate tests for plane upload, update detection, shader/color and scanout. Do not transplant another SoC's decoder or treat a UI screenshot as video proof. |
| [Topaz GLES adapter](https://github.com/MakrSas/ios-topaz/blob/e4772911e116ab4ab6c4ac1f38e6106fefe8b483/userland/gpu/eagl.c), `e4772911…` | `surface_to_texture` (~708) uses per-plane base/pitch; that version stamps seed after upload/unlock (~812). `my_glBindTexture` (~1164) checks seed/content. Repository license not detected/root file absent in inspected tree; no new code transplanted. | Confirms per-plane upload is a practical architecture; prefer pre-copy seed timing to avoid stamping an unseen producer update as copied. |
| [UniXNU AdrenoMetal](https://github.com/UniXNU/AdrenoMetal/tree/cc0a4e8e57d20f4a4698753c2530875f2b10c0ca), `cc0a4e8e…` | `bridge/NativeMetalObjects.rs::nmb_texture_new_on_surface` (~1610) carries separate 64-bit plane offset/bytes_per_row and chroma offset/pitch into `IoSurfacePlane` / `IoSurfaceYCbCr`. MIT. `bridge/ycbcr_planes_host.mm` tests planes-vs-converted sampling and in-flight ownership. OfflineMetalFrontend's nonplanar limitation is not the native bridge's full capability. | Full offsets/pitches and lifetime qualification transfer. A740/Turnip/Metal private YCbCr texture formats and conversion runtime are a different ABI; no literal transplant or unnecessary double conversion in River's GLES adapter. |
| [Pixel 4 / ios-flame](https://github.com/NWylynko/ios-flame/tree/745c4341af86089efb0df851fa8a27fb8face624), `745c4341…` | Metal bridge tree identified; repository license MIT. No NV12-specific fix surfaced in the scoped code search; this is not a claim of absence across all source/history. | Broad Metal migration is not the minimal repair for River's confirmed GLES plane rejection. |

## Mesa reference checked locally

Exact local Mesa 26.2.5 release commit
`ddaf85e353442d9d7f192fdcf1823e652e3f2ee3` is verified from the recovered Git
objects; annotated tag object `f9ce5e81…`. `src/gallium/frontends/dri/dri2.c`
`dri2_from_dma_bufs` (1359, offsets at1415) assigns per-plane strides and full
byte offsets to winsys handles. `dri_helpers.c` (586) describes NV12 as R8 luma
plus half-resolution two-component chroma. `src/mesa/main/glformats.c`
`gles_effective_internal_format_for_format_and_type` retains legacy luminance
formats and maps RED/RG to R8/RG8. These files carry permissive MIT-style notices;
Mesa has multiple component licenses, preserved unchanged.

[Official pinned DRI source](https://gitlab.freedesktop.org/mesa/mesa/-/blob/ddaf85e353442d9d7f192fdcf1823e652e3f2ee3/src/gallium/frontends/dri/dri2.c)
was inaccessible through the browser tool; the verified local release source was
used instead. No remote HEAD claim or DRM FD import API was substituted for
River's IOKit ABI. River's current direct import cannot express the qualified
multi-plane layout; the checked plane-copy fallback avoids its page-mask bug.
The DRI GR88 enum is not a reason to swap Cb/Cr: byte order and requested GL
component mapping are validated separately in the candidate tests.

## Demonstration versus code

- [r/hackios ios-sweet boot post](https://www.reddit.com/r/hackios/comments/1x9aqmh/ios_16716_booting_on_a_snapdragon_732g_redmi_note/) leads to the ios-sweet source. It demonstrates boot/UI, not a qualified native AVPlayer path.
- [MiPad 5 developer post](https://www.reddit.com/r/hackios/comments/1xse9vy/ipados_166_running_on_xiaomi_mipad_5_bluetooth/) reports GPU UI and Safari including YouTube, while saying source release is pending. Page loading or that claim does not establish the exact decoder, plane layout, native playback or a reusable implementation. No code taken from it.

## Incorporated principles and evidence limits

The candidate keeps full plane displacements, separates plane from root pitch,
takes a pre-copy seed under a read-only lock, retains per-texture surface/plane
metadata and verifies independent Y-only/UV-only updates. These choices are
supported by River's own live rejection/geometry evidence and the primary
architectures above. The new code also handles odd row pitches with tight-row
uploads, restores PBO/unpack state, rejects unsafe layouts and invalidates failed
refreshes instead of sampling stale planes. Host tests execute the actual code;
mocked GL uploads validate bytes/state, not physical GPU color or video cadence.
An isolated River offscreen test comes first; native visible playback remains a
separately coordinated milestone.
