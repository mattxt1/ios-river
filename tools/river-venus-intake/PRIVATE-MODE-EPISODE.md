# Venus MODE restoration qualification

This source-only candidate performs one synchronous **0 → 2 → 0** on the
source-assigned Venus qport8 MODE word at `0x0058f00c`. It runs no firmware,
DMA, HFI, PAS, SMMU or decoder operation. Shared BKE `0x00418300` is read-only.
No trigger or authority binder is installed. The existing numbered kernel
and coordinator workspaces are unchanged.

## What the exact source establishes

`qualify_private_mode_ownership.py` checks the coordinator's ed9bcde build
manifest, both touched source hashes and the archived linked kernel SHA256
`06ba83da4761ef426372f1e7b2a5172c41974403ff217065a9b2469793951581`.
It records line anchors, source hashes and a mapping/store review inventory.
The live UUID supplied by the coordinator is
`0E3E2740-42AD-380B-826F-D887BB6CD166`; that report links source to a build,
not a fresh runtime attestation by this worker.

Exact Motorola DTS assigns `mas_venus` to AP-owned MMSS qport8, with BYPASS
mode2. Register derivation is resource base `0x580000` + base offset `0x7000`
+ qport8 × stride `0x1000` + MODE offset12. The verifier compares **physical
addresses across fabric names**: SNOC and MMSS alias the same base, but no
other listed NoC master aliases this MODE. SDCC2 qport8 is at PCNOC base
`0x500000`, so its MODE is `0x50f00c`. Synthetic same-fabric/cross-fabric alias
and missing AP-attribution fixtures are rejected. Shared BIMC bridge4 also
serves JPEG/CPP and is never owned or written by this candidate.

The indirect writer review follows callbacks rather than relying on a grep
for the MODE address:

- `RiverVenusDomainIO.writeMasked` resolves through
  `ri_venus_gcc_domain_set` to fixed GCC `0x0184c000`, domain offsets18/28,
  with mask1 or timing-mask00fff000. Clock and branch callbacks use that same
  fixed GCC mapping and checked enums/offsets. They cannot reach NoC MODE.
- `ri_wr(base,off,value)` itself is generic, so its name grants no isolation.
  The installed fabric observer only reads its fixed MODE/BKE mappings. The
  RPM transport writes SMEM/channel/IPC, rather than the mapped NoC words.
- GPU `g_wr` uses `gr = map(GPU_PA=0x01c00000,GPU_SIZE=0x40000)` and register
  word offsets. Its userclient/BO/submission plumbing is a separate engine,
  not a Venus MODE provider. This review is **not** a containment proof for
  arbitrary privileged GPU command streams.
- SweetSurface's physical factory receives the framebuffer physical address;
  the River framebuffer path selects the fixed splash RAM constant. User
  buffer import uses task virtual ranges. TopazModem has a genuinely generic
  ELF p_paddr mapping/store path, but its framebuffer startup call is in the
  non-River `#else`; do not mislabel that helper intrinsically safe or absent.
  `/dev/mem`'s normal physical-memory case returns ENODEV; this does not prove
  absence of every privileged/debug kernel memory capability.

These establish a unique **stock AP programming responsibility** and identify
no normal competing MODE writer in the reviewed River providers. They do not
prove exclusive TZ/RPM ownership, all possible pointer aliases, or the current
no-DMA interval. DT AP-owned and readable clocks are separate facts. The
missing integration evidence is a reviewed, exact-profile **current exclusive
port authority binder** that freezes all participating AP writers/firmware
start and asserts the serialization locks. No default-true binder is supplied.

## Integration contract

Include `vidc_noc_provider.h` and `river_venus_private_mode_episode.h` after the
existing live observer helpers and actual hold types. Supply
`ri_vnm_authority.exclusive_quiescent_locked` as a read-only predicate under
its real owning lock. Keep the actual existing ADSP→RPM lock order: the
installed port's owns callback asserts both locks. The predicate must identify
the reviewed board/profile, exclusive qport8 writer serialization, and no
Venus firmware/DMA start throughout the episode. It cannot derive these from
fabric.txt, ACK count, a requested rate, or MODE/BKE readback alone.

Execute `ri_venus_private_mode_episode_locked(actual_hold, actual_port,
&authority)` **inside a fresh actual retained grant's ownership window**, before
`ri_venus_test_fabric_owns_window=false`, zeroing its port or unmapping aux/IPC.
The existing completed observer closes that window; cached historic replies
are insufficient. This component sends no RPM request and changes no existing
hold/channel/port or old observer result.

The first attempt consumes the new one-shot and caches success or refusal.
Read-only root sysctl `debug.river_venus_private_mode_episode` requires512 bytes;
reading cannot trigger/retry hardware. Concurrent reads return EBUSY. Copyout
failure permits the identical cached result to be read again. Authority refusal
occurs before any map, SMEM access or MMIO. Actual grant/IDs/port identity,
source-proven running GCC and exact unchanged GCC snapshots are rechecked
before **each** store. MODE must begin0, BKE must remain exactly `ff0f0000`.
Mode2 borrowing is intentionally excluded from this restoration qualification.

## Pass, refusal and cleanup

Pass requires phase8 (`RI_VNM_RESTORED`), two ordered MODE stores2 then0,
independent readbacks2 then0, unchanged full BKE and GCC snapshots, no poisoned
or held provider, and `safe_cleanup=1`. Normal bounds:4 new16KiB mappings,
42 GCC reads,10 fabric reads,2 MODE stores,48 reads by existing SMEM layout
qualification. There is no polling/delay loop. The small fixed mappings stay
allocated until reboot; no guessed unmap API is introduced.

Any changed BKE/MODE, lost grant/authority, failed or uncertain store/readback
refuses success. After a possibly applied write the provider poisons and reports
`retain_dependencies=1`; **do not** blindly restore, retry, lower retained clock
requests or hand the port to another user. Preserve cached evidence and use
coordinator-controlled return/recovery. `release_clock_hold=0` always: even on
success this test does not withdraw the boot-retained fabric clock votes. Only
a fully verified restoration permits normal enclosing mapping/port cleanup;
a refused pre-store attempt can be assessed as zero writes from its cache.

## Reproduction and evidence

Host commands (new output directory each run):

```
python3 tools/river-venus-intake/test_private_mode_episode.py NATIVE_SOURCE OUTPUT
python3 tools/river-venus-intake/qualify_private_mode_ownership.py VENDOR XNU BUILD_MANIFEST OUTPUT
python3 tools/river-venus-intake/prepare_private_mode_episode.py OUTPUT
```

The host test extracts the actual 0294/0298 transport and dedicated hold
headers, source-derives its freestanding fixture, runs84 ASan/UBSan cases,
and strict-compiles arm64 with a real `dsb sy` completion barrier. It tests
pre-store authority/grant/clock loss, all32 BKE bit changes, every fabric read
boundary, ignored stores, replay, copyout failure, concurrency and immutability
of the actual hold/port/channel and previous observer cache. It never executes
the arm64 object or invokes device access. This is not a full native build or
live MODE transition validation.

Local reports: `outputs/venus-private-mode-host-final-v3/report.json`,
`outputs/venus-private-mode-ownership/report.json` and `mmio-review.json` under
the video milestone workspace. Main owns any future test slot and must review
and implement the authority binder before enabling the candidate.
