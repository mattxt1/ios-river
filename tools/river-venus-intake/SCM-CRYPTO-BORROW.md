# Read-only inherited SCM crypto-path qualifier

`scm_crypto_path.h` plus `river_scm_crypto_path_xnu.h` provide the fixed passive
qualifier needed immediately before the existing native PAS transaction.
No clock, rate, regulator, NoC, BIMC, SMMU or RPM write is installed. No IRQ,
firmware, PAS call, sysctl trigger or build occurs here. The coordinator owns
integration into its existing root-only diagnostic/stager.

## Exact path and fixed reads

Exact Motorola18d8f304 board graph resolves:
`mas_crypto → pcnoc_int_1 → slv_pcnoc_snoc → mas_pcnoc_snoc → slv_snoc_bimc_1 → mas_snoc_bimc_1 → slv_ebi`.
This is PCNOC→SNOC→BIMC1, distinct from Venus MMSS→BIMC2.

| Block | Fixed physical addresses | Source / meaning |
|---|---|---|
| PCNOC CMD/CFG/CBCR | `01827000 / 01827004 / 0182701c` | Pinned RPM branch93400/domain93534, muxes0–4 |
| SNOC CMD/CFG/CBCR | `01826004 / 01826008 / 01826020` | Pinned RPM branch93848/domain938b8, muxes0–3 |
| BIMC CMD/CFG/CBCR | `01832024 / 01832028 / 01832034` | Already qualified branch933b4/domain933ec, muxes0/1/3/4 |
| Crypto CMD/CFG/core/AXI/AHB | `01816004 / 01816008 / 0181601c / 01816020 / 01816024` | Exact AP HWIO + clock-gcc source |
| AP crypto / GPLL votes | `01845004 / 01845000` | Crypto bits0(AHB)/1(AXI)/2(core); parent vote raw corroboration |
| GPLL0 mode | `01821000` | Parent lock bit30, exact AP PLL source |
| PCNOC QoS access clock | `0183f038` | `fab_pcnoc` declares `pcnoc-usb3-axi-no-rate`; current ON admits PCNOC QoS readback |
| Private crypto PRIORITY/MODE | `00507008 / 0050700c` | PCNOC base500000+7000+qport0×1000+8/c; AP-owned fixed, stock priority1/1 |
| Shared PCNOC→SNOC bridge PRIORITY/MODE | `0058c008 / 0058c00c` | SNOC base580000+7000+qport5×1000+8/c; source fixed; **read-only** |
| Shared SNOC→BIMC1 BKE | `0041c300` | BIMC base400000+8000+qport5×4000+300; source bypass; **read-only** |

The extra QoS access clock is a real declaration, not a speculative clock to
turn on. If it is off, the qualifier returns before NoC reads; it does not
claim crypto transactions necessarily fail solely because an observation
clock is off. No new USB clock vote is silently issued.

`test_scm_crypto_path.py` resolves the actual graph and checks the exact RPM
records/name pointers/domain links/read-ops/mux tables, with the same passive
HAL ops already verified by the earlier fabric work. It checks exact AP HWIO
addresses and source clock/port declarations. This does not execute RPM code
or infer effective Hz from a request ACK.

## Borrowable result

`VCP_BORROWABLE` (phase9) means both complete snapshots match and:

- All three fabric roots are ON/clean, MND mode disabled, source mux known;
  root CBCR status is ordinary ON or NOC-FSM ON. An inherited voted branch
  need not also have its local enable bit set if actual status reports ON.
- Crypto core/AXI/AHB and the declared QoS access clock report ON, crypto root
  is clean, GPLL0 is locked, and the AP crypto vote bits0..2 are all present.
- Crypto CFG matches one exact stock HID-only source config413/113/10f/109
  (stock40/80/100/160MHz entries). This is encoding compatibility, not measured
  Hz. A nonzero inherited source is borrowed; the tool never forces80MHz.
- Private crypto and shared SNOC bridge MODE are fixed0 or bypass2. Limiter1
  and regulator3 are unsupported by this narrow qualifier. All fixed-priority
  encodings are runnable; stock crypto priority1/1 (raw low nibble5) is recorded
  but is not an invented liveness gate. Shared BIMC1 BKE bit0 must be clear.

AP GPLL vote is preserved in the record, not an added grant requirement.
Unknown throttled modes/BKE enable are reported precisely rather than labeled
an observed missing RPM vote. On missing AP crypto bits,
`VCP_CRYPTO_VOTE_MISSING` and `missing_crypto_votes` identify the actual mask.
No current readback has yet been supplied to this worker, so **no missing
PCNOC/SNOC/BIMC RPM request has been demonstrated**. If every current gate and
unthrottled field passes, no additional fabric vote is required by this
borrow-only qualifier. The status snapshot does not claim a bandwidth minimum,
ACTIVE/DUAL vote ledger or permanent future lease.

## Native integration and lifetime

Include the core then XNU header after `ri_map/ri_rd` and both mutex declarations.
Initialize `struct ri_vcp_port` to zero and bind its read-only
`current_pas_window_locked` predicate to the coordinator's actual current
serialized PAS window/awake-GCC access. `ri_vcp_held` asserts ADSP→RPM owning
mutexes on all4 checks. The predicate must keep participating AP writers from
changing the borrowed path through the adjacent PAS operation. This is normal
scoped AP serialization, not an impossible secure-world exclusivity assertion.

Call `ri_scm_crypto_path_capture_locked(&port)` once within that window; it is
default-off and installs no invocation. Maximum9 fixed16KiB page mappings,
46 register reads,4 owner checks, no polls, waits, requests or writes. Only
fixed enumerated addresses can reach `ri_rd`. Mappings remain until reboot.
The full two-snapshot record is200 bytes, below the existing512-byte buffer
budget. Wrap `ri_scm_crypto_path_cached()` in the existing root-only fixed-size
copyout handler; caller preserves its credential checks. Cache reads do no
hardware work. ENOENT precedes capture, EBUSY means running; the first success
or refusal is immutable, including copyout/repeated-capture replay.

**The cache is historical evidence, not a current lease.** Use a passing capture
only adjacent to PAS within its unchanged owner window. A later window/phase
that needs fresh evidence must explicitly use a new `vcp_observe` result with
its existing native fixed reader/current port; the cached capture does not
re-observe or authorize a retry. Stop before PAS on failed admission. Retain
resources/record on actual PAS uncertainty using the already reviewed policy.

## Corroboration and qualification

Exact retained XNU WCNSS uses the same SCM PIL commands1/2/5, sets crypto CFG113
and AP vote7 before auth/reset. Its successful authenticated path corroborates
these encodings and borrowing existing crypto clocks. `river_gpu_pas_ready()`
is a historical GPU authentication flag, so the new reader does not accept it
alone as current qualification. ADSP uses the same generic PIL command family
with its own PAS ID; its live CX/XO ACKs corroborate retained platform rails,
not this distinct crypto QoS route or a new crypto rate requirement. Neither
success is permission to lower/reset/re-vote shared resources.

138 ASan/UBSan cases + strict arm64 compile pass. Tests cover every read failure,
owner loss, every mapping failure, clock/config/mode/BKE refusal, priority
encodings, changed snapshots and immutable cache. The arm64 object has only
read/map/lock dependencies, no `ri_wr`, SCM, RPM or delay reference. Exact report:
`/Users/matttyson/Developer/Codex/2026-11-20/river-video-milestone/outputs/venus-scm-crypto-path-final/report.json`.
No device, OBS, native build or coordinator-source modification occurred.
