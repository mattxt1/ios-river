# Small VIDC-only AP fabric provider

`vidc_noc_provider.h` implements a fixed-register callback-backed Venus NoC
BYPASS episode. `vidc_fabric_plan.h` implements the corresponding fixed PIL
clock/data plan using existing checked aggregation code. Neither installs a
native MMIO adapter, entrypoint, mapping, RPM request, GDSC operation, SMMU
operation, PAS or firmware start. There is no device observation in this worker.
They complement the coordinator's existing RPM and parent/GCC code.

Main reports both fixed secure availability queries supported on kernel
7FD8B572-C6C9-3391-A8E0-28C14BBE99FB with active restore/format and SMMU-MMIO
flags0. This closes service availability only; it does not grant global APPS
configuration or context ownership. The new component therefore works on the
separate AP fabric prerequisite, not a global SMMU operation.

## Exact source behavior

On pinned Motorola18d8f304, mas_venus is AP-owned graph master63 on MMSS NoC,
qport8, bus width16 and QoS mode BYPASS. The graph path is Venus→SNOC_BIMC2
slave10046→master10045→EBI512. The MMSS fabric base is00580000, base-offset7000,
port stride1000. `NOC_QOS_MODEn_ADDR` adds0xc, giving0058f00c for Venus port8.

Exact `msm_bus_noc_qos_init` skips priority and bandwidth setup for BYPASS and
calls `noc_set_qos_mode` with mode2. That setter writes the MODE low-bit field
and issues a write barrier. `msm_bus_noc_update_bw_reg` returnsfalse in BYPASS:
a new AB/IB request does not itself program NoC bandwidth/token registers.
A future VIDC-only backend does not need a generic global NoC initializer.

The downstream AP-owned SNOC_BIMC2 master uses BIMC qport4. Exact BIMC BYPASS
calls `set_bke_en(...,false)`. Its source formula gives BKE register00418300:
00400000 +8000 +4*4000 +300. Bit0 clear means BKE disabled/bypass. This bridge
also carries at least JPEG and CPP, so it is not an exclusively Venus-owned
control. The new provider reads it only and refuses if it is enabled. It never
writes that register or copies a shared BIMC initialization routine.

## Narrow NoC episode

The caller must independently prove the exact board/map, exclusive ownership of
Venus qport8, held fabric/configuration clock resources, quiesced DMA and
serialization of other fabric writers. All admission fields defaultfalse.
A source label or a passed boolean cannot prove current hardware ownership.
No register is read if those prerequisites are absent.

The first acquisition consumes one observation. It saves MODE/BKE, requires
BKE bit0 clear, accepts only a MODE word exactly0 or2, and brackets both values
before changing anything. Unknown upper MODE bits and limiter/regulator modes
are refused rather than reconstructing their accumulator/history state.

MODE2 is borrowed without writes. MODE0 can be changed to2 with one ordered
write and readback, while rechecking inherited BKE. All writes are constrained
to0058f00c; callback mocks reject every other write address. Priority, BW, SAT,
BKE, health, clock, power and translation registers are untouched. A callback
must preserve the source ordering/completion semantics; no native callback is
installed here.

Release needs independently confirmed DMA quiescence. A borrowed mode needs no
hardware release. An owned0→2 transition verifies MODE2 and unchanged BKE, then
restores exactly MODE0 and checks it. It does not reinitialize any other register
or release someone else's clock/power vote. Limiter/regulator baselines are never
admitted. Successful release closes this episode; acquire cannot reactivate it.

Identical in-progress acquisition/release requests return the saved result
without new observations. A clean prewrite read failure/change or enabled shared
BKE produces a fixed failure with no writes. An uncertain write, postwrite
failure/change or failed release poisons the state and permits no rollback or
retry. `vnp_retain_dependencies` is true for either a confirmed held episode or
any poisoned/possibly-effective operation, even when no confirmed lease can be
claimed. The coordinator must retain those dependencies and recover explicitly.
There are at most6 acquisition reads/1 write and4 release reads/1 write, with
no polling loop. Bounded operation count cannot make a stalled physical MMIO
transaction return; proven access/power remains an admission condition.

100092 ASan/UBSan cases pass. The actual stock NoC init/mode/update functions
show precisely one MODE write and no priority/BW calls for BYPASS. The actual
BIMC BKE helper confirms the address/bit interpretation in mocked memory. Cases
cover all admission flags/modes, unknown bits, shared BKE refusal, changed
brackets, read/write uncertainty, no-I/O replay, quiescent restoration and
100000 randomized high BKE words which remain untouched.

## Clock and remote bandwidth plan

PIL's fixed vector is63→512, AB0/IB304000KBps =304000000 bytes/s. Both contexts
are requested. Exact four path nodes have widths16/16/8/8, one aggregation port,
LEG scheme and fabric utilization153. The existing checked node arithmetic
computes max IB and sum AB separately; fabric clocks are then the maximum node
rate, not a sum of all node IBs. With no other demand this yields:

| Fabric | ACTIVE | DUAL/SLEEP |
| --- | --- | --- |
| SYSMMNOC |19000kHz |19000kHz |
| BIMC |38000kHz |38000kHz |

These are added-demand minima, not unconditional wire values. The planner
requires complete shared ownership/state, source-qualified LEG metadata and
known inherited floor votes. It takes existing totals for each of the four
path nodes in each context (excluding this new client), separately aggregated
max clock demand from every other fabric node, and inherited per-context kHz
floors. It computes each path node with the existing `bus_aggregate.h` helper,
takes the actual stock fabric maximum, rounds Hz upward to kHz and never goes
below qualified floors. Unknown state or overflow leaves output unchanged.

Because the new client's AB is0, remote EBI's sum AB remains the known existing
sum; it must not be replaced by304MB/s or silently reset to0. The plan supplies
that aggregate separately. It issues no remote vote. The coordinator's existing
native RPM provider should consume admitted SYSMMNOC/BIMC and EBI values; this
component duplicates neither its wire transport nor parent/GDSC behavior.
Output installed staysfalse.

100011 ASan/UBSan cases pass, including100000 comparisons against extracted
stock node LEG arithmetic and `msm_bus_agg_fab_clks`, with active/dual, competing
node demand, inherited floors, unknown metadata and overflow. A strict
freestanding arm64 compile emits both the NoC provider and fabric planner with
callbacks only. The only change to shared aggregation code is a KERNEL include
guard so existing kernel types can be used; arithmetic is unchanged.

## What the coordinator can use next

The source proof pins both addresses, the local/shared boundary, exact stock
BYPASS traces and the per-context demand calculation. The NoC provider is usable
once the specific port/configuration access and fabric leases are independently
admitted. A read-only baseline would reveal whether MODE2/BKE0 can both be
borrowed; this document does not authorize or trigger that observation.

If BKE is enabled, stop at SHARED_BIMC_OWNER_NEEDED: a dedicated VIDC episode
must not take over JPEG/CPP's shared controller. If inherited fabric state is
unknown, keep the planner unavailable. CX384/XO floor borrowing does not reveal
SYSMMNOC/BIMC clock votes or EBI aggregation. A separately reviewed explicit
platform handoff/floor policy could supply a new owner contract, but is not
silently substituted here.

The SCM crypto PCNOC/SNOC/BIMC1 path is also separate; this VIDC-only component
does not qualify its fixed-priority ports or declare PAS/HFI readiness.

Safe static-CB observation remains a distinct gate: supported services do not
prove APPS secure config is already restored/readable. No global SMMU restore,
format, mask probe or context programming belongs to this small local NoC
provider. Main owns all live access and any future opt-in test/recovery slot.
