# Current-grant passive GCC → MODE/BKE observer

This isolated successor uses the coordinator's exact f56b930 dedicated
RiverFabricHold / VenusFabricHoldXNU.h contract. It does not infer MMIO
permission or effective Hz from a requested-rate ACK. No worker device,
OBS, native build, firmware start, SMMU operation, request or clock change
was performed.

## Exact controls and passive source proof

The pinned retail RPM SHA256 remains ea18f7828917aa6af10f58cf6e7999bea363bd35c0f1e5369e9f0db3108fb605.
The verifier resolves each named branch record, its domain link and its
actual operation pointers; it does not guess adjacent registers from a name.
Exact Motorola18d8f304 GCC DTS supplies base0x01800000, size0x80000.

| Clock | RPM branch / domain | GCC CMD | CFG | CBCR |
| --- | --- | --- | --- | --- |
| gcc_sys_mm_noc_axi_clk | 0x937e0 / 0x93834 | 0x0183d000 | 0x0183d004 | 0x0183d008 |
| gcc_bimc_ddr_ch0_clk | 0x933b4 / 0x933ec | 0x01832024 | 0x01832028 | 0x01832034 |

The RPM branch operation table0x93298 links enable detection0x4ffe and on
status0x5020. They read CBCR (record+4): bit0 is enable, bit31 set is OFF.
Both domain operation tables link passive configuration detection0x4f68,
which reads CMD+4 and extracts mux10:8 and HID4:0. The source enum maps are
SYS mux0→1,1→2,2→10,3→3 and BIMC mux0→1,1→2,3→8,4→9. Returned divider
numerator is HID+1 (the doubled-divider convention). None of this identifies
the current parent PLL frequency.

Independent nonzero PRNG_AHB(0x13004) and QDSS_DAP(0x29084) branch offsets
match the exact AP register header. Their named RPM records and GCC mapping
anchor the layout. Some other RPM names are rate-only and deliberately have
zero gate addresses; the verifier does not mistake those for AP CBCRs.

clock-local2.c defines CMD ROOT_STATUS31, CONFIG_UPDATE0, CONFIG_DIRTY7:4,
CBCR enable0/OFF31, and accepts branch status nibble31:28 of0 or2 (NoC FSM
ON). Its ordinary branch/root inspection reads these controls without first
enabling the target downstream branch. These are ordinary control reads,
not FIFO/pop/read-to-clear or a debug clock-measurement operation.

The source supports reading the GCC control aperture independently of the
observed branch being ON/OFF during this current awake platform phase. It
cannot establish unconditional access across every hardware suspend/security
state. The controller must retain its existing current-boot awake GCC-aperture
access contract. The worker does not call arbitrary new PAs or assume a
register is accessible just because it lies inside a numerical range.

verify_fabric_gate_sources.py executes544 original passive HAL cases on a
fake emulator GCC window, with a write trap and unchanged-register checks.
It also validates the two exact branch/domain links, operation pointers,
source maps, AP header anchors, and target DTS clock nodes. No code from the
firmware is copied into the implementation. Read instrumentation was omitted
because this emulator's intrusive read hook perturbed Thumb conditional state;
write traps and register comparisons avoid that instrumentation artifact.

## No hidden target configuration clock

Exact msm8953-bus.dtsi maps fab_snoc_mm bus_clk/bus_a_clk to
sysmmnoc_msmbus_clk/sysmmnoc_msmbus_a_clk, and fab_bimc to
bimc_msmbus_clk/bimc_msmbus_a_clk. The former reaches clk1/id2, the latter
clk2/id0 through the RPM parents. General flush_clk_data uses
setrate_nodeclk→enable_nodeclk→clk_prepare_enable. This is the paired parent
lease supplied by the coordinator's retained hold.

mas_venus, fab_snoc_mm, mas_snoc_bimc_2 and fab_bimc contain neither an
additional bus_qos_clk nor a qcom,node-qos-clks child. qos_init's temporary
node/fabric QoS-clock arrays therefore contribute no extra target lease.
The sole node-qos-clks child in this DTS belongs to PCNOC's USB3 AXI clock;
it is unrelated. No Venus branch, PCNOC USB gate, reset, or new shared fabric
gate write should be added to manufacture access.

## Exact grant and bounded observation

river_venus_fabric_live_observer.h is included after the coordinator's hold
implementation and VenusFabricHoldXNU.h. Its controller entrypoint is:

    ri_venus_fabric_live_capture_locked(&actual_hold, &actual_port)

The caller already holds ri_rpm_lock, owns those actual current-boot objects,
and retains the awake platform/GCC access lease. The port's owns callback
must remain a read-only current owner/policy predicate. No manually constructed
ACK records, copied old-boot structs or alternate source overrides qualify.

Admission verifies RiverFabricRetained, attempted4, four ACK records with
strictly increasing IDs≥2 and below the current transport next_id, and a
fresh ri_venus_fabric_hold_qualified call. It saves the four IDs and the SMEM,
aux and IPC identities, then rechecks them with the same qualified owner
before fabric mapping and after the observation. All mutation of these objects
must use the same owner/transport lock. The capture adds no reset/lower path.

The sequence is fixed and default-off:

1. If the current grant fails, cache the refusal with zero new maps/reads.
2. Map only the two fixed GCC CMD words and read CMD/CFG/CBCR for both clocks.
3. Refuse fabric mapping if either root is OFF, UPDATE/dirty bits are set,
   branch enable is absent, branch status is outside0/2, source mux is not
   in the exact domain map, or MND mode is nonzero. No Hz is guessed.
4. Recheck the current retained grant and identities. Map only Venus private
   MODE0x0058f00c and shared BIMC qport4 BKE0x00418300; read each twice.
5. Read the same six GCC controls again, recheck the grant and IDs, and
   require exact stable controls plus stable MODE/BKE values for completion.

Maximum: four mappings (at most64KiB retained if ri_map uses16KiB pages),
twelve GCC reads and four fabric reads, with no polls/delays. Three existing
qualification calls may additionally perform at most24 reads of the already
validated SMEM layout; these are explicitly separate from the new register
allowlist. There is no RPM request, SCM call, direct register write, IRQ,
clock measurement/debug-mux operation or HFI/SMMU action.

An unchanged successful status is evidence for this held access interval,
not a lease surviving subsequent reset, lower vote, context change or policy
loss. GCC sampling alone cannot prevent another controller from gating a
clock between reads. The real retained stock provider/owner contract and
current awake phase are the safeguard; post-bracketing detects observed
changes but is not presented as a substitute for that ownership.

## Integration and results

The header-only candidate is xnu/candidates/river-venus-fabric-live-observer.patch.
It deliberately installs no include or capture trigger. The coordinator can
apply the header, include it immediately after its exact dedicated hold's
XNU wrapper, and call the entrypoint once inside its already authorized
controller phase. Bootargs need no change. The older generic-owner observer
is not modified or silently loosened.

The new root-only fixed512-byte cache node is
`debug.river_venus_fabric_live_observer`. Reading it cannot trigger capture,
map hardware, recheck the grant or retry an observation. Before capture it
returns not_triggered; while capturing it returns EBUSY. The first outcome,
including gate/map failure, is immutable for the boot. Copyout failure can
replay that same record with no second observation. Successive capture calls
also replay the first phase before inspecting the owner.

| phase | Meaning |
| --- | --- |
| 1 | Current retained grant refused; no new mappings |
| 2 | Fixed GCC mapping failed |
| 3 | GCC controls did not establish the admitted ON/stable shape; no fabric mapping |
| 4 | Fixed MODE/BKE mapping failed |
| 5 | Grant or identities lost during the bounded attempt |
| 6 | GCC or MODE/BKE brackets changed |
| 7 | Completed held observation with matching brackets |

sys0/bimc0 and sys1/bimc1 contain CMD/CFG/CBCR triples before/after, in that
order. inherited_compatible1 additionally requires exact MODE2 and BKE bit0
clear. It reports effective_hz_known0, port_ownership0 and writes0 always.
Reading a compatible value does not establish authority to change a shared
port; borrowing it remains limited to the retained grant interval.

The current native scope can therefore be reviewed independently of PAS or
firmware startup. If gated, use the saved raw status to decide the next
source-backed step; do not retry or relax the gate on that boot from this
cache interface. All live decisions and River/OBS use remain with main.

## Host validation

117 actual-hold/actual0294+0298 transport ASan/UBSan cases passed: bad phases,
records, IDs and ports; root/buffer guards; every OFF/unknown status; dirty
roots, unknown mux/MND; all four map failures; grant loss; changed brackets;
immutable replay; copyout failure; concurrent in-progress refusal; source
owner/channel immutability. A complete record is330/512 bytes including NUL.
Strict freestanding iOS-arm64 compilation passed, with reachable ri_map/ri_rd
and no emitted ri_wr/SCM/delay dependency. This is not a full XNU build.

Reports outside git:

* outputs/venus-live-observer-host-qualified/report.json
* outputs/venus-fabric-gate-source-qualified/report.json
* outputs/venus-live-observer-patch/report.json

They pin exact inputs and header hashes. Patch application/byte equality was
checked in a tiny independent fixture. No coordinator source tree was edited.
