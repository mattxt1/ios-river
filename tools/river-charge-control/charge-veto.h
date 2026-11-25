#ifndef RIVER_CHARGE_VETO_H
#define RIVER_CHARGE_VETO_H

#include "charger-pmic.h"
#include "jeita-compare.h"

enum {
    RiverVetoMaxPackUV = 4025000,
    RiverVetoFloatUV = 4100000,
    RiverVetoLimitUA = 100000,
};

struct river_veto_reading {
    struct river_jeita_context thermal;
    int32_t current_ua;
    uint32_t voltage_uv;
    uint8_t command, raw_state, raw_error;
    bool source_confirmed;
};

struct river_veto_io {
    struct river_chgr_io registers;
    bool (*read)(void *context, struct river_veto_reading *reading);
    bool (*start)(void *context, uint64_t deadline_ms);
    bool (*tighten_hot)(void *context, uint64_t deadline_ms);
    bool (*restore_hot)(void *context);
    uint64_t (*now_ms)(void *context);
    void (*wait_ms)(void *context, unsigned ms);
};

enum river_veto_poll_outcome {
    RiverVetoNoPoll, RiverVetoNoCurrent, RiverVetoReadFailed, RiverVetoGuardFailed, RiverVetoCurrentSeen,
};

struct river_veto_result {
    struct river_veto_reading last;
    unsigned polls, valid_polls;
    enum river_veto_poll_outcome poll_outcome;
    uint32_t initial_voltage_uv;
    int32_t initial_current_ua;
    bool attempted;
    bool enabled;
    bool positive_current_seen;
    bool threshold_changed;
    bool autonomous_veto_seen;
    bool stopped;
    bool thermal_restored;
    bool limits_restored;
    int32_t charging_current_ua;
    int32_t hot_current_ua;
};

/* One physically supervised qualification on a confirmed USB data source.
 * Actual pack temperature and ABL pack identity are qualified by
 * the native caller immediately before this function. The comparator is
 * deliberately tightened only after positive battery current is proved. */
struct river_veto_result river_charge_qualify_veto(const struct river_veto_io *io, void *context);

#endif
