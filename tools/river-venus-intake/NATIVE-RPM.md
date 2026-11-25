# Native Venus RPM adapter on existing0377 transport

Subsequent exact SMMU and pool source resolution is recorded in `NS-DMA.md`.
It supersedes the earlier missing-base/parser statements below; secure read
access, static CB ownership and actual mappings remain unqualified.

The earlier source-only RPM work missed two existing native implementations.
Exact0377 patch0294 validates the v0 `req`/`msg#` reply envelope and consumes only
complete well-framed responses for an exact request ID. Patch0298 serializes
bootstrap and requests with `ri_rpm_lock`, validates item18/342 layout and FIFO
capacity, shares IDs beginning0x52490001 and gates runtime clients on both boot
ACKs. These are reused, not replaced by a new channel, counter or generic decoder.

Retained evidence is
`/Users/matttyson/Developer/Codex/2026-11-12/get-the-latest-from-my-ios-2/work/audit-device-validation/boot-678e917-usb.log`.
Lines2139–2141 report exact ACKs for IDs1380515841/1380515842 and ready1/mask3.
This is historical hardware evidence for the native mechanism, not a fresh
observation of the currently retained device state. `verify_rpm_native_sources.py`
hashes it alongside exact patches and vendor sources. Patch0299 also serializes
its active/dual ADSP requests using the same helper and lock. This closes the
previously reported missing v0 envelope/channel/ID mechanism for this adapter.

## Actual isolated integration

`xnu/candidates/river-venus-rpm-native.patch` adds one include immediately after
`river_rpm_transport.h` and one new private header. It changes no0294/0298 code,
boot/client owner, readiness or boot ACK policy. The only shared state it updates
when explicitly called is the existing request ID allocator, under the existing
lock. There is no new entrypoint/sysctl, mapping, initialization, bootarg or
registration; merely compiling/inserting it causes no hardware access. It is
inactive and unnumbered. The patch applies to the saved exact0377-derived source
SHA76542e6c371c982c2cb5e7abdf607b9d68677228506fd4cb585e4acc8dd16d35;
main must check the one include against its retained reservation source.

Four fixed clock targets use0298's existing4-byte KVP helper unchanged. Exact
`clock-rpm.h` pins RATE key0x007a484b, the HWIO header pins clk1/clk2 types and
IDs, and the GCC clock definitions select those resources:

| Target | RPM type | ID | Value |
| --- | --- | --- | --- |
| PCNOC |0x316b6c63 |0 |uint32 kHz |
| SNOC |0x316b6c63 |1 |uint32 kHz |
| SYSMMNOC |0x316b6c63 |2 |uint32 kHz |
| BIMC |0x326b6c63 |0 |uint32 kHz |

The8-byte bandwidth extension uses the same lock, readiness, allocator, ring
layout and exact reply consumer. It emits one64-byte SMD packet:20-byte SMD
header,28-byte v0 request,16-byte KVP. The SMD payload length is44, request
length36, data length16 and KVP width8. Bytes/s is transmitted without narrowing
to32 bits. `msm-bus-board.h` pins bmas0x73616d62, bslv0x766c7362 and BW key0x7762.
Only remote nodes on the pinned routes are admitted: masters86/29/76 and
slaves115/45/104/0. AP-owned Venus master9, crypto master23, BIMC2 master108 and
slave137 are deliberately not remote-vote targets. Their local QoS/clock work
remains outside this helper. The8-byte helper itself checks this allowlist;
a caller cannot use it for a regulator or an arbitrary bandwidth resource.

Both helpers send set0 ACTIVE or set1 SLEEP physically and wait for an exact ACK.
This matches the existing native0299 usage; it differs from Linux's local
sleep-buffer API. `RI_VRPM_ACK` therefore denotes a correlated physical reply
for the particular context. It must not be confused with BUFFERED_LOCAL from
the separate stock-style offline component. Physical set1 modifies the RPM's
sleep resource state; it neither enters suspend nor proves a wake path.

## Admission and failure behavior

The adapter takes already mapped/qualified SMEM, aux and IPC pointers; it never
maps, reopens, purges or bootstraps the channel. Every request asserts ownership
of `ri_rpm_lock`. A future native owner must actually qualify complete graph
aggregation, inherited baseline values in both contexts, floor clocks, QoS and
all shared writers before setting registration/qualification fields. A boolean
or ready1 cannot discover those facts. Unknown baseline values must remain
unavailable; zero-filled storage is not a baseline observation.

The wrapper checks the exact layout/readiness before a first attempt. A fixed
target/context can acquire once and release once. Acquisition cannot lower the
qualified inherited baseline. Baseline-equal acquisition is explicitly borrowed
with no request publication. Release requires a held acquisition, independently
confirmed quiescence and exactly the baseline value. Borrowed releases perform
no request.32-bit clock overflow, bad targets/contexts, missing qualifications,
changed replay values and unconfirmed releases are refused.

The first attempt is consumed before transport side effects; the requested
value, original native transport result and request ID are retained. Identical
replay returns that immutable first result before descriptor/ring reads. It
cannot send again after a lost copyout or later channel change. Source-level
cache reads are available to a future guarded readback; no user readback API is
installed by this patch.

Within these exact native helpers, request_id0 means no ID was allocated and no
FIFO/control request was published. Such a failure is NOT_SENT, prevents further
acquisitions, and allows baseline release of earlier confirmed acquisitions.
Any nonzero-ID failure is an issued operation: a negative reply is NACK; lost,
malformed or timed-out response is UNCERTAIN. Either poisons the entire Venus
provider, retains all records/known leases and prevents every subsequent native
acquire/release. No rollback or retry follows an uncertain outcome. `held` marks
confirmed leases; possibly effective unknown operations remain represented by
the consumed record and poisoned provider, not by an invented confirmed lease.

The extension inherits0298's500 TX-space polls plus500 ACK polls at1ms delays;
there is no unbounded new loop. Actual MMIO must still return; these are operation
budgets, not proof of a hard wall-clock limit. Existing transport callers and
failure policy are unchanged. The extension does not clear global ready state
or silently mutate audio/WCNSS ownership after a Venus failure.

## Verification

5674 ASan/UBSan cases compile the exact0294/0298 code with the new native header
against strict mocked MMIO. All256 ring starts, both contexts and all11 targets
are checked byte-for-byte, including a bandwidth value above4GiB/s. Cases cover
wrap/capacity, stale/exact/NACK replies, delayed ACK, channel loss, prepublication
failure versus unknown outcome, baseline borrowing/restoration, quiescence,
failed-release retention, forbidden targets and immutable no-read/no-write replay.
Both existing0294 reply and0298 transport regression scripts pass unchanged.

A freestanding arm64-apple-ios strict compile includes the untouched actual
AArch64 barriers and0294/0298 dependency context plus an emitting call into the
new provider. It produces a native object with no SDK/libc dependence. This is
not a full XNU link/build, and no runtime qualification of the new8-byte command
or clock/bandwidth resource votes is claimed. Isolated patch check/application
and byte-exact header comparison pass. No device access/native build tree used.

## Passive qualification versus active test gates

| Phase | Can be qualified without enabling Venus | Additional gate before active use |
| --- | --- | --- |
| GDSC | Ordinary GCC reads at parent184c018/core0184c028 are source-proven. Compare PWR_ON, SW_COLLAPSE and HW_CONTROL with existing clock samples; bracket changes. Main's GDSC sequence component remains separate. | Actual shared domain ownership, dependencies, hardware-control policy, finite transition/rollback, and clock availability; an ON bit does not identify an AP/TZ/HYP owner. |
| Physical RAM | Main already proved512 excluded/0 pmap-valid with both neighbors valid on E81A518A. | Firmware/HFI buffers need physical/cache visibility and secure-access restoration contracts. Excluded RAM does not imply a usable IOVA. |
| IOVA / SMMU | Source VIDC NS context has seven exact SID/mask pairs and declared pool cells. Source/ABL comparison and bounded mask-overlap checks are useful without SMMU access. | Exact included msm-arm-smmu-8953.dtsi and active driver must pin base/version, clock/rail dependencies, readable registers, existing context/stream ownership, page granule and read-only observation semantics. Do not read powered-off/secure context banks or infer identity mapping. |
| RPM | Existing native bootstrap, shared lock/IDs and exact ACK mechanism are source/retained-evidence qualified. New adapter can be compiled with no execution. | Complete route/clock/QoS/inherited-vote owner and per-context policy must admit specific values. A successful transport ACK is not a bus-ready or regulator-ready observation. |
| IRQ / DMA / PAS | Source pins VIDC SPI44 (INTID76); no new handler or interrupt write is made here. | No in-flight Venus activity, correct interrupt containment/ownership, SMMU/DMA policy and cache/secure lifecycle before PAS9. Native provider testing is separate from auth/reset; neither is authorized merely by passive reads. |

The NS source pairs are800/01,807/00,808/07,810/01,828/01,82c/01,821/10.
The pool cells are79000000,28000000,a1000000,c9000000. These must be parsed by
the exact VIDC resource/allocator code rather than treating every cell as a
physical carveout or silently clipping an interval to32 bits. Protected900+
contexts are separate and are not candidates for this nonsecure diagnostic.

A combined passive slot is defensible only after read addresses/ownership can
be proved for each proposed observation, with immutable fixed output and no
wrapper/SMMU control. If the SMMU dependency is unresolved, keep its result
explicitly unavailable and use source-only comparison instead. A later opt-in
active provider slot needs specific admitted votes, baseline/ownership evidence,
a complete cleanup-or-quarantine plan, bounded cached readback and main-owned
recovery/return. This adapter alone requests no new device or build slot.

Stock clock handoff is a separate possible policy decision, not a readback:
`clk_rpmrs_handoff_smd` assigns INT_MAX software Hz for nonbranch clocks. It does
not discover an inherited RPM vote. Any explicit retained-for-boot platform
floor based on that stock policy needs coordinator review as a different owner
contract; this adapter does not silently substitute it for qualified baselines.
