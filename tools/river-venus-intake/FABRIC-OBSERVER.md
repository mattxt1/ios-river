# Fixed VIDC MODE/BIMC BKE observer with held-clock admission

`river_venus_fabric_observer.h` provides one controller-only capture function
and a root cache-readback node. It does not establish clocks or add any bus,
RPM, GDSC, SCM, SMMU, NoC mode or BKE writes. No hardware/device/native kernel
build was used in this worker. Main owns its current GCC/parent test and retry.

## What ordinary reads are supported

Exact Motorola18d8f304 `noc_set_qos_mode` reads the MODE control register as
part of normal RMW. `set_bke_en` reads BKE and returns without a write when the
requested bit already matches. Neither source path treats these words as a
FIFO, read-to-clear status or destructive latch. With valid access/power, the
specific read locations are:

| Word | Source address calculation | Physical address |
| --- | --- | --- |
| Venus private MMSS NoC qport8 MODE |580000+7000+8*1000+c |0058f00c |
| Shared SNOC_BIMC2 qport4 BKE |400000+8000+4*4000+300 |00418300 |

Their configuration access belongs to the MMSS/BIMC fabric, not the Venus
wrapper. A proved GPLL0 lock/AP vote, CX/XO rail floor, parent ON,114.29MHz
RCG or Venus core/AHB/AXI branches does not establish these fabric clocks.
Conversely this observer does not require starting Venus firmware or globally
restoring SMMU configuration just to read fabric controls.

The source fabric nodes declare paired bus_clk/bus_a_clk resources:
SYSMMNOC via RPM clk1/id2 and BIMC via clk2/id0. These are shared RPM framework
voters, not the private Venus GCC CBCRs. No passive hardware rate query is
implemented by this SMD clock backend: get_rate_fn is absent, is_enabled uses
software prepare_count and handoff sets INT_MAX before preparing/voting.
Boot display activity or raw PLL bits cannot be converted into a fabricated
both-context kHz baseline.

## Exact implemented admission route

The capture API reuses the existing canonical `ri_venus_rpm_native` owner. It
asserts existing ri_rpm_lock ownership; caller keeps that lock and real clock
leases for the whole capture. The owner must be current, registered, owner- and
baseline-qualified, not failed/poisoned; the shared transport must be ready with
boot ACK mask3 and a valid nonwrapped allocator. These flags are an interface
contract, not self-proving evidence: coordinator must establish its current
source/boot/owner lifetime, no transport reset and no overwrite/suspend risk.

All four held acquisition records must be present, with no release attempted:

| Exact resource/key | Context | Sufficient fixed-PIL phase floor |
| --- | --- | --- |
| type316b6c63,id2,RATE007a484b |ACTIVE0 |19000kHz |
| type316b6c63,id2,RATE007a484b |SLEEP1 |19000kHz |
| type326b6c63,id0,RATE007a484b |ACTIVE0 |38000kHz |
| type326b6c63,id0,RATE007a484b |SLEEP1 |38000kHz |

Each record must either have the exact physical ACK/result and issued ID below
the current allocator, or be a held BORROWED record equal to an independently
qualified baseline. A Linux local buffered sleep success, pending/released
record, failed request, unknown baseline, historical boot ACK or only ACTIVE
proof cannot pass. The helper reads owner metadata only; it never requests,
raises, lowers or releases a clock. No new counter, handshake or floor appears.

19/38MHz are sufficient floors derived from the selected fixed PIL304MB/s
future phase, not a claimed silicon minimum clock frequency for a four-word
configuration read. A separately proved existing configuration-clock owner
could admit an active-only read if it genuinely holds prepared/enabled access
and prevents sleep/overwrite for the interval. That requires its actual source,
current lifetime and power guarantee; no arbitrary override/bypass is provided
here. In the absence of either proof, do not map/read these registers or change
shared clocks to make this diagnostic run.

## Native integration and no-write borrowing path

The isolated patch adds one header/include immediately after the existing
river_venus_rpm_native.h. It adds no controller trigger. Main can call:

```
/* Inside the admitted controller interval, with ri_rpm_lock already held. */
struct ri_vfo_proof proof = ri_vfo_floor_proof_locked(&existing_owner);
if (proof.mask == 0xf)
    phase = ri_venus_fabric_capture_locked(&existing_owner);
/* Keep the real clock/port owner interval until the caller finishes. */
```

The metadata preflight itself makes no register observation and does not consume
capture. An explicit capture with insufficient proof caches GATED before any
map/read. It cannot later retry after new evidence appears in the same boot.
A qualifying first capture maps only the two needed16KiB pages through existing
ri_map and reads MODE/BKE twice, exactly4 MMIO words. Two equal passes yield
COMPLETE; a change yields CHANGED. No wrapper/clock/SMMU register is sampled.
Mapping failure is cached and the permanent map budget is at most32KiB. There
is no poll loop; an individual physical access must still return. No exception
probe or ability to survive a bad access is claimed.

COMPLETE with exact MODE2 and BKEbit0 clear reports inherited_compatible=1.
This is useful geometry for an inherited no-write episode, not ownership.
Under the same first-capture live interval, an independently owned private port
can be represented by the existing NoC provider's BORROWED state (held, unchanged,
baseline MODE2/current BKE). That requires the controller's real port owner and
ongoing fabric leases. Do not create a live lease from the later readback string
or a capture taken in an earlier owner interval. The inherited path neither
writes MODE/BKE nor changes clocks; cleanup releases only software references.
If MODE/BKE does not match, stop. This observer never invokes the0→2 provider.

## Readback and recovery

`debug.river_venus_fabric_observer` is root/read-only with a fixed512-byte buffer.
It NEVER triggers capture. Before the controller calls capture it returns
phase=not_triggered from a separate immutable string. During capture it returns
EBUSY. After capture it replays the immutable cached line; copyout failure or
lost SSH cannot cause another map/read. Writes, nonroot callers and length
probes are refused. No reset/retry MIB exists.

Numeric phases are1 GATED,2 MAP_FAILED,3 CHANGED,4 COMPLETE. gate_reason1 means
owner state unqualified;2 means incomplete sufficient floor proof. floor_mask
bits0..3 denote SYSMMNOC active/dual and BIMC active/dual. Each two-bit field of
floor_kind_mask is1 exact ACK or2 qualified borrowed baseline. kHz fields are
acknowledged/owned logical floors, not measured physical rates. Raw first/second
MODE/BKE and map/read counts are bounded. port_ownership_verified and
resource_changes remain0 even for compatible geometry.

Main can stage one fixed reader for this cache after a controller capture and
compare an identical replay. A not-triggered/gated result is not permission to
issue clock votes or try register accesses by another route. Existing native
RPM and proven reset/return code are unchanged; main coordinates every slot.

## Validation

82 exact-native ASan/UBSan cases pass with strict mock maps/reads and fatal stubs
for any register write or delay. Cases cover all held-floor masks and ACK/borrow
combinations, each bad record, both owner/context gates,0-map refusal, map
failures, changed brackets, unprivileged/write/size guards, concurrent EBUSY,
copyout replay and unchanged input owner/channel state. Largest record is366/512
bytes including NUL.

The observer compiles strictly for arm64 with the exact0294/0298 and canonical
native owner declarations. A compile-fixture setter models the existing boot
initializer so the optimizer cannot reduce every path to ready=false. The
emitted object references map/read but no ri_wr/SCM/delay function, confirming
its actual compiled scope. That fixture is not shipped. Source proof pins the
ordinary-read semantics, resource IDs, no-rate-readback limit and exact two
addresses. Patch check/application and byte-exact header comparison pass.
