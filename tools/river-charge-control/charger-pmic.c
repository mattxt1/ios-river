#include "charger-pmic.h"

bool
river_chgr_limit_codes(struct river_charge_limits limits, uint8_t *fcc, uint8_t *fv)
{
    if (!fcc || !fv || !limits.current_ua || limits.current_ua > 3000000 ||
        limits.current_ua % 50000 || limits.voltage_uv < 3600000 || limits.voltage_uv > 4400000 ||
        limits.voltage_uv % 10000) {
        return false;
    }
    *fcc = limits.current_ua / 50000;
    *fv = (limits.voltage_uv - 3600000) / 10000;
    return true;
}

static bool
disabled(const struct river_chgr_io *io, void *context)
{
    uint8_t command, state;
    return io->read(context, RIVER_CHGR_ENABLE, &command) && !(command & 1) &&
        io->read(context, RIVER_CHGR_STATUS, &state) && (state & 7) == 7;
}

static bool
verify_write(const struct river_chgr_io *io, void *context, enum river_chgr_reg reg, uint8_t mask, uint8_t value)
{
    uint8_t actual;
    return io->write(context, reg, mask, value) &&
        io->read(context, reg, &actual) && (actual & mask) == value;
}

bool
river_chgr_restore_limits(struct river_chgr_limits_state *state, const struct river_chgr_io *io, void *context)
{
    if (!state->saved) {
        return true;
    }
    if (!disabled(io, context)) {
        return false;
    }
    bool voltage = verify_write(io, context, RIVER_CHGR_FV, 0xff, state->original_fv);
    bool current = disabled(io, context) && verify_write(io, context, RIVER_CHGR_FCC, 0xff, state->original_fcc);
    if (!voltage || !current || !disabled(io, context)) {
        return false;
    }
    state->saved = false;
    return true;
}

bool
river_chgr_prepare_limits(struct river_chgr_limits_state *state, const struct river_chgr_io *io,
    void *context, const struct river_charge_permit *permit)
{
    uint8_t fcc, fv;
    if (state->saved || !permit || !river_chgr_limit_codes(permit->limits, &fcc, &fv) ||
        !disabled(io, context) || !io->sample_current(context, permit) ||
        !io->read(context, RIVER_CHGR_FCC, &state->original_fcc) ||
        !io->read(context, RIVER_CHGR_FV, &state->original_fv)) {
        return false;
    }
    state->saved = true;
    if (disabled(io, context) && io->sample_current(context, permit) &&
        verify_write(io, context, RIVER_CHGR_FCC, 0xff, fcc) &&
        disabled(io, context) && io->sample_current(context, permit) &&
        verify_write(io, context, RIVER_CHGR_FV, 0xff, fv) &&
        disabled(io, context) && io->sample_current(context, permit)) {
        return true;
    }
    (void)river_chgr_restore_limits(state, io, context);
    return false;
}

bool
river_chgr_disable(const struct river_chgr_io *io, void *context)
{
    if (disabled(io, context)) {
        return true;
    }
    return verify_write(io, context, RIVER_CHGR_ENABLE, 1, 0) && disabled(io, context);
}

bool
river_chgr_enable(const struct river_chgr_io *io, void *context, const struct river_charge_permit *permit)
{
    uint8_t fcc, fv, actual;
    if (!permit || !river_chgr_limit_codes(permit->limits, &fcc, &fv) || !disabled(io, context) ||
        !io->read(context, RIVER_CHGR_FCC, &actual) || actual != fcc ||
        !io->read(context, RIVER_CHGR_FV, &actual) || actual != fv ||
        !io->cutoff_current(context, permit) || !io->sample_current(context, permit)) {
        return false;
    }
    if (verify_write(io, context, RIVER_CHGR_ENABLE, 1, 1) &&
        io->cutoff_current(context, permit) && io->sample_current(context, permit)) {
        return true;
    }
    (void)river_chgr_disable(io, context);
    return false;
}
