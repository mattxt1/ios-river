# RETUS intake and the first PAS9 diagnostic boundary

The coordinator recovered a bounded NON-HLOS member from the XT1962-1 RETUS QPUS30.52-23-13-4 package without receiving the full archive. This worker independently matched every extracted Venus file against `venus-stock-files.json`, proved `venus.mdt == venus.b00 + venus.b01`, and passed the strict loader intake. Source files remain intact and unmodified. This qualifies the structural layout and byte identity, not trusted signature acceptance or HFI compatibility.

Local source directory: `/Users/matttyson/Developer/Codex/2026-11-24/camera-is-up-and-i-am/motorola-venus-source/retus-stock-intake/venus`. Provenance manifests are one directory up. No firmware is committed to Git.

| Item | Verified value |
| --- | --- |
| MDT |6812bytes; SHA2569a9de45a0dbb7f202a7ca47238e8f7ce088e24bfa18d32a89539fd9144e4944d |
| Metadata prefix / hash-container duplicate |b00=212bytes; b01=6600bytes; exact concatenation equals original MDT |
| b02 |928492bytes; SHA25623c2a7752482d3678e62cc2109dec4cdfd3a942e8d6ca3f12cea9d33ccaab71b |
| b03 |29456bytes; SHA25607f99822ed7c4f08a1c03544db5bca679c89aaba2d675c594bf144c32ee0f2b8 |
| b04 |32bytes; SHA25643b09596e1496809aaa964b34c146580f0566c86bc9d7218a1288fd15fb93424 |
| Logical linked base/entry |0x0f500000, relocatable; this is **not** a physical staging address |
| Page-rounded image span |0x500000 (5MiB); stock allocation remains8MiB aligned4MiB |
| Build string in b02 |VIDEO.VE.4.4-00068, PROD; binary string only, not a live version or an HFI4.x claim |

The phdr1 p_offset is0x1000 in the described ELF, while its duplicate payload begins at byte212 in the concatenated MDT. Do not use monolithic ELF p_offsets to seek within the compact MDT or an individual split file. Use original program-header indices for b02–04, not load-order indices.

## Concrete relative staging plan

`metadata.staging_plan` emits offsets only. It never selects or maps physical RAM, calls PAS or writes firmware. It requires both metadata duplicates and all load splits, keeps authentication/load qualification false, and reports:

1. In an independently reserved8MiB/4MiB-aligned region, copy the complete unchanged6812-byte MDT at offset0 for trusted init_image. Stock `pil_init_image_trusted` stages MDT at its allocated region start, which later segment copies overwrite only after init_image has returned.
2. PAS memory setup uses the image extent0x500000, not a guessed8MiB firmware length or the compressed partition size.
3. Copy b02 at offset0, length928492.
4. Copy b03 at offset0x100000, length29456; zero-fill offset0x107310, length4099312.
5. Copy b04 at offset0x4ff000, length32. Preserve original signed bytes; no patching, decompression, rebasing of metadata words or removal of opaque certificate material.
6. Establish the target mapping/cache visibility contract, then trusted auth/reset. The initial diagnostic immediately requests trusted shutdown; no SYS_INIT, queue publication, decode session, display or software fallback.

The real-data result is `outputs/venus-retus-layout-and-stage-plan.json`. It has no chosen physical base and execution remains disabled.

## Memory reservation review

The exact stock allocation range is0x80000000..0x90000000. Existing River patch0205 places0x81800000..0x91400000 in its broad firmware/GPU exclusion and still manages the earlier0x80000000..0x81800000 as XNU RAM. Therefore **there is no source-proven free Venus8MiB region simply available in the stock range**. A firmware hole is not a free pool; it contains GPU, TZ, modem, ADSP, WCNSS and splash allocations.

The next native change needs an explicit boot-chain reservation carved out before XNU free-list/physmap setup, plus proof that kernel, ramdisk, ADT/blobs, GPU and existing reserved ranges cannot overlap it. An aligned subrange below0x81800000 is only a candidate for this review, not an assigned address or permission to overwrite current RAM. The reservation remains excluded for the whole boot even after successful shutdown. Existing live FDT holes/source defaults alone are not proof of a new exclusive reservation.

## Resource and call lifecycle review

The exact board has two Venus GDSCs, VIDC core/core0/iface/bus clocks and interconnect votes. The PIL node adds crypto clocks and proxy votes. Keep shared crypto/bus/clocks under a common ownership/refcount contract; do not restore raw register snapshots over another owner's changes or disable a pre-existing vote. Bluetooth/charging/device scheduling belongs to the coordinator.

`vidc_3x/venus_hfi.c:__load_fw` initializes resources and powers Venus on **before** invoking the trusted subsystem loader. `venus_hfi_core_init` programs registers and allocates HFI queues only after firmware load. This supports keeping the first diagnostic outside SYS_INIT/session creation; it does not remove the need to prove boot-time DMA/IOMMU containment and interrupt ownership. Exact GCC/GDSC/SMMU adapters and the current native reservation are not implemented by these components.

Trusted commands are PAS9 init_image(1), mem_setup(2), auth_and_reset(5), shutdown(6), with separate transport return and secure result. On ARMv8 the source uses SCM_ARGS(2,VAL,RW), SCM_ARGS(3), SCM_ARGS(1), SCM_ARGS(1), respectively. Use the existing reviewed SMCCC argument/x6 continuation contract, not guessed register writes or a no-auth fallback.

`pas9_policy.h` is an unwired portable C decision component, not a kernel driver. It consumes one attempt only after all externally qualified prerequisites, emits a fixed phase sequence, accepts results only for the currently issued phase, preserves the first functional failure, and allows at most one shutdown. Before PAS, local failures release only resources actually acquired, clearing partially staged metadata when applicable. After a normally returned PAS failure, a single shutdown/deinit is required. After shutdown success it still requires confirmed memory access before clearing/unmapping owned staging and releasing owned resource references. It never returns reserved RAM to XNU.

A missing/unknown SMC completion, interrupted-call exhaustion, shutdown error or cleanup error quarantines resources and RAM. No retry, second SMC, clear, unmap or release is emitted. Existing `river_scm` bounds1024 interrupted resumptions, **not the duration of an individual secure call**; it also does not encode all completion-unknown cases in a typed result. This policy cannot interrupt a hung SMC or turn a host timer into secure cancellation. A native adapter and coordinator recovery boundary must resolve that before a live bounded diagnostic can be claimed.

Run `python3 tools/river-venus-intake/test_pas9.py /new/output-directory`:556 ASan/UBSan cases cover prerequisites, exact success order, transport/secure failures at every phase, unknown completions, cleanup quarantine, original-error retention, and foreign/late events. All operations are enums/results; no hardware adapter exists. The metadata suite now has625 synthetic cases, including duplicate-container refusal and relative-plan checks, plus the separate actual retail-file intake.

## Next source/build milestone and slot criteria

The concrete next milestone is a default-off PAS9 driver adapter with a reviewed boot-chain reservation and owned-resource mapping, connected to these tested relative layout and lifecycle components. First prove reservation exclusion/current payload nonoverlap, shared GCC/GDSC/crypto/bus ownership, no-session DMA containment/IRQ ownership, memory/cache/access after PAS, and typed SCM completion/recovery semantics. Compile and byte-audit that adapter through the coordinator; no native build was made here.

No live slot is ready from this commit. When those source/build artifacts exist, request **one** main-coordinated auth/start/shutdown-only slot, with immutable readback and no automatic retry. Pass requires exact intake identity, independently proved reservation, both init/setup/auth/shutdown returns success, confirmed stopped/access state, owned cleanup, intact retained RAM exclusion and baseline device/USB health. Any ambiguous completion or failed shutdown requires the pre-agreed coordinator recovery path; host success does not authorize another call. That slot proves authenticated firmware lifecycle only, not decoding or normal Safari playback.
