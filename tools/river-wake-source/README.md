# Offline wake-source evidence verifier

This is an opt-in offline tool, not a hardware preflight. It hashes the selected
local DTS and exact XNU sources, verifies the expected source relationships, and
emits a plan plus unresolved dependencies. It opens no device, MMIO, network or
IOKit connection. It cannot make an IRQ writable/active or authorize suspend.

Run verify.py --inputs PINNED_INPUT_MANIFEST --output NEW_REPORT. Optional
--readback JSON validates a future separately collected distributor snapshot;
there is deliberately no collector here. Mismatched input SHA256, altered route,
wrong INTID, incomplete or extra registers (including IAR), unknown owner claim,
invalid values and boot mismatch fail closed. A caller-provided owner label is
only an evidence category; the verifier cannot independently discover ownership.
Readbacks always retain irq_delivery_proven=false and suspend_ready=false.

## What the local evidence resolves

| Source | Resolved contract | Limit |
| --- | --- | --- |
| Stock River common overlay labelled MMI-PPOS29.114-16-5-2 | Novatek interrupt-parent TLMM, IRQ GPIO65, flags0x2001; resetGPIO64 | Overlay alone is not a flattened active DTS; alternate touch nodes/includes exist. |
| Stock msm8953.dtsi | qcom,msm-qgic2, distributor0x0b000000 and CPUinterface0x0b002000; wakegic/MPM parentSPI171 -> candidateINTID203 | Active MPM routing/configuration not measured. |
| Same stock SoC SPMI node | periph_irq GIC_SPI190, IRQ_TYPE_NONE; inherited stock wakegic domain -> candidateGICINTID222; EE0 in that source | IRQ_TYPE_NONE is unspecified trigger, not an enable/disable state. Peripheral/APID/EE/MPM demux still unproved. |
| Historical local pm8953.dtsi reference | power-on@800 kpdpwr tuple<0,8,0,IRQ_TYPE_NONE>, resin<0,8,1,...> | This historical file is separately hashed; same-release ancestry is not established. It corroborates the model, not a verified active River PON wake route. |
| Exact523c0d1 XNU pe_fiq.c/sleh.c | Actual River GICv2 MMIO IAR/EOIR,1020+spurious, timer/IPI branches; SPI dispatch via River table then cdp fallback, otherwise mask | Runtime fallback ownership/firmware security visibility not observed. Do not apply generic Sweet GICv3 assumptions. |
| Full exact source registration inventory | Only GPU INTID65/rgpu_irq and eMMC INTID155/river_emmc_irq call sites | Conditional registrations can fail/not run. This is not a runtime owner-table snapshot; no touch/PON/MPM demultiplexer registration was found. |
| Live GPIO snapshot relayed by coordinator | GPIO65irq_cfg0xe2,enable0,status0; PONstarted=finished7058,deferred0 | One endpoint cannot prove parent delivery or wake source. |

The PON tuple describes PMIC SID/peripheral/bit in its interrupt domain; neither
8 nor0 is a GIC INTID. GPIO65 is likewise not INTID65: that GIC number is already
used by the GPU source. The available SoC DTS has only a TLMM placeholder; full
pinctrl/TLMM parent and GPIO-to-MPM mapping sources are absent locally. Consequently
touch's parent GIC number remains null, not a guessed summaryIRQ. No same-release
flattened active DTB was found among local material. Do not silently combine the
historical PMIC reference with stock release fragments into an active board proof.

## Verified read-only plan for the stock PON parent candidate

GICv2 distributor INTID222 uses bit30 in group0x98, enable0x118, pending0x218 and
active0x318; target byte is in word0x8dc atshift16, config bits in0xc34 atshift28.
These are six aligned distributor reads only, with no IAR/EOIR/clear register.
The plan is not a physical-address read authorization. Existing kernel mapping
river_gicd_base is private to pe_fiq.c; expose any future read through that owner,
not through a guessed userland mapping or a duplicate iomap. First positively
identify the exact kernel/boot and validate the board mapping/security visibility.
Group reads may be constrained by secure firmware; do not interpret an invisible
bit as proof of Group0 ownership. The plan does not establish MPM forwarding.

The next smallest kernel diagnostic would add a root/read-only/opt-in bounded
snapshot in the existing GIC owner: one verified candidateINTID's enable/pending/
active/group/config/target plus a non-pointer owner category from the existing
River table. It must refuse unresolved INTIDs, writes, unmapped bases and unknown
versions, avoid IAR/EOIR/acknowledges, and not register/enable a handler. No such
kernel code/build or live snapshot was performed here because board-domain and
runtime-owner evidence remains incomplete. This verifier provides host fixtures
for the decoding so that later diagnostic can reuse checked expectations.

Before an awake delivery candidate, obtain pinned full TLMM/pinctrl binding,
GPIO/MPM maps, SPMI IRQ-domain driver/binding and PON interrupt mask/wake policy
for the same stock River release. Establish active PMIC peripheral/APID/EE owner
and the parent-demultiplexer handler lifecycle. A new call to river_irq_register
is NOT a read-only owner query: it masks, rewrites trigger/group/priority/target,
installs the handler and enables the SPI. It also lacks a collision-refusal gate
in the current implementation. Do not call it to probe ownership.

Then qualify one registered awake-only handler and demultiplexer with delivery/
CPU/timestamp counters, spurious/storm bounds and an exact disarm/restore contract.
For GPIO65, the polled path can clear latched status; resolve shared ownership
before arming IRQs. An unhandled parent can be masked by the current fallback;
that is another reason not to merely enable the hardware. Real suspend remains
blocked until awake delivery, restoration, CPU/GIC/RPM and peripheral contracts
are separately proven. This task added no kernel patch, IRQ writes, build tree,
device/camera access, wake-API retry or user interaction.

Host fixtures:271 cases on exact local source, expected candidate offsets,
all256 enable/pending/active/group/trigger/target combinations, malformed snapshots,
source mutations and bad source hashes. Reports retain unresolved/runtime flags
rather than promoting source-level matches into a verified hardware wake source.
