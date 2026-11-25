#ifndef RIVER_CHARGER_PMIC_H
#define RIVER_CHARGER_PMIC_H

#include "charge-control.h"

enum river_chgr_reg {
    RIVER_CHGR_STATUS = 0x06,
    RIVER_CHGR_ENABLE = 0x42,
    RIVER_CHGR_FCC = 0x61,
    RIVER_CHGR_FV = 0x70,
};

struct river_chgr_io {
    bool (*read)(void *context, enum river_chgr_reg reg, uint8_t *value);
    bool (*write)(void *context, enum river_chgr_reg reg, uint8_t mask, uint8_t value);
    bool (*sample_current)(void *context, const struct river_charge_permit *permit);
    /* A cutoff cannot be inferred from watchdog configuration alone. */
    bool (*cutoff_current)(void *context, const struct river_charge_permit *permit);
};

struct river_chgr_limits_state {
    uint8_t original_fcc;
    uint8_t original_fv;
    bool saved;
};

bool river_chgr_limit_codes(struct river_charge_limits limits, uint8_t *fcc, uint8_t *fv);
bool river_chgr_prepare_limits(struct river_chgr_limits_state *state, const struct river_chgr_io *io,
    void *context, const struct river_charge_permit *permit);
bool river_chgr_disable(const struct river_chgr_io *io, void *context);
bool river_chgr_enable(const struct river_chgr_io *io, void *context, const struct river_charge_permit *permit);
bool river_chgr_restore_limits(struct river_chgr_limits_state *state, const struct river_chgr_io *io,
    void *context);

#endif
