# Dedicated Venus nonsecure stream and DMA planning

`ns_stream_select.h` interprets supplied data only. `ns_dma_plan.h` validates a
constrained buffer plan and emits individual prospective leaf values into host
memory only. Neither reads MMIO, allocates pages, assigns a context, builds an
installed page-table hierarchy, invokes SCM, maps an IOVA, enables an IRQ, calls
PAS or submits HFI. There is no native observer or device entrypoint.

## Exact board topology and ownership

Pinned `arch/arm64/boot/dts/qcom/msm-arm-smmu-8953.dtsi` identifies APPS as
qcom,qsmmu-v500: base01e00000/size40000, TCU01ee2000/size20. It selects
qcom,skip-init, qcom,enable-static-cb, three-level tables and disable-atos.
The source does not declare dma-coherent. The exact implementation-definitions include
modifies KGSL only; it adds no APPS TBU child or override. Final live ABL
source/ownership comparison is still separate from this stock topology.

The exact binding says static-CB global space and some context banks are managed
by secure software; skip-init preserves other execution environments. The driver
reads valid inherited SMR/S2CR entries during handoff and retains translating
entries. Static `arm_smmu_alloc_cb` reuses a handed-off context; arbitrary free
context allocation is conditional on NOT static-CB. Generic free-bank/SMR/reset
logic therefore cannot be installed as a River native bring-up shortcut.

Before hardware configuration probing, `arm_smmu_device_cfg_probe` calls
`arm_smmu_restore_sec_cfg(smmu,0)`. On static-CB hardware this invokes
scm_restore_sec_cfg and checks both transport and secure result. Merely knowing
a GCC branch is on does not prove that IDR/global/CB reads are currently safe.
The context-format path also calls msm_tz_set_cb_format for static nonsecure
AArch64 domains (without a secure VMID). These services are separate from PAS9;
source availability is not authorization to invoke them or proof of ownership.

The powered dependency path requests declared bus resources, enables declared
regulators, prepares clocks, then enables clocks. This APPS source node names
iface gcc_smmu_cfg_clk and core gcc_apss_tcu_async_clk. Exact GCC source maps
SMMU_CFG_CBCR12038 and APSS_TCU_ASYNC_CBCR12018 to shared SMMU vote4500c bits12/1;
Venus TBU has CBCR12014/vote bit5. Status samples may narrow prerequisite state,
but cannot manufacture shared power/clock or secure configuration ownership.

## Nonsecure stream selection

Exact VIDC3.x pairs are800/01,807/00,808/07,810/01,828/01,82c/01,821/10.
The binding's second cell masks ignored SID bits. Their union is exactly:

800,801,807,808–80f,810,811,821,828,829,82c,82d,831 (19 SIDs).

The selector requires externally qualified board identity/powered read access,
a complete equal-bracket snapshot, ID0 stream matching, complete group count,
valid ID1 window/page/context counts and the exact40000 window geometry. It
performs no reads itself. It decodes the exact SMR valid/ID/mask and S2CR
TRANS/BYPASS/FAULT/CB fields without changing them.

Every required SID must match exactly one translating entry and the same valid
CB. Selected entries must cover only these19 source-defined SIDs; any wider
stream coverage is refused. A different valid translating SMR using that same
CB is also refused, even if its SID does not overlap the Venus set. This is a
conservative dedicated-context condition, stricter than claiming that any broad
inherited mapping belongs exclusively to Venus. A refusal needs source/ownership
analysis; it never grants permission to reprogram a static global entry.

No free slot or free context is chosen. On success the result is CANDIDATE with
context_owner_verified=false and mapping_allowed=false. Actual HLOS access,
secure format, ASID, TTBR/TCR/MAIR and all live domain owners are still unknown.
The model reports missing/overlap/non-translating/split/shared-stream/shared-CB
reasons explicitly. A CB label such as venus_ns is not an ownership observation.

429442 ASan/UBSan host cases pass, including200000 comparisons against the actual
extracted stock arm_smmu_find_sme relation and exhaustive source-mask coverage
across32768 SIDs. The port never allocates the free slot which the generic stock
matcher can return. The dedicated selector also rejects later duplicate matches,
where a first-match-only lookup could mask ambiguity.

## Proven IOVA pool and constrained buffer plan

Exact `vidc_3x/msm_vidc_res_parse.c` calls
of_property_read_u32_array(np,"virtual-addr-pool",(u32*)&cb->addr_range,2).
Only79000000/start and28000000/size are used: end a1000000, exclusive. Trailing
a1000000/c9000000 cells are ignored by this driver, not another inferred pool.
Setup creates the IOMMU mapping for that range and sets a secure VMID only for
explicit secure-context-bank nodes, then attaches the device. Protected900+
contexts are excluded from this component.

The pure DMA planner supports only an independently qualified NS AArch64 stage1
4KiB/39-bit configuration, with ID2 4KiB support. It requires a genuine context
owner, exclusive IOVA allocation, owned physical backing, quiesced DMA, explicit
leaf/cache policy and a table/cache/TLB contract. Every fact defaults false.
The selected raw snapshot alone cannot supply these facts.

Requests must be nonempty,4KiB-aligned, fit wholly in79000000..a1000000, lie
inside the caller's independently owned physical backing interval and fit the
qualified32..48-bit output address width. Overflow and unknown metadata refuse
without changing output. No physical range is selected automatically, no identity
mapping is inferred, and no use of the firmware reservation's spare tail is
assumed. Main's8MiB pmap exclusion is a separate fact from DMA-buffer ownership.

Prospective page leaves use exact stock S1 encoding with explicit readonly/RW,
privileged/unprivileged and normal NC/cacheable inputs. They encode nG, NOEXEC,
PAGE, AF and outer-shareable, with source MAIR indices0/1. No ARM_NS, upstream,
device-memory or coherent-walk policy is guessed. Output installed remains false.
`vnd_leaf` creates values only for pages within the plan and refuses an already
installed plan; it is not a page-table update or a DMA mapping operation.

100142 ASan/UBSan DMA cases pass, including200000 comparisons to the actual stock
arm_lpae_prot_to_pte plus arm_lpae_init_pte functions at first/last pages. All128
qualification combinations, output-width overflow, alignment, physical backing,
upper/lower IOVA boundaries and unchanged output on refusal are covered. Linux
permission constants in the mock are distinct named test bits; no Linux API flag
value is installed into native code. No cache flush or page-table install occurs.

## Concrete next native development gates

1. Compare final live topology with the pinned APPS source and identify the secure configuration and
   CB-format service ABI/target IDs from exact msm_tz_smmu/scm sources.
2. Establish an already-restored and powered read-access contract, or review an
   explicit active secure-configuration phase. Only then can main coordinate a
   fixed bounded IDR/SMR/S2CR capture. Readbacks must preserve other EEs and never
   clear faults, probe writable masks, alter SMRs/S2CRs or perform ATOS.
3. Run the selector on that complete stable snapshot. Resolve any broad/shared
   entry and exact CB owner before choosing a domain. No arbitrary free bank.
4. Integrate the owned CB's format/ASID and owned page-table memory with exact
   TTBR/TCR/MAIR/cache/TLB sync and fault/IRQ handling, leaving static global
   routing intact. These are actual native operations beyond this pure planner.
5. Admit owned DMA buffers and IOVA allocations, install the hierarchy and verify
   translation with a source-supported method before firmware can use HFI queues.
   Decode output/bitstream cache lifetimes and cleanup must be independently owned.

A passive source comparison is ready now. A new SMMU device observation remains
gated on secure read access and shared power dependencies; this milestone
requests no new live test or native build. Main alone coordinates any later slot.
