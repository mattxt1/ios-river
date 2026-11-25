# Pinned RPM saturated clock request: effective-rate qualification

A KHz-only request of2147484 (the exact normal stock INT_MAX-Hz handoff)
saturates both actual target clock tables in the pinned retail RPM. This
replaces the AP raw rate request; it does not preserve that raw number.
Under coherent normal stock resource state, fixed caps, valid table indices
and the normal programming path, the exercised firmware selection preserves
or raises the target and coupled rates. It preserves inherited AP max fields
and does not bypass the firmware's cap policy. No native owner, device action,
MMIO reader or clock request is enabled by this milestone.

This is a stronger, narrower result than the earlier loose uint32-table
bound. It supersedes the prior unresolved-table statement, without turning
archive analysis into live firmware attestation or a physical-clock test.

## Reproducer executes the firmware

qualify_stock_rpm_dispatch.py takes RPM_ELF, UNICORN_DIRECTORY and OUTPUT.
It verifies SHA256 ea18f7828917aa6af10f58cf6e7999bea363bd35c0f1e5369e9f0db3108fb605,
requires Unicorn2.1.4, maps only bounded emulator memory, and executes the
original Thumb bytes. Each call must return within50000 instructions. RPM
assertions and unmapped accesses fail the test. No instruction runs on River
and no firmware bytes are written back. The emulator's JIT needs permission
on this host; the first sandboxed probe stopped before RPM execution, then
the permitted host runs succeeded. No native kernel build is involved.

Exact hardware/source-programming, DDR pre/post notifications, physical
branch/source status, logging, locks and non-rate query formatting are
intercepted. Their results and successful electrical operation are not proved.
The rate selectors, actual plan lookup, KVP decoder, context slot dispatcher,
resource descriptor construction/validation, NPA aggregation and cap, and
BIMC→SYSMMNOC dependency requests execute their original instructions.

## Actual tables, not guessed MHz constants

Original DAL lookup0x3ff8 initializes the system-device0x02000145 property
handle. Original lookup0x1c04 resolves the named properties. These exact
lookups reproduce the static directory at0x1cd4c and pointer array0x91f20.

| Property | RPM virtual table | uint32 frequency words, Hz |
| --- | --- | --- |
| gcc_sys_mm_noc_axi_clk | 0x1e948 | 19200000,80000000,133330000,160000000,200000000,240000000,320000000,360000000,400000000 |
| gcc_bimc_ddr_ch0_clk | 0x92c54 | 19200000,100800000,211200000,278400000,384000000,422400000,556800000,672000000,768000000,806400000,844800000,931200000 |

The40-byte entries in both tables have zero version/eligibility words at+0x1c
and+0x20. The verifier checks every row and its zero-frequency terminator.
It also resolves four coupled auxiliary tables and checks their ordering and
eligibility words. These are compiled plans, not physical rate measurements.
The two BIMCClockPlans profiles at property0x9326c contain the same twelve
BIMC rates followed by zero. ClockBIMCMMNOCMap0x1ed58 maps the twelve indices
to nondecreasing19.2/80/80/160/160/160/240/240/240/320/320/360MHz SYSMMNOC demands.
AP master index0 resolves to APSS through0x9178c→0x1fa13.

## ACTIVE and DUAL/SLEEP dispatch

The static outer chain is the legacy req header's set word at header+0xc:
0xad84 loads it,0xad8a takes its low byte,0xad8e passes it to0x8214, and
0x828c/0x82d4 forward the set to0x8744. Original0x8744 adds one to the set and
uses the resulting kind1/2 in the master's two saved slots. ACTIVE set0 and
DUAL/SLEEP set1 are distinct stored contexts, not two independent AP clients.

Sixteen executed context cases cover two resources × current ACTIVE/SLEEP ×
requested set0/1 × inherited max field0/80000. They execute original:

* slot lookup0x91fc and set dispatcher0x8744;
* KVP translation0x7ad0, iteration0xfe14 and underlying buffer helpers;
* descriptor construction0x7ec4 and validation0x1824a/0x83e8;
* apply callback0x789c, the actual resource's aggregation plugin, and cap.

The current context applies immediately and reaches its cap; updating the
inactive context stores the exact request without changing the current rate.
The original dispatcher returns1/0 respectively; those are slice return
values, not the native ACK classification. The retained native transport's
exact physical reply matching remains necessary for each request.

Only KHz is present in each fixture's input KVP. The existing max word is
copied/preserved, not cleared, and runtime resource+0x34 cap stays unchanged.
This matters: sending a max key or constructing an entire replacement object
with a guessed limit would be a different operation and is not qualified.
The outer SMD receive loop, RPM master sleep/wake scheduling and electrical
programming are not emulated. The direct outer set forwarding above is a
static trace; current context slots in the tests are explicit fixtures.

## Aggregate cap and effective rate

288 additional original apply/aggregate/cap cases cover both resources,
both staging slots, six old AP values including raw INT_MAX and UINT32_MAX,
four peer values, and three fixed caps. Physical driver entry is intercepted
at this stage to distinguish capped demand from actual clock programming.
A smaller raw AP vote is not treated as a lower physical rate.

The pinned definitions0x91a00(SYSMMNOC) and0x91ab8(BIMC) have attributes4/5;
mask0x8, which bypasses the cap, is clear. Initialization0x2724..0x273e derives
definition+8 from the table maximum/1000; resource creation0x110ce..0x110e6
copies that to resource+0x34. At0x114e8..0x11512 aggregate is capped before
driver entry. Both actual table maxima are below2147484kHz, so increasing a
normal capped aggregate to saturation need not preserve a larger raw early
probe to preserve its effective selection.

The qualification assumes stock resource/selected-plan consistency before
the request and an unchanged cap during comparison. It does not prove a
rate for corrupted/inconsistent runtime state, bypassed cap attributes,
failed physical transitions or concurrent changes to policy. It does not
claim that a request overrules an inherited lower max/thermal policy.

## Real BIMC coupled driver

Forty-eight cases execute the full original0x2b1c driver, its0xd68/0xdcc
selection and0x3748 selector, then its actual NPA request of the mapped
SYSMMNOC dependency and SYSMMNOC's0x2d0c driver. Each starts from one of the
twelve real prior BIMC indices, one of the two profiles, and either no extra
SYSMMNOC AP vote or a saturated SYSMMNOC AP vote. Peripheral entrypoints are
intercepted, but no stub supplies a selected frequency or substitutes the
coupled selector's arithmetic.

The source selection result is BIMC931.2MHz. The four coupled clocks reach
APSS-TCU465MHz, MSS-Q6-BIMC-AXI465MHz, BIMC-GPU465.6MHz and APSS-AXI465MHz;
none is below its prior corresponding table row. The mapped SYSMMNOC demand
becomes360MHz. Its source selection holds/raises to360MHz without the extra
AP vote and remains400MHz with the saturated SYSMMNOC AP vote. A direct
SYSMMNOC handoff saturates its own table at400MHz. No counterexample was
found within these normal table/cap/context fixtures.

These are final selected values and emitted programming arguments in an
emulator. Physical rate changes, rail safety, DDR transitions and a running
clock governor still belong to the real stock RPM implementation. No output
here is evidence that this worker performed those operations on a phone.

## Concrete native handoff and remaining first-frame gate

This result supports reviewing a dedicated boot-only stock-handoff owner
using the existing serialized transport: clk1/id2 and clk2/id0, KHz key only,
2147484 in both physical sets. It should retain each exact-ACK result until
reboot, refuse updates/release/lowering, preserve all existing owners and
never send max/scaling-enable/QoS/clock-register writes. Partial or uncertain
publication remains retained and poisons that attempt; do not roll back to
zero or an unknown inherited raw value. This document supplies request
semantics, not an installed entrypoint or permission to perform a live test.

A rate request still updates a shared AP request cell. Another AP writer can
replace it later; an AP mutex only protects participants using that mutex.
The coordinator must establish actual native writer exclusion and current
stock provider/boot context for the retained interval. Matching runtime build
tags are provenance, not byte-for-byte attestation. The electrical and supply
provider's normal stock operation cannot be established by these hooks.

Most importantly, a successful saturated raw request is **not** an effective
minimum-rate measurement. The max-field80MHz cases stay capped at80MHz. Do not
fabricate19/38MHz physical floor records or bypass the observer's admission
from raw2147484 ACK alone. Either qualify a genuine stock prepared/enabled
fabric-access provider contract for this phase (separate from a nominal
minimum), or obtain source-qualified effective cap/access evidence. Keep
thermal/limit policy intact. This is now a specific provider/access gate,
rather than the previous unknown raw-ledger argument.

After that gate, the next useful coordinated hardware step is the existing
fixed MODE/BKE observation under the held provider, retaining inherited
mode2/BKE0 when actually observed. The worker does not request or run that
slot. HFI/PAS/SMMU/output bridge ownership stays with the coordinator. No new
generic clock model or duplicate first-frame bridge was substituted for the
remaining platform work.

Final report: outputs/venus-rpm-dispatch-final/report.json, outside git.
It pins the firmware and verifier hashes, actual tables, all16 context records
and48 coupled selections, the288-case count, hooks and explicit unqualified
physical/outer-loop fields. The reproducible source is the only executable
added to this repository; the emulator wheel and proprietary firmware remain
external local inputs.
