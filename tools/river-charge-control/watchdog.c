#include "watchdog.h"

enum {
    ENABLE_MASK = 0xc2,   /* AFP trigger, bark IRQ, timer on plugin. */
    ON_PLUGIN = 0x42,    /* Enable bark IRQ and plug-in timer, AFP off. */
    TIMING_MASK = 0x8f,  /* Charge cutoff on bite, bark and bite durations. */
    TIMING = 0x83,       /* Cutoff enabled, 16 s bark and 8 s bite setting. */
};

static bool
update(const struct river_wdog_backend *io, void *context,
    enum river_wdog_register reg, uint8_t mask, uint8_t value)
{
    uint8_t old;
    uint8_t observed;
    return io->read(context, reg, &old) &&
        ((old & mask) == value || io->write_masked(context, reg, mask, value)) &&
        io->read(context, reg, &observed) && observed == ((old & ~mask) | value);
}

bool
river_wdog_restore(struct river_wdog *state, const struct river_wdog_backend *io, void *context)
{
    if (!state->saved) {
        return !state->fault;
    }
    if (!io->verified_disabled(context) ||
        !update(io, context, RIVER_WDOG_ENABLE, ENABLE_MASK, state->original_enable & ENABLE_MASK) ||
        !io->verified_disabled(context) ||
        !update(io, context, RIVER_WDOG_TIMING, TIMING_MASK, state->original_timing & TIMING_MASK)) {
        state->fault = true;
        state->configured = false;
        return false;
    }
    state->saved = false;
    state->configured = false;
    return true;
}

bool
river_wdog_prepare(struct river_wdog *state, const struct river_wdog_backend *io, void *context)
{
    if (state->saved || state->fault || !io->verified_unplugged_and_disabled(context) ||
        !io->read(context, RIVER_WDOG_ENABLE, &state->original_enable) ||
        (state->original_enable & ENABLE_MASK) ||
        !io->read(context, RIVER_WDOG_TIMING, &state->original_timing)) {
        return false;
    }
    state->saved = true;
    if (io->verified_unplugged_and_disabled(context) &&
        update(io, context, RIVER_WDOG_TIMING, TIMING_MASK, TIMING) &&
        io->verified_unplugged_and_disabled(context) &&
        update(io, context, RIVER_WDOG_ENABLE, ENABLE_MASK, ON_PLUGIN) &&
        io->verified_unplugged_and_disabled(context)) {
        state->configured = true;
        return true;
    }
    state->fault = true;
    (void)river_wdog_restore(state, io, context);
    return false;
}
