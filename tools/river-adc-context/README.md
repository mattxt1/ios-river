# Passive ADC/mitigation configuration candidate

This isolated, unnumbered candidate adds `debug.river_adc_context_observe` over the exact0377-derived cached MISC + passive input source. Apply `xnu/candidates/river-adc-context-over-charge-input.patch` after the existing input delta. Existing MISC/input headers, caches and node behavior remain unchanged. Removing this delta removes only its include and new header. No native build, device, camera, PMIC control write or ADC conversion was performed.

The candidate is default-off: only an explicit root read with a minimum512-byte buffer claims its first attempt. It uses the existing power/observer controller gates and poison behavior. Immutable outcome publication, in-flight EBUSY, cached original errno, copyout-failure recovery, replay guards and no second hardware observation match the prior audited cache design. It adds no boot argument, initialization probe, polling, reset, IRQ operation or retry. This is an inactive source candidate; a native ABI/build and any future invocation remain coordinator-owned and unqualified here.

## Exact fixed read scope

All peripheral routing is SID2, gated on REVID201 type51/subtype25. No ADC peripheral subtype is guessed. Supported arbiter versions are `[0x20010000,0x50000000)` only; v1 and v5 are refused because offsets/semantics differ.

| Bank | PPID(hex) | Passive bytes(hex) | Exact stock proof |
| --- | --- | --- | --- |
| REVID |201|04/05 brackets|PMI632 identity in prior audited gate |
| VADC HC |231|08;42..47|`hc_check_conversion_status` plain status read; `hc_configure` reads all six configuration bytes before modification |
| MISC |216|70|`smb5_configure_mitigation` uses passive-readable config RMW |
| BATIF |212|82|same mitigation function's passive-readable channel config RMW |

This excludes ADC DATA50/51, HOLD3f, CAL storage, IRQ/event registers, threshold registers and all control writes. Reading existing config registers42..47 does not trigger a conversion; their passive read is present in the exact stock configuration routine itself. The candidate never calls that configuration routine.

The new controller input proves `cnfg` physical base0x0200a000 and owner-table offset `0x700+4*APID`, read plainly by `pmic_arb_find_apid`. The candidate reads only the attributed ADC APID's owner word before/after the nine-byte peripheral read pair. It does not read/write channel transaction commands or permissions. Chip identity gates this new MMIO observation too.

## Controller map and version distinction

Exact immutable Motorola source `18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`:

- MSM8953 SPMI node has core0x0200f000/size0x1000, EE0, observer0x02c00000/size0x800000 and cnfg0x0200a000/size0x2100. These addresses and EE0 observer stride agree with the saved exact River source fixture. Agreement with a saved source fixture is not new live hardware attestation.
- v2/v3 reverse channel map begins at core+0x800 with4-byte entries. The declared core permits512 entries; the EE0 observer aperture with0x8000 stride supports only256 APIDs. **This new candidate scans all512 entries** and refuses missing/duplicate required PPIDs, including duplicates in the upper half. It then refuses required APIDs>=256 before any peripheral observer mapping. This strengthens only the new candidate; it does not change old installed helper bounds.
- `pmic_arb_find_apid` decodes owner-word bits2..0 into its IRQ-owner and cached write-owner fields. v2 `mode` grants its Linux write bit when owner matches EE. v3 instead uses `pmic_arb_mode_v1_v3`, returning0600 unconditionally. Thus owner-equals-EE is not a valid v3 Linux write-mode test. v5 has distinct duplicate-PPID/IRQ-owner and observer semantics and is excluded.

`interpret.py` reproduces these version-aware **stock Linux mode** decisions from supplied metadata. They are not proof of current physical write capability, exclusive conversion ownership, CAL ownership, or another master's inactivity. The candidate outputs raw owner/version/APID metadata, with `ownership_verified=0` throughout.

## Brackets, cache and limits

Sequence: version/full reverse-map scan, unique in-aperture bank attribution, REVID identity, map/read the ADC owner word, nine passive peripheral bytes twice, REVID again, owner word again, every required reverse PPID and version again. Changed values return EAGAIN without any retry or partial output. All nine raw bytes, chip identity, owner word, mappings and version must agree across brackets. This is not an atomic instant and does not exclude an intervening ABA change. It never claims an idle ADC is reserved or that an EOC belongs to a new request.

Successful first attempt: at most22 single-byte PMIC observer reads,520 arbiter/owner MMIO reads,6 small mappings. These are operation bounds, not wall-clock guarantees. No source/state/input snapshot is repeated. New context, MISC and input are independent first-attempt caches; results cannot be treated as simultaneous. A later read recovers the first snapshot or original acquisition errno with zero hardware operations, even after a failed copyout or changed readiness/busy state. Root/read-only/fixed-buffer guards remain on replay.

The signed helper would need its target set to `debug.river_adc_context_observe`; ordinary size-probing sysctl usage is rejected. No helper/native binary is supplied. Kernel output markers are claims from a future successful invocation; offline interpretation cannot authenticate transport, boot identity or physical provenance.

## What mitigation configuration can establish

MISC70 bits select die-ADC, die-comparator and connector-ADC sources; BATIF82 has die/connector channel enables. Exact `smb5_configure_mitigation` uses these when the DTS enables hardware die/connector mitigation. Matching bits would establish reported selection/configuration only. They do not prove sensing is calibrated, thresholds correct, conversions running, interrupts handled, battery thermistor protected, or that fail-safe stop works.

`smblib_update_jeita` separately writes hard threshold bytes CHGR98..9b using a selected battery profile. The source provides writes, not a qualified passive getter/complete behavior contract for these bytes; **they are not added**. The supplied JG30 profiles do not provide `qcom,jeita-hard-thresholds`; an actual installed profile/bootloader threshold/protection contract remains unresolved. Missing properties are not proof protection is absent. JEITA0, watchdog configuration mismatch or matching die/connector bits cannot authorize a charge enable.

## Exact remaining ownership dependency

The owner table narrows stock permission metadata. It does not establish the missing firmware/EE/ADC_TM/CAL/scheduler transaction contract. Stock ADC_TM@3500 references VADC@3100; River's controller gate explicitly does not exclude other EEs. No supplied source defines a hardware reservation primitive, guarantees all requesters honor a new AP lock, binds a fresh DATA pair to an owned request, or provides complete failure cancellation/restore. A safe operational sensor owner still needs those contracts, calibrated thermistor-path evidence, final board/pack configuration and real temperature qualification. No active ADC or charge-policy implementation follows from a permission match.

## Host verification

`python3 tools/river-adc-context/test.py <new-output-directory>` compiles the actual handler against the prior fixed-observer fixture boundaries with ASan/UBSan and TSan. It covers every map/read failure, all identity bytes, lower/upper table duplicates and out-of-aperture ADC, each changed byte/identity/owner/version/map, all256 values of every fixed register, original-errno/copyout replay, guards, changed readiness, in-flight contention and16 replay threads. Zero-fuzz patching requires old header bytes unchanged. Version/owner/config interpretation has262148 pure checks.

`python3 tools/river-adc-context/verify-source.py /absolute/stock-directory /absolute/msm8953.dtsi <new-output-directory>` pins passive getter/RMW addresses, bank routing, controller resource/offset/version/EE definitions, source-fixture map agreement, and runs16 differential cases against extracted unchanged stock C permission functions under ASan/UBSan. All evidence/source hashes are recorded. This host verification cannot prove native compilation, live bank availability, MMIO fault handling, hardware exclusivity or charging safety.

## Later source clarifications; candidate scope unchanged

Newly supplied exact `pmic-voter.c` resolves the earlier initial-vote uncertainty: `!votable->voted_on` invokes the callback even if the first SET_ANY result remains false. Stock's default non-disable initialization can therefore request enable through the callback (subject to its factory bypass and callback outcome). This clarifies what stock does; it does not qualify copying that request without the rest of its sensor/policy ownership. The earlier audit's missing-voter statement described the inputs available then.

The recovered `of_batterydata.c` selector checks chosen `mmi,battid`, then DT `df-serialnum`, then eligible resistance matching with first retained on ties. River source's default ATL serial is configuration provenance, not verification of the installed physical pack. These clarifications add no ADC/charger reads or control operations to this candidate; they do not solve hardware reservation, calibrated temperature or inherited protection qualification.
