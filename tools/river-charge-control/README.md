# River charger command sequencing

This portable C component consumes permits from a future charger policy and
sensor owner. A permit represents a fresh, calibrated pack and input sample,
an approved current and voltage, and the charger source generation under
which those decisions were made. For the PMI632, the component rejects
values outside River's board ceilings or off the supported register steps.

The controller verifies disable before changing limits, verifies the limits,
arms an independent cutoff, then permits enable. A new valid sample can
renew the cutoff. Reusing a sample cannot renew it or restart charging once
stopped. Loss of the permit, changed source generation, expired cutoff, or
failed update initiates disable. An ambiguous enable is followed by a stop
attempt and readback. The caller can distinguish a confirmed stop from an
uncertain outcome. A latched fault suppresses further enables in the same
ownership session.

The eventual adapter must own charger control exclusively and serialize the
component's calls. It must implement atomic qualification for source and
deadline at the effect boundary, return hardware readback, and validate a
cutoff that works even when the host stops renewing it. The component does
not acquire thermistor data, establish the USB input budget or determine
whether the installed pack may be charged. A portable fixture supplies
these conditions. No hardware adapter is registered by these files.

`thermistor.c` converts an already qualified PMI632 HC `0x4a` sample using
the Motorola B4250 table and integer interpolation. It refuses out-of-table
voltages and invalid ADC codes. The conversion never supplies a permit.

`adc-control.c` implements one fixed, bounded pack-channel transaction for
the portable controller. It preserves the stock configuration masks, rejects
a busy or already enabled bank, and requires a pending-to-EOC transition
after its own request. It publishes the result only after verifying channel
and status and completing the backend's cleanup. The backend must verify
USR ownership, prove coexistence with firmware and thermal requesters, and provide
bounded cancellation and restoration. An unconfirmed finish makes that
ADC ownership session unusable. The portable code does not map or write
device registers.

Host qualification from this directory:

```sh
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined \
    charge-control.c thermistor.c test.c -o /absolute/local/workspace/river-charge-control-test
/absolute/local/workspace/river-charge-control-test
clang -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined \
    adc-control.c adc-spmi-v2.c test-adc-control.c -o /absolute/local/workspace/river-adc-control-test
/absolute/local/workspace/river-adc-control-test
```
