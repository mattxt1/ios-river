#ifndef RIVER_CHARGE_TRIAL_H
#define RIVER_CHARGE_TRIAL_H

#include "charger-pmic.h"

struct river_charge_trial_reading {
    uint64_t source_generation;
    uint64_t measured_ms;
    int32_t pack_current_ua;
    uint8_t command;
    uint8_t state;
    uint8_t temperature_status;
};

struct river_charge_trial_io {
    struct river_chgr_io registers;
    uint64_t (*now_ms)(void *context);
    bool (*sample)(void *context, struct river_charge_trial_reading *reading);
    void (*wait_ms)(void *context, unsigned duration);
};

struct river_charge_trial_report {
    unsigned completed_samples;
    unsigned charging_samples;
    unsigned positive_samples;
    int32_t peak_current_ua;
    bool command_accepted;
    bool stop_verified;
    bool limits_restored;
};

/* One short, supervised qualification. The caller holds the source and
 * charger lease and supplies a physically qualified independent cutoff.
 * Records positive pack current only from a source-matched live sample.
 */
struct river_charge_trial_report river_charge_run_trial(const struct river_charge_trial_io *io,
    void *context, const struct river_charge_permit *permit);

#endif
