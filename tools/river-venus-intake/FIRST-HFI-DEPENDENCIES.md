# Shortest useful signed Venus handshake

Target: exact stock firmware authenticates, CTRL_INIT completes, and a real
SYS_INIT_DONE plus image-version response arrives through HFI. This advances
first H.264 decode without allocating a session or submitting a frame. A PAS
success alone proves no HFI response; **HFI rings already require firmware DMA**.

All vendor references below are pinned Motorola
`18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`. Current native/model references are
in the coordinator's `venus-userland-src/phone-tools/river-venus-video` and exact
retained ed9bcde XNU. Live qualifications are coordinator-reported, not new
observations by this worker. Current MODE trial outcome remains pending here.

| Phase / first actual use | Exact dependency and source | Existing artifact / remaining native binding |
|---|---|---|
| Before any PAS | Original6812-byte MDT, immutable split hashes, owned reserved RAM and cache visibility; `peripheral-loader.c:1017–1037` proxy-votes before init/setup | Retail intake/layout and `PILBundle` verified; 80000000..80800000 reservation live-qualified512 excluded pages. Map/stage/cache ownership remains a native adapter obligation. The MDT is staged at base before segment copies overwrite it. |
| PAS init_image(1) | `subsys-pil-tz.c:593–650` enables SCM crypto→EBI bandwidth, copies MDT and calls PAS9; board `msm8953.dtsi:2089–2127` supplies crypto proxy clocks and parent GDSC | `PAS9Transport.h` encodes42000201/arginfo82/base80000000. **Native invoke/held bridge absent.** Existing GPU-PAS readiness is historical, not a current crypto clock/route lease. |
| PAS mem_setup(2), segments | `subsys-pil-tz.c:652–687`, `peripheral-loader.c` stages signed segments after init/setup and before auth | Exact extent500000; b02@0, b03@100000 + audited zero-fill, b04@4ff000. Existing pack/layout component; no HFI region/session/NS queue publication needed for this command. |
| PAS auth_and_reset(5) | `subsys-pil-tz.c:538–573,689–733`: proxy clocks/regulators and SCM bandwidth. `venus_hfi.c:4447+` powers Venus before subsystem loader | Current CX/XO, both GDSCs and four VIDC branches have separate live qualifications. Their normal owned **ON** state is needed here; the collapsed/off MODE-test gate is not the firmware-running profile. Keep private MODE lease acquired across execution, not a completed restoration proof. Crypto borrow/lease must cover PAS. |
| Before CTRL_INIT / HFI response | `venus_hfi.c:1868+` publishes UC region/queue/SFR addresses; `__interface_queues_init`, `venus_hfi_core_init:2162+`; exact VIDC NS stream topology and static-CB SMMU source | Existing192-byte table/three rings/3MiB UC region, page-table builder and IOVA79000000 plan. **Actual owned static NS CB/streams, safe SMMU access, page installation/cache/TLB visibility and coherent/uncached CPU alias remain missing native DMA interface.** These are first-response requirements, not merely later decoded-frame DMA. Do not borrow secure contexts or perform global reset. |
| CTRL_INIT / ready status | `venus_hfi.c:1130+`; VIDC base01d00000, init offsetd2048/statusd204c | `HFIBootPort.c` has checked five-register region plan + bounded100×750us status poll. Native fixed VIDC read/write/held/wait backend and interrupt containment still needed. No service-driven IRQ streaming required for bounded polling, but leave hardware IRQs contained/owned. |
| SYS_INIT_DONE + version | `venus_hfi_core_init` sends SYS_INIT then image version; `HFIStartup`, `HFITransport`, `HFIHandshake` | Encoders/decoders/ring bounds/barriers and1s handshake state machine host-tested. Bind actual mapping, current owner and real doorbell(df018/8000); consume firmware ring messages without resend after publication. A host model response is not a firmware response. |
| Stop after success/error | `subsys-pil-tz.c:735+` PAS shutdown(6); `venus_hfi.c:4312+` ordinary active-engine teardown halts AXI before dropping clocks/regulators | Existing lifecycle policy retains/quarantines on unknown completion or failed shutdown. Active firmware teardown needs a reviewed stop/drain/access contract; the inherited-off MODE experiment did not exercise it. Never unmap/reuse queue backing merely because the host handshake timed out. |
| Only after real handshake | Session/capability negotiation, H.264 params/access units, DPB/output buffers, ETB/FTB, cache/completion ownership; later session/streaming paths in exact HFI | Existing H264/AnnexB and linear-NV12 output bridge are useful, but first response does not qualify frame DMA, buffer counts, decode or app integration. OCMEM/IMEM and secure-content facilities are conditional resource paths, not blanket prerequisites to add speculatively. |

## First concrete missing call and smallest delta

The first unimplemented native call is the backend of
`RiverPAS9Transport.invoke`: PAS9 init_image through the retained SCM transport.
The first unresolved prerequisite to honestly return `held=true` is current
SCM crypto-clock **and crypto PCNOC/SNOC/BIMC1 path** ownership/borrowing.
The already-qualified Venus SYSMMNOC/BIMC/private-MODE route is distinct.

Smallest staged delta, reusing current artifacts:

1. Add a typed SCM completion-returning sibling of the existing
   `river_scm_call`, preserving the old wrapper for all current callers. Return
   `Returned` separately from `ResumeExhausted`, retain actual x0/x1, preserve
   original inputs/x6 continuation and never retry an issued PAS action. The
   old function returns-1 for both cases. A retry bound cannot cancel a hung
   individual SMC; record this limitation and use coordinated recovery.
2. Bind the exact four existing PAS9 requests and the reserved-memory staging
   plan, behind current resource/serialization qualification and immutable
   result cache. Reuse a proven current retained crypto owner if available;
   otherwise add its narrow no-lowering borrow/hold qualification. Stock sets
   crypto source80MHz only when its rate is zero (`of_read_clocks`), so do not
   reset an inherited nonzero RCG or shared vote just to imitate the DT value.
   Fixed crypto CBCRs are GCC+1601c/16020/16024, AP vote45004 bits2/1/0.
   Both init_image/auth use the separate SCM bandwidth path; shutdown also
   needs proxy resources. Do not substitute a GPU-ready boolean for all of it.
3. First native milestone: one init/setup/load/auth/shutdown record, with every
   actual transport/secure result and owned cleanup. It needs no published HFI
   rings or decoder session. In parallel the next native resource interface
   is the dedicated NS HFI DMA owner (static CB +3MiB backing +four4KiB tables),
   then bind existing boot/handshake code. No new packet-model implementation
   or broad SoC audit is needed before those concrete adapters.

This is a source handoff, not authorization for a new runtime phase. Existing
clock/power/MODE qualifications must be composed in the current boot; source
or prior-boot success alone does not hold resources. Keep the PAS-only and HFI
DMA milestones distinct so failure has a narrow, actionable location.
