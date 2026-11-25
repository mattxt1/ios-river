#ifndef RIVER_CHARGE_POLICY_H
#define RIVER_CHARGE_POLICY_H

#include "charge-control.h"

/* Known-good, same-source snapshot from the PMIC and fresh SCUD ADC result. */
struct river_charge_sample {
    uint64_t id;
    uint64_t source_generation;
    uint64_t measured_ms;
    uint32_t voltage_uv;
    uint8_t dcdc_path;
    uint8_t usb_typec;
    uint8_t apsd_status;
    uint8_t apsd_result;
    uint8_t input_configured;
    uint8_t input_settled;
    uint8_t input_max;
    uint8_t charge_error;
    uint8_t temperature_status;
    int pack_temperature_decic;
    bool pack_scud_confirmed;
    bool adc_restored;
    bool source_sample_coherent;
};

/* Initial supervised policy for the observed 500 mA SDP source. Calibrated,
 * fresh inputs and a separately qualified hardware cutoff are mandatory.
 * The production profile and source limits require separate qualification.
 */
bool river_charge_trial_permit(const struct river_charge_sample *sample, uint64_t now_ms,
    uint64_t hardware_cutoff_ms, struct river_charge_permit *permit);

#endif
