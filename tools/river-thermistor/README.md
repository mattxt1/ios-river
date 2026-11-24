# Conditional pure River thermistor conversion

This component performs no I/O. `convert(sample, table)` accepts externally supplied metadata and the pinned `table.json`; it returns conditional decidegrees Celsius or `unavailable`, with `charge_enable=False` in every result. It does not acquire or independently qualify measurements. There is no fallback temperature, charging threshold, current claim, battery-profile choice, or policy owner.

## Exact source path

Source: Motorola immutable commit `18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`, local `motorola-charger-source` inputs. `test.py` records every used file's SHA256.

- `qg-util.c:qg_get_battery_temp` selects `VADC_BAT_THERM_PU2` when CONFIG_BAT_TEMP_30K_PULL is absent. Its battery-missing 250 return is not a measurement and is excluded.
- `qpnp-adc.h` defines PU2 as 0x4a/100K. `pmi632.dtsi` configures that channel with scale17, HC ratiometric calibration, cal-val0, prescaling0, decimation2, settle0 and averaging0. VADC reference is1875mV and full-scale0x70e4. These are pinned source properties, not inferred calibration constants.
- `qpnp-adc-voltage.c` maps scale17 to `qpnp_adc_batt_therm`, not the separately named B4250 function at scale26. The two tables differ. River's config enables CONFIG_BAT_TEMP_100K_PU_B4250K; its `adcmap_batt_therm` branch is the 70-point table included here (1808mV/-40C through101mV/98C).
- HC computes integer mV as `code*1875/0x70e4` and uses the stock integer interpolation. In the proven domain the quotient is nonnegative; Python floor division equals C truncation. The driver explicitly says HC scaling does not need offset/gain. The HC ratiometric selection applies hardware calibration; its CAL values already have ground reference removed (`qpnp-adc.h`). This module does not invent or apply additional software calibration.
- The DTS also identifies the PM5-compatible HC path; the driver skips the older software calibration routine there. This does not prove actual hardware calibration validity.

## Required input and boundary

`sample` must include `transaction` (nonempty external acquisition reference), `raw_code`, all keys/values in `EXPECTED`, and a `qualification` record for every name in `QUALIFICATIONS`. Each record must have `status='qualified'`, the same `transaction`, and a nonempty `evidence` reference. Any missing, unknown, mismatching or wrong-type field returns unavailable. Qualification records are caller attestations; nonempty strings are not proof that evidence is genuine. A future collector must qualify them independently.

Qualification must establish actual PMI632 identity, an agreeing present battery, a confirmed 100K B4250 physical/configuration path (source defaults alone do not suffice), exclusive matching channel configuration, EOC/completion and data tied to that conversion, HC ratiometric/cal-val selection, and valid hardware calibration provenance. It must rule out stale or mixed result bytes, competing conversions, fallback/synthetic values, and active errors. No collector is provided here. Real hardware validity cannot be inferred from the table, a plausible temperature, or a pre-existing register sample.

Codes outside0..0x7fff, including0x8000, return unavailable. Stock maps voltage outside the table to endpoints; this component returns unavailable there to avoid presenting an open/short or out-of-domain value as a temperature. Within the table it exactly matches the selected stock calculation. A converted result is conditional on caller qualification, never charge authorization.

**First unavailable real data:** no qualified completed channel0x4a conversion, matched HC calibration metadata, or actual thermistor-path evidence has been supplied. Battery temperature is therefore still unavailable on River. Reading an old DATA pair alone cannot fill this gap; the stock conversion configures hardware, waits for EOC, reads data, and disables VADC. Those actions are outside this work and require a separately designed/qualified owner.

## Host verification

Run `python3 tools/river-thermistor/test.py /absolute/path/to/motorola-charger-source /new/output/directory`.

The test checks source selector arcs and table equality, extracts the exact stock C table and conversion/map functions into a small ASan/UBSan oracle, and compares every0..32767 raw code. All in-table outputs must match exactly; all out-of-table results must be unavailable. Additional fixtures reject missing qualification, wrong transactions, unknown metadata, malformed tables and invalid codes. Fixture evidence is explicitly synthetic and cannot authorize a device action. No native build tree, device, camera, or PMIC access is involved.
