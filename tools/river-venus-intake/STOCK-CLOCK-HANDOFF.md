# Stock handoff values and no-lowering admission

The exact Motorola `18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`
`clock-rpm.c` and `clock-gcc-8953.c` distinguish two requests. These are RPM
request payloads, not measurements of physical clocks.

| Path | Resource | Active payload kHz | Dual/sleep payload kHz |
| --- | --- | ---: | ---: |
| Regular sysmmnoc_clk handoff, no higher enabled peer | clk1/id2, key KHz | 2147484 | 2147484 |
| Regular bimc_clk handoff, no higher enabled peer | clk2/id0, key KHz | 2147484 | 2147484 |
| Active-only peer handoff, no enabled regular peer | same resource | 2147484 | 0 |
| Early GCC vote_bimc(&bimc_clk, INT_MAX) | clk2/id0, key KHz | 2147483647 | no request |

`clk_rpmrs_handoff_smd` assigns software rate INT_MAX **Hz** for non-branch
clocks. `to_active_sleep_khz` rounds up after division by 1000. Normal
`rpm_clk_prepare` maximizes each context against an **enabled** peer. The
regular and active-only pair share last-vote tracking in the header macro;
they are not separate RPM client identities. Child voters aggregate in the
clock framework before the same parent request is sent.

The probe path calls `vote_bimc` before GCC mapping. That function sends its
uint32 argument directly, only in active context, and does not update the
paired software last-vote cache. Its resource-id argument is the active-set
ID, which is zero here and coincides with BIMC_ID. Ordinary handoff may
subsequently replace this raw early value with a smaller converted request;
stock code therefore does not establish a universal monotonic policy.

## Adapter admission remains closed

A stock-shaped boot envelope would retain SYSMMNOC at 2147484 in both
contexts, BIMC active at 2147483647, and BIMC dual at 2147484. This is **not**
a proof that these values dominate the installed native AP client's existing
votes. The raw early BIMC request is not a stock universal UINT32 maximum,
and no equivalent raw early probe establishes the other three cells.
An enabled higher-rate peer also demonstrably raises ordinary handoff above
2147484. Holding the existing transport mutex serializes messages but does
not invent resource ownership or an authoritative previous-vote bound.
A new local struct or request ID uses the existing AP channel; it does not
create an independent RPM voter that is maximized with the previous AP value.

Accordingly this milestone adds no active native adapter, scaling-enable
request, release, map, observer trigger, or write. Replaying normal handoff
or sending raw INT_MAX to all four cells would exceed the proved no-lowering
contract. The existing fabric observer stays closed unless a genuine current
owner can satisfy its admission.

The concrete missing evidence is a current-boot authoritative AP vote ledger
(or independently qualified per-context upper bound), exclusive ownership
of writes to clk1/id2 and clk2/id0 for the retained interval, and source/boot
proof that no firmware or other native client can replace those votes.
If main can prove the only inherited requests are bounded by the envelope
above, a separate boot-only owner can send those exact four values, record
individual exact ACKs, retain them until reboot, and refuse any lower/update
or release. Partial/uncertain publication must stay retained and poison the
owner, with no rollback to zero or unqualified baseline. Merely recognizing
the stock firmware or seeing a transport ACK is insufficient to establish
that inherited bound. A ledger may instead justify max(previous, stock)
values, but those would be qualified native aggregation rather than exact
ordinary stock handoff. No such ledger is asserted here.

With real ownership and all four exact confirmed ACKs, the existing locked
observer's 19/38 MHz sufficient-phase gate is exceeded. It can consume these
records only via a genuine registered canonical owner with qualified baseline
and lifetime contracts. Do not manufacture BORROWED records from nominal
stock numbers or copy a historical ACK into a new boot.

## Reproducible source fixtures

`verify_stock_clock_handoff.py VENDOR_SOURCE OUTPUT` extracts and compiles
the four actual stock function bodies with inert request/mutex mocks.
Eight ASan/UBSan fixtures cover both named parent shapes, active-only peers,
a higher enabled peer, the exact raw probe, and sleep failure's stock active
rollback. That rollback can issue zero when the peer is disabled; it is
explicitly unsuitable for this retained no-lowering owner. No hardware is
accessed. Report and extracted C are in `outputs/venus-stock-handoff` outside
the repository; source hashes pin the inputs. These tests establish arithmetic
and emitted request semantics, not live ownership, physical frequency, or
permission to send a request.
