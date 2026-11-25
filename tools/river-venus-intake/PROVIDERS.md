# Isolated Venus resource providers after live RAM qualification

The coordinator reports kernel E81A518A-2782-3723-A081-6C69639A09F8 qualified the
paired8MiB reservation:512/512 pages excluded,0 pmap-valid, both adjacent pages
valid. `accept_reservation_evidence.py` independently validates the saved scalar
record and byte-identical GCC replay, hashing them without any device access.
This advances RAM exclusion; it does not prove secure mapping/cache restoration.

The saved GCC result has Venus CMD80000000/CFG0 and branch OFF bits on all four
Venus branches. Crypto CMD0/CFG113, votes1e407, core4ff0/AHB20008000/AXI0.
`clock-local2.c` defines branch-state maskf0000000, ON0 and NOC_FSM_ON20000000.
Thus crypto samples match the accepted ON encodings; all three AP crypto votes
are set. These are observations of inherited state, not a live clock lease or
proof that GPLL0 is currently800MHz. There is no new diagnostic/device action.

## Crypto proxy register provider

`crypto_vote_provider.h` is a concrete callback-backed provider with a strict
fixed GCC offset allowlist, exercised with mocked I/O. No native adapter,
sysctl, bootargs or automatic initialization is installed. Its registration
requires independent proof of all-writer serialization,80MHz parent/rate,
bus readiness and GCC mapping. Merely setting these fields does not prove them.
The caller holds the shared provider/register lock across each entire operation.

The provider reads CMD16004/CFG16008 and rejects configuration-update/dirty
bits or a source/divider/MND field different from113. The source frequency
entry is GPLL0/10 at80MHz; a separately qualified GPLL0 parent remains necessary.
It never writes CMD, CFG, rate, PLL, GDSC or Venus registers. Writes can target
only APCS vote45004. Exact stock maps AHB/AXI/core to bits0/1/2.

Registration retains the baseline low three vote bits. Acquisition preserves
unrelated bits with the normal stock locked read/modify/write, adding missing
low bits only. It checks vote readback and polls CBCR16024/16020/1601c, accepting
the full stock ON or NOC_FSM_ON encoding. Each branch has at most500 iterations
and1us delays. Callback execution must itself be bounded; an operation-count
budget cannot make an unresponsive hardware bus return. Nested owners share
references; duplicate or non-single-bit owners are refused. With the captured
baseline7, compatible acquisition and final release perform zero vote writes.

Last release requires independently confirmed quiescence and retains every
baseline vote. It clears only the low bits added by this provider, preserving
all unrelated current bits. A changed owned vote, readback error, timeout or
unknown write result quarantines the provider, retaining known/possible state.
There is no automatic retry or compensating hardware mutation after ambiguity.
No register value grants permission to clear another subsystem's inherited vote.
Existing0229 direct writers must be migrated before registering this provider.

356 ASan/UBSan host cases cover every baseline0..7 and owner bit, all admission
facts, CFG/CMD field checks, nested owners, I/O failures, ambiguous writes,
readback mismatch and each stuck branch. Strict mocks reject all other offsets.

## Source-resolved bus routes

`bus_routes.py` reads only the pinned MSM8953 graph and exact ID header, resolves
directed shortest routes with declared blacklists, and refuses missing,
ambiguous or cyclic candidates. It is a source comparison tool, not a live graph
owner or a replacement for stock route registration.29 graph/source fixtures
validate these routes and malformed/ambiguous inputs. Full node/fabric metadata
and source hashes are emitted to the report.

| Graph path | AP ownership and RPM identity |
| --- | --- |
| Venus63→SNOC_BIMC2 slave10046→SNOC_BIMC2 master10045→EBI512 | First three nodes AP-owned. Declared master9, slave137, master108 are not destinations for direct RPM votes on these AP-owned nodes. EBI is remote slave0. |
| Crypto55→PCNOC_INT1(10013)→PCNOC_SNOC slave10011→master10010→SNOC_BIMC1 slave10026→master10008→EBI512 | Crypto master AP-owned, RPM identity23; remaining intermediate nodes remote. PCNOC_INT1 has RPM master86/slave115, then slave45, master29, slave104, master76 and EBI slave0. |

Fabric clocks are paired `bus_clk`/`bus_a_clk`: sysmmnoc for Venus's MMSS path,
bimc for its final master/EBI; crypto additionally needs pcnoc and snoc. The
GCC source defines shared clock voters for these clocks. They are not Venus
CBCRs. Matching DT fabric nodes have no bus-gdsc-supply/bus-a-gdsc-supply;
`msm_bus_of_adhoc.c` uses an empty regulator name when these properties are
absent. This is a source-default fact, not proof of final live overlays or that
all underlying RPM clock rails are independent of voltage policy. No arbitrary
regulator vote is fabricated. PCNOC's extra QoS clock also needs shared ownership.

`flush_bw_data` sends node sum_ab as an eight-byte RPM bandwidth KVP for remote
nodes. AP-owned ports follow the local NoC/BIMC QoS path instead. Stock fabric
clock flushing separately rounds/sets the aggregate rate and enables/disables
its clock and declared regulator. Fixed versus bypass QoS is source-defined;
a raw graph ID/IB is not a valid RPM request. Resource ID mapping, QoS clock
ownership and correlated ACK outcomes must all be implemented by a native backend.

## Fixed client and aggregation implementation

`bus_provider.h` implements two dedicated stock client requests, retaining
references across nested users. Graph IDs are63→512, AB0/IB304000000 bytes/s for
PIL9;55→512, AB393600000/IB3936000000 for SCM after mas-crypto overrides SPS.
DT KBps conversion is1000, not1024. Both stock clients omit active_only, so
active and DUAL/sleep contexts receive the request. This provider does not
silently change them to active-only.

The backend contract owns the complete graph, all shared client aggregation,
clock/regulator/QoS dependencies and correlated, bounded ACK handling. Dedicated
client handles start at zero and must preserve every unrelated/inherited vote.
The provider acquires PIL then SCM and releases in reverse after quiescence.
A definitely rejected-and-unchanged request can unwind the confirmed prefix;
an ambiguous or partially committed result quarantines it without rollback.
`active_clients` then denotes known OR possibly active retained clients, and
owners are retained after a failed release. The stock API's ordinary error
cannot be classified unchanged: it updates several nodes before completion.
There is no native implementation which could currently meet registration.

`bus_aggregate.h` implements overflow-checked LEG node arithmetic: max IB,
sum AB, utilization, voltage-rail compensation, channel count and bus width.
Invalid/overflow inputs leave output unchanged. It requires externally resolved
positive metadata and a qualified LEG scheme; it supplies no fallback width,
utilization or scheme. Its division matches the unusual stock rule: floor,
except positive numerator below divisor returns1. It does not claim to include
all routing/rules/floor clocks or other clients.100000 randomized comparisons
against the extracted stock `legacy_agg_scheme` and `msm_bus_div64` functions,
plus68 lifecycle/overflow cases, pass ASan/UBSan.

## Remaining native work

The isolated components now contain useful register operations, graph identities,
aggregation arithmetic and typed failure behavior. They are not wired to River.
The immediate native backend boundary is exact RPM SMD/clock-voter wire and ACK
semantics plus migration of every existing shared writer under one broker.
Do not translate an uncorrelated old ACK or a generic timeout into success or an
unchanged rejection. A partial/unknown remote commit retains votes and prevents
PAS/reset/release continuation. Source availability is separate from runtime
ownership: bootloader votes and secure users must be represented as inherited
baselines or independently excluded before mutations.

PAS9 also still needs parent/core0 GDSC provider sequencing with HW-control and
inherited ownership, physical/cache visibility and secure-access restoration,
and IRQ/DMA containment. The previous one-attempt PAS9 policy remains gated.
No new native build or device slot is requested by these source-only components.
The next useful device slot requires a compiled and reviewed native adapter with
its complete resource scope; the passing reservation alone does not authorize it.
