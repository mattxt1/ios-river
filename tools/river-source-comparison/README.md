# Offline Mac versus Apple-brick source comparison

The supplied fastboot reports differ: the Apple30W USB-C brick and cable showed **Battery OK without a charging indication**, while the Mac connection showed a **charging indication**. These are user observations relayed by the coordinator. Battery OK is not a current measurement; absence of an indicator is not proof of zero current, and a charging indicator does not prove positive net battery current. No actual input or battery current is inferred here.

This difference was reported in fastboot, so it cannot be attributed solely to the XNU charger implementation. It still does not isolate the brick: cable identity, connector/port, orientation/contact, source role/advertisement, source classification, input limits, timing and bootloader policy remain possible variables. The report does not establish that the same cable/device connector/boot was used; the saved pair deliberately marks these unknown. Separately, earlier XNU reports had command0 and reported0mA on both sources. Those are a different runtime/context and do not convert this fastboot comparison into a controlled OS-policy experiment.

## Component and saved evidence

`analyze.py` wraps the unchanged fixed passive `river-charge-prerequisites/validate.py`. It accepts two explicit records, preserves indicator provenance, compares only reported validated groups, and retains unavailable/indeterminate groups. It reports runtime/boot/cable/device-port controls separately. It provides no collector, hardware adapter, PD negotiation, current estimate, voltage estimate or charging permission.

`reported-fastboot-pair.json` contains only the coordinator-relayed observations. All ten passive register inputs are unavailable/not_collected. Cached MISC data is not substituted into unrelated Type-C/APSD/ICL/presence fields. Running the analyzer on this pair yields different reported indications, no comparable passive fields and undetermined causal attribution. It does not independently authenticate caller-supplied context or hardware identity.

Run `python3 tools/river-source-comparison/analyze.py tools/river-source-comparison/reported-fastboot-pair.json` or import `compare(left,right)`. Input records require label, runtime, boot_id, cable_id, device_port_id, source_port_id, observation(kind/indicator/reference) and passive_snapshot. Unknown provenance is explicit None. The snapshot schema is the existing fixed validator's schema; arbitrary or missing registers are rejected.

## Source-backed discriminators

Exact pinned Motorola commit `18d8f30408af1e77a1c5bb15e422c97a2b54d0c1`:

- `smb5-reg.h`: Type-C attached/role/orientation/VBUS-error and sink Rp bits; APSD done and raw classification; BATIF missing flags. QG presence must agree with BATIF before presence is reported.
- `qpnp-smb5.c:smb5_pmi632_params`: configured USB ICL, settled ICL status and maximum status use0..3A with50mA steps. These are limit registers, not measured input current; configured versus settled values can differ without proving which component owns the policy.
- `smb5-lib.c:smblib_get_prop_input_current_settled` reads the ICL parameter. Type-C Rp is advertised metadata and not a complete safe usable budget. APSD raw result is retained without inventing a charger type.
- `qpnp-smb5.c:smb5_chg_config_init` PMI632 branch explicitly says PMI632 does not support PD and sets `pd_not_supported=true`. The brick's30W label and USB-C connector therefore provide no evidence of PD negotiation in this setup. This source statement does not identify fastboot's implementation or exclude an independently proven external component; no such evidence was supplied.

The existing `check-values.py` pins the bit masks and exact PMI632 limits against local stock sources. No source/role inference is made from a cable label or charging UI.

## Coordinator handoff

A future separately authorized evidence set should preserve source identity and **known or unknown** cable, device connector, source port, orientation and same-boot/runtime provenance. Pair only the fixed passive snapshots from matching contexts with the corresponding UI report; do not combine fastboot UI with old XNU registers as a simultaneous sample. Useful distinctions are:

1. Attached sink, role/Rp or VBUS-error differences: reported connector/source-path metadata differs; causal cable/port attribution still needs controls.
2. APSD incomplete or different masked result: classification differs or remains unknown; it does not establish PD or battery current.
3. Configured versus settled/max ICL: limit metadata differs; presence conflicts or unverified identity/brackets prevent stronger inference. Equal limits do not prove equal current or functioning charge policy.

Actual net pack current and genuine temperature remain separate unavailable measurements. A persistent XNU command0 across sources can coexist with an additional fastboot source-path difference. Neither observation authorizes enabling charging, clearing bite policy, petting a watchdog, running an ADC conversion, or retrying hardware. This handoff requests no device action.

## Tests

`python3 tools/river-source-comparison/test.py <new-output-directory>` runs350 cases (351 with `--stock /absolute/path/to/motorola-charger-source`, including the exact PMI632 PD branch check): supplied observation with every passive field missing, all256 configured-limit bytes, Type-C/Rp combinations, each missing/indeterminate group, unverified/changing context, conflicting presence, changed controls, malformed records and imported-log provenance. Every result retains unknown actual current, no PD claim and no charging approval. Synthetic fixtures are not device evidence.
