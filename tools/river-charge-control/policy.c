#include "policy.h"

enum {
    InputBudget500mA = 10,
    ValidUSBPath = 0x11,
    USBStoppedOrDCPath = 0x48,
    TypeCSourceOrFault = 0xd0,
    TypeCAttached = 1,
    APSDDoneAndEnumeration = 0x11,
    APSDQuickChargeFlags = 0x0e,
    APSDResultMask = 0x7f,
    APSDStandardDownstream = 1,
    BatteryOvervoltage = 0x02,
    PackThermalFlags = 0x3f,
    TrialSampleMaxAgeMS = 2000,
    TrialHardwareCutoffMaxMS = 24000,
};

bool river_charge_trial_permit(const struct river_charge_sample *s, uint64_t now_ms,
    uint64_t hardware_cutoff_ms, struct river_charge_permit *permit)
{
    if (!s || !permit || !s->id || !s->source_generation ||
        !s->pack_scud_confirmed || !s->adc_restored || !s->source_sample_coherent ||
        s->measured_ms > now_ms || now_ms - s->measured_ms >= TrialSampleMaxAgeMS ||
        hardware_cutoff_ms <= now_ms || hardware_cutoff_ms - now_ms > TrialHardwareCutoffMaxMS ||
        (s->dcdc_path & ValidUSBPath) != ValidUSBPath || (s->dcdc_path & USBStoppedOrDCPath) ||
        !(s->usb_typec & TypeCAttached) || (s->usb_typec & TypeCSourceOrFault) ||
        (s->apsd_status & APSDDoneAndEnumeration) != APSDDoneAndEnumeration ||
        (s->apsd_status & APSDQuickChargeFlags) || (s->apsd_result & APSDResultMask) != APSDStandardDownstream ||
        s->input_configured != InputBudget500mA || s->input_settled != InputBudget500mA ||
        s->input_max != InputBudget500mA || (s->charge_error & BatteryOvervoltage) ||
        (s->temperature_status & PackThermalFlags) ||
        s->pack_temperature_decic < 150 || s->pack_temperature_decic >= 400 ||
        s->voltage_uv < 3500000 || s->voltage_uv >= 4100000) {
        return false;
    }

    /* Trial settings below the confirmed board and input ceilings. */
    *permit = (struct river_charge_permit){
        .sample_id = s->id,
        .source_generation = s->source_generation,
        .expires_ms = hardware_cutoff_ms,
        .limits = {300000, 4200000},
    };
    return true;
}
