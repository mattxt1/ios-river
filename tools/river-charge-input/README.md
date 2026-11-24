# Cached passive input/presence candidate over cached MISC

This isolated, unnumbered source candidate adds `debug.river_charge_input_observe` alongside the unchanged cached MISC node. Apply `xnu/candidates/river-charge-input-over-cached-misc.patch` **after** `river-charge-misc-observe-cached.patch` on the exact0377-derived source. The original MISC header/node/cache is unchanged. Do not apply this delta to an uncached or unrelated baseline without separate qualification. Revert this delta to remove the include and new header. No build numbering, boot arguments, init probe or polling is added.

Only an explicit root read with a nonnull minimum512-byte buffer starts the first attempt. Writes and size-only probes are denied. A native kernel build and live invocation are not performed or authorized by this work. The existing signed helper requires its node name adapted to `debug.river_charge_input_observe`; use a direct fixed-buffer read rather than a size-probing command. No helper binary is supplied here.

## Fixed hardware scope

The handler takes the existing `ri_power_busy` gate. Every observer read continues through existing `ri_power_read` and the existing bounded SPMI gate/poison behavior. It maps the arbiter core, verifies its supported version range, scans exactly256 reverse PPID entries, and requires exactly one match for each of these SID2 banks before mapping any bank observer:

| Bank | PPID | Fixed offsets |
| --- | --- | --- |
| REVID |201|04/05 before and after; require type51/subtype25 |
| CHGR |210|06 state,42 command brackets;90 JEITA raw config |
| DCDC |211|0b power path brackets;07 settled ICL;06 maximum ICL status |
| BATIF |212|10 real-time battery-missing flags |
| USBIN |213|07 APSD status;08 APSD raw result;70 configured ICL |
| TYPEC |215|0b attachment/role/orientation/error metadata;06 sink Rp metadata |
| QG |248|08 presence status |

Offsets/PPIDs in this table are hexadecimal. No peripheral subtype is guessed. REVID establishes chip identity, and exact board routing plus unique reverse PPIDs establishes bank attribution. Each register is supported by exact stock plain-read getters/parameter reads, or passive config RMW for CHGR90. `verify-source.py` pins the source proof. These checks establish observer attribution, not exclusive firmware/EE ownership or permission to configure hardware.

Sequence: chip identity, path/state/command, ten shortlist bytes, the same ten bytes again, command/state/path, chip identity again, all seven reverse PPID entries and arbiter version again. Any read/map failure, wrong identity, missing/duplicate mapping, changed identity/source/limit/presence/JEITA/context/mapping/version rejects the whole snapshot. Changed values return EAGAIN; there is no hardware retry. All observed bytes must agree across brackets, including Type-C/APSD/ICL/presence. Stable brackets do not exclude an intervening ABA change or prove one atomic instant; output explicitly says `atomic_snapshot=0`. MISC and this new node have independent first-attempt caches, so do not combine their outputs as simultaneous observations.

Successful acquisition is at most30 single-byte PMIC observer reads,265 arbiter MMIO reads,8 small mappings and one format operation. This is an operation bound, not a wall-clock guarantee. No ADC, data hold, calibration, APSD rerun, ICL write, role write, IRQ clear, watchdog pet or charge-enable write is included. Output bounds are checked before publication.

## Immutable outcome

State0→1→2 publishes a complete result or original acquisition errno before copyout. In-flight calls return EBUSY without waiting. Completed calls replay only the saved string/errno, regardless of later readiness or controller activity, with zero maps/MMIO/PMIC access. Copyout failure does not invalidate the saved result. Root/read-only/buffer guards still apply on replay. Pre-acquisition guard/readiness/busy failures remain nonconsuming. No reset, repeated sampling or freshness request exists. The saved result is the first attempt of that kernel boot, not current source state.

`decode.py` transforms a saved successful result into the existing fixed validator schema and validation output. It rejects unknown/duplicate/missing fields, invalid markers and nonbyte values. Input kernel identity/bracket markers remain input claims; the decoder cannot authenticate the kernel, boot, transport or physical source. The coordinator must retain those separately. Configured/settled/max ICL are limit metadata, Rp is advertisement, APSD is classification and presence flags are presence evidence. None is actual input current, genuine pack temperature or charging approval.

## Host verification and limits

Run `python3 tools/river-charge-input/test.py <new-output-directory>` and `python3 tools/river-charge-input/verify-source.py /absolute/path/to/motorola-charger-source <new-report.json>`.

The test compiles the actual handler with ASan/UBSan and TSan, using observer/map/copyout boundary fixtures adapted from the cached MISC harness. It covers each map/read failure, every missing/duplicate/reassigned bank, all identity bytes, each changed bracket, all byte values in every shortlist register, failed copyout recovery, cached errors, readiness changes, replay guards and concurrent readers. The patch applies with zero fuzz against the previously saved byte-verified exact0377+cached-MISC fixture; original MISC bytes must remain identical. It uses small source fixtures, no native build tree. Native ABI/build, device behavior, observer availability/latency and no-side-effect assumptions on the running hardware remain unverified by host fixtures.
