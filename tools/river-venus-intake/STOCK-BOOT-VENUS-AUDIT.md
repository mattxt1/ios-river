# Bounded stock SBL/ABL Venus and display audit

**No positive evidence of an ordinary competing Venus producer was found.**
The mapped ABL display path uses MDSS/MDP/DSI. This audit does not establish a
verified no-prior-use contract, and does not establish a concrete secure-world
competitor. Universal secure-agent exclusion is not a practical requirement
for the one reversible ordinary-AP MODE qualification described below.

Inputs are the already staged matching retail SBL/ABL and tag record under the
coordinator's `motorola-venus-source/stock-clock-handoff`. Nothing was fetched,
extracted, built natively, executed as firmware or sent to the device.

## Positive executable evidence

The tool verifies both exact stage hashes and recorded runtime build tags:

- SBL SHA256 `81b8cbdd94d4ad6d4f4bc8380e6ec2e990eb77b5edcfc5dc63658eb88a642c8e`,
  tag `MBM-2.1-river_retail-315bc626c6-210127`.
- ABL SHA256 `99caef2303979ce4b3919137accc73678e386a920d67bfa81ae7a92fde92577f`,
  tag `MBM-2.1-river_retail-23928e8886e-210127`.

Runtime tag agreement is provenance, not installed-byte attestation.

Actual ABL ARM instructions, decoded from the ELF-mapped bytes, prove:

| Site | Mapped dependency |
|---|---|
| `0x8f6437c8` | `turn_on_display` calls `target_display_init` at `0x8f60176c` |
| `0x8f6017a0` | `target_display_init` tail-branches to `display_init` |
| `0x8f6013f0` | `target_panel_clock` calls `mdp_gdsc_ctrl` |
| `0x8f6026b4` | `mdp_gdsc_ctrl` loads base `0x0184d000` from mapped literal `0x8f602740` |
| `0x8f6026d4`, `0x8f602710` | Real stores at base+`0x78`, therefore MDSS GDSCR `0x0184d078` |
| `0x8f6013f8`, `0x8f6014fc` | Calls MDP-clock enable and MMSS DSI-clock enable |

This is executable access evidence, not an embedded device-tree address hit.
The same display function makes an opaque `restore_secure_cfg(1)` call; its
presence is retained as a trust-boundary limitation, not reinterpreted as a
Venus dependency or a guarantee about secure implementation internals.

`platform_clock_init` loads the real table at `0x8f702524` and count33.
`clk_get` walks name/pointer entries at stride8. Decoding those33 mapped entries
finds SDCC, UART, USB, crypto, BLSP and these display clocks: `mdp_ahb_clk`,
`mdss_esc0_clk`, `mdss_axi_clk`, `mdss_vsync_clk`, `mdss_mdp_clk_src`,
`mdss_mdp_clk`. No Venus/VIDC/vcodec named clock is registered in this table.
That proves the membership of this table, not all possible low-level accesses.

## Bounded negative findings and limits

Both whole stage files have zero Venus/VIDC/vcodec name hits. Neither has a
confirmed mapped Venus GDSC/VIDC/MODE access in this audit. The bounded dual-mode
linear executable-segment candidate scan found zero PC-literal references and
zero nearby movw/movt constructions into these source-pinned ranges:

- Venus GCC: `0x0184c000..0x0184d000` (exclusive end).
- VIDC: **`0x01d00000..0x01dff000`**, derived from exact `msm8953-vidc.dtsi`.
- Private Venus MODE word: `0x0058f00c`.

Raw range-like words remain485 in SBL and148 in ABL, mostly instruction/data
coincidences. SBL's only raw Venus-GCC-range hit is unaligned. These are not
called hardware accesses. No conclusion relies on interpreting embedded DT or
other data as executed code. The output keeps raw candidates for review.

SBL is stripped; ARM/Thumb boundaries, arbitrary arithmetic addresses, indirect
calls and generic loaders are not exhaustively recovered. ROM/TZ/hypervisor,
RPM and all prior execution are outside this bounded two-stage audit. Thus this
is useful negative evidence against an ordinary boot/display Venus dependency,
not a no-prior-use contract and not a proof secure agents can never intervene.

## Smallest practical one-episode profile

The proposed test can use **exclusive ordinary AP writer serialization and no
new ordinary AP producer** as its scoped admission. It need not claim universal
secure-world exclusivity or require a speculative new drain control. The
remaining secure-intervention possibility is a hypothetical edge in this
review, not an identified hardware safety blocker.

1. Use the exact reviewed temporary diagnostic image with no enabled Venus
   PAS/HFI/DMA/start path. Hold the actual current ADSP→RPM owning mutexes for
   the whole episode, covering participating AP domain/clock/MODE writers.
2. Observe both inherited GDSCRs stably `0x222001` immediately before admission:
   parent/core0 power-off, SW_COLLAPSE set, HW_CONTROL/SW_OVERRIDE clear. Recheck
   through the authority predicate before both stores and after restoration.
3. Obtain a fresh real four-ACK retained fabric grant using the actual current
   port/IDs/qualification window. Require the live-qualified running SYS/BIMC
   registers to remain unchanged. Historical fabric.txt or a requested-rate ACK
   alone is insufficient.
4. Require exact private MODE0 and unchanged BKE`ff0f0000`. Write only MODE2,
   complete barrier and independent readback2, then immediately restore MODE0
   with barrier/readback0. No intervening firmware, queue, DMA or external work.
   Keep shared BKE and every other shared register read-only, with no fabric
   vote lowering. The existing one-shot provider implements this sequence.
5. Preserve same-boot UUID/profile, real ACK IDs, gate/GCC/MODE/BKE checks and
   immutable outcome. Verified success requires exact restoration and unchanged
   dependencies. Before mutation, changed admission causes refusal. After any
   uncertain mutation, retain dependencies/quarantine; no blind restoration or
   retry. Main coordinates recovery and any device slot.

The four-read AP-only predicate is useful evidence for step2, not automatically
an authorization token. A coordinator-reviewed profile binder may combine it
with steps1/3 under this deliberately scoped contract. Existing candidate code
remains inactive here. These checks do not imply an absolute guarantee against
an invisible secure-world change between reads; that limitation must not be
recast as an observed competing producer.

Concrete refusals are actual changed/on GDSCRs, a live AP producer/writer outside
the mutexes, missing/uncertain grant, clock loss, changed BKE or MODE, and a
failed restoration. None is demonstrated by this SBL/ABL audit. The stock AXI
halt ACK is the stronger ordinary active-decoder drain protocol, relevant when
bringing up and shutting down a real previously-running decoder. Its existence
alone does not block this inherited-collapsed no-start controller experiment.

## Reproduction

```
python3 tools/river-venus-intake/audit_stock_boot_venus.py STOCK_HANDOFF NEW_OUTPUT
```

The source also uses existing bounded ELF geometry fixtures (6 cases). Actual
binary assertions validate display call targets, GDSC literal/store resolution,
clock count/table and mapped source windows. Outputs are outside Git:
`/Users/matttyson/Developer/Codex/2026-11-20/river-video-milestone/outputs/venus-sbl-abl-audit-final/`
contains `report.json`, `mapped-windows.dis` and `candidates.json`. The report
pins inputs, exact windows, source range and scan coverage. About0.5MiB was
written; no new disassembly tree or large extraction was created.
