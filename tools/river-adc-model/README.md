# Offline stock HC/PM5 transaction and ownership model

`model.py` contains only a closed `MockADC` fixture and `simulate`. It has no hardware adapter, MMIO, PMIC transport, device path, kernel hook or charge control. `operational_request` unconditionally returns unavailable even when supplied apparently qualified metadata. Simulation accepts only the exact mock class. Its result always marks hardware ownership and freshness unproved, real temperature unavailable and charge enable false. This is an evidence model, not an acquisition driver.

## Exact stock sequence

Pinned Motorola commit: `18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`, `qpnp-adc-voltage.c` and `pmi632.dtsi`. Report hashes pin the local files. This models the specific channel0x4a HC/PM5 branch; no USB preconfiguration branch, old non-PM5 calibration, regulator dependency or other channel is imported.

1. Stock `qpnp_vadc_hc_read` holds its device-wide `adc_lock` from lookup through configuration, completion, result/disable, scaling and unlock. PM5 skips `qpnp_vadc_calib_device`. The mutex covers all local users that cooperate with this same driver; it does not prove hardware exclusivity.
2. `hc_configure` reads **six bytes0x42..0x47**, despite its comment saying0x42..0x46. It preserves unrelated bits while configuring CAL_VAL0, ratiometric CAL_SEL1 and decimation2 in0x42; averaging0 in0x43; channel0x4a in0x44; settle0 in0x45; enable bit7 in0x46; conversion request bit7 in0x47. There is no software settle sleep here. It resets the software completion before the six-byte write in interrupt mode. Six-byte regmap write atomicity and behavior on partial failure are not established here.
3. Interrupt mode waits up to HZ ticks for completion. A signalled completion proceeds without another status validation. Timeout falls back to status polling. Poll mode directly checks STATUS1+08, accepting only `(status&3)==1`. There are at most1601 noncomplete reads/sleeps (213..214us requested each), followed by the debug/error path. This is an iteration bound, not a wall-clock deadline. The model uses events rather than real waits.
4. Timeout debug reads14 blocks of8 bytes when debug_count<3, then disables ADC by writing zero to+46. A failed dump read returns before disable. Subsequent debug calls can skip dumping. Timeout still returns EINVAL even if debug/disable fails. Broad debug dumping is modeled for source fidelity only; it is not a proposed future diagnostic allowlist.
5. `hc_read_data` reads LSB+50 then MSB+51 separately, rejects0x8000, then writes zero to+46 to disable. Success leaves channel/configuration registers modified; there is no saved-register restore. Other out-of-range codes are passed to the scaling path, whose behavior is separately modeled by `river-thermistor`.

## Failure and rollback evidence

| Failure | Stock behavior on this branch |
| --- | --- |
| Initial configuration block read | Return/unlock; no configuration write or disable |
| Six-byte configuration write | Return/unlock; no disable/restore; partial hardware effect unknown |
| Status read | Return/unlock; no disable |
| Poll exhaustion | Debug dump, then disable only if dump succeeds; return EINVAL |
| Debug dump read | Stop before disable; return EINVAL from caller |
| LSB/MSB read or0x8000 sentinel | Return/unlock before disable |
| Disable write | Return/unlock with error; disabled state unconfirmed |
| Success | Disable completed; configuration not restored |

No general reset, cancellation, restore, or guaranteed failure disable exists in these functions. The model records these gaps and never invents cleanup writes. `configuration_write_completed` means only that the modeled write returned success, not that a failed write had no effect. `disabled=false` means disable was not confirmed, not a readback claim about enable state. The model's immediate refusal when its local mock gate is held is an additional admission safeguard; stock's mutex blocks rather than returning busy.

## Freshness and ownership remain blocked

The stock functions do not return a conversion sequence number or recheck channel ownership around the two data bytes. Resetting a software completion prevents a previously retained software signal; it does not, alone, exclude a late hardware interrupt or another master. DATA_HOLD+3f is defined but is not used by this HC read path; its reset/latching guarantees cannot be invented. An apparently successful mock transaction therefore never supplies qualified freshness to the pure converter.

The board source places VADC at SID2@3100 (PPID231), with EOC interrupt tuple `<2,0x31,0>`. ADC_TM at@3500 references the VADC via `qcom,adc_tm-vadc`, demonstrating a stock shared dependency rather than a reserved battery-only ADC. Its relationship to the hardware scheduler/CAL block needs qualification. Linux driver's mutex/IRQ registration describes stock software ownership, not the currently booted XNU/firmware state. River patch0264 explicitly says its SPMI controller gate **does not exclude firmware or another execution environment**; it serializes commands, not the complete ADC transaction across all masters.

Minimum missing evidence before an operational owner can be designed:

- Exact active PPID/APID attribution, EE permission/owner interpretation for the VADC/CAL/scheduler resources, and exclusion or cooperation with all relevant firmware/EE and ADC_TM users. A reverse PPID mapping or absence of an XNU caller is insufficient.
- Same-boot active hardware/firmware ownership and EOC routing/handler contract, including stale pending/late completion handling and how a newly requested channel is paired with returned data.
- Proven behavior for failed/partial block writes, cancellation and disable, result coherency, and a bounded recovery/restore contract. Stock's fail-unlock behavior cannot be repackaged as safe rollback.
- Qualified actual calibration and100K B4250 thermistor path, agreeing battery presence, final board configuration, and a supported authority to coordinate transactions.

No ownership transfer, IRQ read/clear/write, reset, retry, live status probe or calibration manipulation is proposed. All operational access remains disabled.

## Verification

Run `python3 tools/river-adc-model/test.py /absolute/path/to/motorola-charger-source /new/output/directory`.

555 fixtures cover all256 initial register-byte values, every baseline failure boundary, all256 status bytes, IRQ and polling/fallback,1601-poll exhaustion, each debug dump failure/disable failure, sentinel and out-of-range data, stale/mixed-byte nonqualification, and a real thread holding the mock gate. A separate oracle compiles the unchanged stock digital-parameter/configuration C functions under ASan/UBSan and checks all256 modeled configurations against them. Foreign adapter objects are rejected; operational calls remain unavailable. Source assertions pin selector/lock/cleanup arcs. The full acquisition flow is a Python model, not a full stock-driver execution or hardware validation.
