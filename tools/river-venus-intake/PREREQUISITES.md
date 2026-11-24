# Reservation qualification and the PAS9 resource boundary

The coordinator's fresh exact0377 ABL observation now proves that the final
403001-byte FDT covers 0x80000000..0x80800000, with ten fixed reservations,
zero collisions, nine dynamic reservations and no memreserve entries. This
replaces the earlier missing live geometry evidence. It does not allocate RAM
or establish XNU ownership. The paired shim/XNU exclusion remains a separate
native qualification; main is building it. No worker device or native build ran.

## Passive candidate for that qualification

`xnu/candidates/river-venus-prereq-observe.patch` adds only a private header and
one include after `ri_rd` in `bsd/dev/sweet_keys.c`. Its patch-check fixture is
saved exact0377-derived cached-MISC source, SHA256
76542e6c371c982c2cb5e7abdf607b9d68677228506fd4cb585e4acc8dd16d35.
It changes no bootargs, init/poll path, existing control or reservation code.
The coordinator must check the include against their retained reservation tree;
this inactive patch is not registered in the numbered native patch series.

`debug.river_venus_prereq` is root-only, rejects writes, and requires a real
output buffer of at least512 bytes. The first explicit call maps three16KiB GCC
pages through existing `ri_map` and makes exactly30 fixed32-bit reads. Mapping
failure caches EIO; any difference between the two15-register passes caches
EAGAIN. These are bounded operation counts, not a promise that a physical MMIO
transaction cannot stall. Mappings are retained for the boot, at most48KiB.
No PMIC, Venus wrapper, IRQ, IOMMU, reset, GDSC or control access occurs.

The completed string or original errno is immutable and published before
copyout. In-progress readers get EBUSY. A failed copyout can replay without new
hardware reads. Every replay repeats root/write/buffer guards. There is no
retry/reset node. Two equal passes are neither an atomic snapshot nor proof
that another writer did not run between passes. The output reports
`atomic_snapshot=0 ownership_verified=0 bus_verified=0 reset_verified=0`.
No CPU lock can exclude secure firmware or existing independent GCC writers.

The15 fields, in read order, are VCODEC CMD/CFG/M/N/D, Venus core/core0/AHB/AXI
CBCR, crypto CMD/CFG/core/AHB/AXI CBCR, AP branch vote. Exact offsets and source
SHA256s are emitted by `verify_prereq_sources.py`. Board GCC base is0x01800000;
matching `clock-local2.c` has ordinary `readl_relaxed` for each register class.
No raw clock bit is interpreted as an independently granted resource lease.

Host validation compiles this exact handler with strict mocked mapping/read
allowlists under ASan/UBSan:126 cases cover guards, every mapping failure,
every changing register, immutable success/error replay, copyout failure and a
pthread-overlapped EBUSY request. Largest record is385/512 bytes including NUL.

## Independently qualified resource phases

All references below are the exact Motorola commit
18d8f30408af1e77a1c5bb15e422c97a2b54d0c1. `vidc_3x/venus_hfi.c`, rather than
the neighboring other-protocol driver, defines the stock VIDC sequence.

| Resource | Exact stock evidence | Native prerequisite still missing |
| --- | --- | --- |
| Parent Venus GDSC | msm-gdsc-8916.dtsi defines0x0184c018; msm8953.dtsi enables it and names bus/core clocks. Both VIDC and PIL reference this same parent. | A single serialized provider must represent both aliases and inherited votes. PWR_ON alone cannot grant ownership: gdsc.c explicitly discusses TZ/HYP votes and checks software-collapse state. |
| Core0 GDSC | Same included DTS defines0x0184c028; msm8953.dtsi enables hardware-trigger support. | Provider must distinguish software enable from hardware-collapse ownership. Neither GDSC is sampled or controlled here. |
| Venus clocks | clock-gcc-8953.c pins four CBCRs and shared core/core0 source. Stock VIDC prepares/enables and scales, then writes wrapper/CPU clock configuration. | Parent PLL/rate and requirements, sibling references, bounded readback and unwind must be owned. A matching raw CFG does not establish parent rate or owner. |
| Crypto clocks | PIL proxy names three SCM branches and80MHz source. Existing XNU0229 directly writes CFG0x16008/CMD0x16004 and ORs vote0x45004 bits0..2. | Coordinate existing WCNSS/GPU/PAS writers before setting rate or clearing votes. Already-on compatible state can only be borrowed with an independently valid provider contract. |
| Bus | PIL proxy votes before regulators/clocks; DT has two usecases and vector63→512, active IB304000KB/s. SCM PAS also has a separate SPS→EBI_CH0 bandwidth client. | Correct NoC/RPM backend, aggregation, completion and release semantics for both clients. Observing GCC cannot qualify bus votes. |
| Reset / secure access | subsys-pil-tz.c uses PAS9 init_image1, mem_setup2, auth_and_reset5, shutdown6. | Keep trusted reset ownership; no invented GCC reset toggle. Unknown secure completion or shutdown retains resources and RAM quarantine. Existing SCM interrupted-resume bounds do not bound an individual secure call. |
| Memory / DMA / IRQ | Live ABL geometry plus paired exclusion; VIDC IRQ44 (INTID76), source stream/context policy. | Target reservation proof, cache/physical visibility, secure ownership restoration and independently reviewed DMA/IRQ containment before authentication. No HFI queue publication at this milestone. |

Stock `pil_make_proxy_vote` orders bus→proxy regulators→proxy clocks, and its
clock helper unwinds a successfully enabled prefix in reverse. VIDC's whole
`__venus_power_on` is unsuitable for an authentication-only adapter: it also
unmasks wrapper interrupts, enables the IRQ and may hand power domains to
hardware collapse. `__halt_axi` itself requires live clocks; reading Venus
wrapper registers while off is not a passive substitute for these contracts.

`resource_lease.h` implements the small independent, unwired decision component
for these aliases: caller serialization, explicit provider registration,
single-bit owners, equal requirements, baseline borrowing without disable,
reference-counted nesting, confirmed last-owner quiescence before disable, and
permanent quarantine after uncertain mutation.136 ASan/UBSan host cases pass.
There are no hardware callbacks or registered River providers. Setting its
provider boolean without coordinating every writer does not meet its contract.

## Coordinated next slot and pass/fail

Integrate only the passive header/include into the retained reservation build,
then main audits compiled scope, exact unrelated payload and unchanged bootargs.
The device slot is reservation qualification plus one512-byte sysctl read and
byte-identical cached replay. No authentication or controls are authorized by
this candidate. Main owns staging, any timeout recovery and the single return.

Pass: paired exclusion/expected pmap page-count evidence is present; initial
query returns a complete protocol1 string, with the explicit unverified flags;
replay is identical; signed helper cleanup and original return path succeed.
Fail: absent reservation proof, fault, truncated string, unexpected access,
changed-register EAGAIN, map EIO or recovery failure. EAGAIN/EIO is the immutable
outcome for that boot; do not trigger another observation. A transport timeout
permits only recovery of this same cached result, not a reboot or new probe.

This slot narrows inherited clock configuration and qualifies the RAM exclusion.
It cannot demonstrate PAS acceptance or HFI startup. The next actual PAS9
implementation milestone is the shared resource-provider/bus adapter and
memory/secure cleanup contract above, followed by existing one-attempt PAS9
policy wiring. Hardware decode is still unverified.
