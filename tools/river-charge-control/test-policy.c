#include "policy.h"

#include <assert.h>
#include <stdio.h>

int main(void)
{
    const struct river_charge_sample baseline = {
        .id = 3, .source_generation = 2, .measured_ms = 1000, .voltage_uv = 3802000,
        .dcdc_path = 0x95, .usb_typec = 0x29, .apsd_status = 0x11, .apsd_result = 1,
        .input_configured = 10, .input_settled = 10, .input_max = 10,
        .charge_error = 8, .pack_temperature_decic = 265,
        .pack_scud_confirmed = true, .adc_restored = true, .source_sample_coherent = true,
    };
    struct river_charge_permit permit;
    assert(river_charge_trial_permit(&baseline, 1001, 25001, &permit));
    assert(permit.sample_id == 3 && permit.source_generation == 2 && permit.expires_ms == 25001);
    assert(permit.limits.current_ua == 300000 && permit.limits.voltage_uv == 4200000);
    assert(!river_charge_trial_permit(&baseline, 999, 1001, &permit));
    assert(!river_charge_trial_permit(&baseline, 3000, 3001, &permit));
    assert(!river_charge_trial_permit(&baseline, 1001, 1001, &permit));
    assert(!river_charge_trial_permit(&baseline, 1001, 25002, &permit));

    for (unsigned value = 0; value < 256; value++) {
        struct river_charge_sample s = baseline;
        s.dcdc_path = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) ==
            ((value & 0x11) == 0x11 && !(value & 0x48)));
        s = baseline;
        s.usb_typec = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == ((value & 1) && !(value & 0xd0)));
        s = baseline;
        s.apsd_status = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == ((value & 0x1f) == 0x11));
        s = baseline;
        s.apsd_result = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == ((value & 0x7f) == 1));
        s = baseline;
        s.input_settled = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == (value == 10));
        s = baseline;
        s.temperature_status = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == !(value & 0x3f));
        s = baseline;
        s.charge_error = value;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == !(value & 2));
    }
    for (int temperature = -400; temperature <= 800; temperature++) {
        struct river_charge_sample s = baseline;
        s.pack_temperature_decic = temperature;
        assert(river_charge_trial_permit(&s, 1001, 1100, &permit) == (temperature >= 150 && temperature < 400));
    }
    struct river_charge_sample missing = baseline;
    missing.adc_restored = false;
    permit.sample_id = 87;
    assert(!river_charge_trial_permit(&missing, 1001, 1100, &permit) && permit.sample_id == 87);
    missing = baseline;
    missing.pack_scud_confirmed = false;
    assert(!river_charge_trial_permit(&missing, 1001, 1100, &permit));
    missing = baseline;
    missing.source_sample_coherent = false;
    assert(!river_charge_trial_permit(&missing, 1001, 1100, &permit));
    puts("River SCUD trial policy rejected invalid sensor, input, thermal and cutoff states.");
}
