# Qualification-only ABL reservation slot

This source candidate is designed for one main-coordinated boot with an **unchanged existing kernel**. It does not include the separate XNU reservation delta, copy firmware, reserve/map/read/write0x80000000, touch PAS/GIC/IOMMU/ADC/charger controls, create HFI queues or start Venus. It reads the FDT ABL hands to the shim, compares declared memory and reservations with a proposed8MiB range, and writes one result into the shim's own copied ADT. Normal existing shim CPU/console/boot behavior is preserved; this is not a claim the entire existing shim is free of hardware operations.

Use the qualification-only `shim-abl-qualification.patch`, **not** `shim-reservation.patch`. The former applies to the pinned canonical video shim loader; it adds `venus_abl_probe.h` and two bounded hooks only. It makes no kernel change. Patch rebase onto a different shim must preserve that shim's reboot/pack handoff changes and rerun byte/source qualification. Never overwrite the coordinator's charging source tree. Exact artifact matching/build/sign/boot remain with main; no target build/device action was performed by this worker.

## Inputs and payload scope

`prepare_qualification.py INPUT_BOOT_OR_PAYLOAD OUTPUT_PAYLOAD` operates only on local bounded files, with no device connection. It requires a canonical final ADT in a SWEETXNU payload (or bounded Android header≤v2), adds a single zero64-byte `/chosen/RiverVenusReservationCheck` property, and preserves every unrelated property/segment/blob/bootarg. Its only pre-ADT header change is ADT size. It refuses an existing slot, noncanonical tree, unexpected trailing object or existing output. Repeating on the same source gives the same bytes/hash. It emits a payload, not a new boot image.

The host test used exact0377 image SHA2567d1d76f1abc47a8e2cdab7aafaa956a84a44fc7f3b4cbf7c751211af4a31da65. Its kernel destinations and topOfKernelData0x1b624000 avoid the proposed range. That is a reference test, not permission to assume another payload matches it. Main should use the selected known-good kernel/source, retain its original bootargs/reset path, build only this tiny shim, and verify the resulting payload/image delta. No APFS/native kernel build clone is needed for this qualification-only scope.

The supplied base DTB hash565413f7e12b5d00e4a97da6fe3a5f4656c22b8ca6592637a9b2047a0587a061 parses as316706bytes,6 fixed ranges,9 dynamic unassigned nodes,11748 tokens, no fixed collision with the proposal, and `/memory=<0,0>`: it cannot qualify live RAM. ABL's final FDT is the missing discriminator.

## Native probe bounds and record

`abl_probe.h` reads FDT header/structure/strings/memreserve only. Bounds:1MiB total,64 levels,2048 ADT nodes,32768 properties,65536 FDT tokens,128 memreserve entries; supported memory cell widths1/2. It checks extents, alignment, overflow, translated reserved-memory refusal and memory/reservation shapes. It includes all fixed reservation ranges conservatively regardless of status. It records unassigned dynamic nodes without treating them as available memory. No range is claimed merely because it is a firmware carveout or idle.

The parser is invoked once from `loader_find` on Silver. Existing Silver→Gold transfer barriers publish the result before `loader_boot` uses it. A malformed/unsupported FDT is refused before the old unbounded chosen parser; a complete parse with insufficient RAM declaration/collision still boots normally and exports a negative result. Bounds rely on ABL supplying a valid FDT pointer for its initial header, as the existing shim already requires. They cannot make an arbitrary invalid physical pointer safe.

The ADT walker validates the entire copied tree before the only added write. It requires one zero64-byte slot under a root-child node named chosen, then fills it once. Missing or nonzero slot is not overwritten; a console warning is emitted and normal boot continues. No source FDT or other ADT field is written. Record fields are16 little-endian u32:

|Word|Meaning|
|---|---|
|0..2|magic0x56525331/version1/bytes64|
|3|parse status0complete,1header,2structure/bounds; inspect word13 too|
|4|FDT total bytes|
|5|one declared memory interval covers proposed range|
|6..8|fixed range count/fixed collision count/dynamic unassigned count|
|9|bounded token count|
|10..11|proposed base0x80000000/size0x800000|
|12|memreserve table count|
|13|full parse complete|
|14|declared geometry matches: complete + RAM covers + no fixed collision|
|15|actual RAM reservation installed: always0|

**Geometry match is not exclusive ownership, a reservation, protection verification or PAS permission.** Unassigned dynamic resources and firmware contracts still need review. The marker's provenance depends on the matched source/image/boot record, not cryptographic self-authentication.

## Bounded readback and slot request

`read_abl_marker.c` is a root-only source helper that looks up exactly `IODeviceTree:/chosen`, reads exactly the named property once, validates64-byte markers and emits fixed JSON. No recursive registry walk, sysctl probe, control or retry. It has not been compiled/signed for iOS here; main can use the same proven framework/toolchain/signing approach as its pack-marker helper. Root access and actual IORegistry export remain device qualification points. Missing/zero/wrong-sized marker is failure to recover evidence, never permission to repeat a boot. A process deadline is a host runner requirement, not guaranteed by the single IOKit call.

The justified first slot is **qualification-only**: one matched shim + added zero ADT property + unchanged qualified kernel, one cached marker read, cleanup and coordinated return. No firmware/PAS/IRQ/IOMMU work in that slot. Pass for the probe means the record is present, complete and consistent with the matched boot; a negative geometry result is still useful evidence. Progression toward a reservation requires declared coverage/no collision plus independent resource review; it does not authorize authentication. Baseline reboot, USB/SSH, UI health and return remain coordinator-owned pass/fail checks. Do not combine with authentication: the live FDT result is a prerequisite for reviewing the subsequent reservation.

## Host tests

`test_abl.py` uses the exact base DTB and exact0377 ADT, every truncated extent, independent synthetic RAM/`reg`/memreserve collision fixtures, complete-tree-before-write checks, one-slot-only mutation and repeat refusal.326809 cases pass ASan/UBSan; preparation is deterministic and unrelated payload prefix/ADT properties are preserved. No native target build or live marker recovery is claimed. `build_qualification_candidate.py` regenerates the inactive delta without touching either source/build tree.
