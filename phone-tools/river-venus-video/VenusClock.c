#include "VenusClock.h"

enum { ConfigMask = 0x371f, Update = 1, Dirty = 0xf0 };

static const enum RiverVenusClockRegister fields[] = {
    RiverVenusClockM, RiverVenusClockN, RiverVenusClockD, RiverVenusClockConfig,
};
static const uint32_t masks[] = {UINT32_MAX, UINT32_MAX, RiverVenusClockDMask, ConfigMask};

static bool stable(const struct RiverVenusClockIO *io, void *context)
{
    uint32_t command;
    return io->ready(context) && io->read(context, RiverVenusClockCommand, &command) &&
        !(command & (Update | Dirty));
}

static bool apply(const struct RiverVenusClockIO *io, void *context, const uint32_t config[4])
{
    for (unsigned i = 0; i < 4; i++) {
        uint32_t mask = masks[i];
        if (!io->ready(context) || io->write(context, fields[i], mask, config[i] & mask) != RiverVenusWriteConfirmed) {
            return false;
        }
    }
    if (!io->ready(context) || io->write(context, RiverVenusClockCommand, Update, Update) != RiverVenusWriteConfirmed) {
        return false;
    }
    for (unsigned i = 0; i < 500; i++) {
        uint32_t command;
        if (!io->ready(context) || !io->read(context, RiverVenusClockCommand, &command)) {
            return false;
        }
        if (!(command & (Update | Dirty))) {
            for (unsigned field = 0; field < 4; field++) {
                uint32_t actual;
                uint32_t mask = masks[field];
                if (!io->read(context, fields[field], &actual) || (actual & mask) != (config[field] & mask)) {
                    return false;
                }
            }
            return true;
        }
        io->waitUS(context, 1);
    }
    return false;
}

bool RiverVenusClockConfigure(struct RiverVenusClockState *state, const struct RiverVenusClockIO *io, void *context)
{
    if (!state || state->phase != RiverVenusDomainIdle || !stable(io, context)) {
        return false;
    }
    for (unsigned i = 0; i < 4; i++) {
        if (!io->read(context, fields[i], &state->original[i])) {
            return false;
        }
    }
    if (!stable(io, context)) {
        return false;
    }
    /* Motorola F(114290000, gpll0_main_div2, 3.5, 0, 0). The live
     * MSM8953 Venus D register retains only the low 16 bits of ~N. */
    const uint32_t selected[] = {0, 0, RiverVenusClockDMask, 0x406};
    state->phase = RiverVenusDomainQuarantined;
    if (!apply(io, context, selected)) {
        return false;
    }
    state->phase = RiverVenusDomainOwned;
    return true;
}

bool RiverVenusClockRestore(struct RiverVenusClockState *state, const struct RiverVenusClockIO *io, void *context)
{
    if (!state || state->phase == RiverVenusDomainIdle || !stable(io, context)) {
        return false;
    }
    state->phase = RiverVenusDomainQuarantined;
    if (!apply(io, context, state->original)) {
        return false;
    }
    state->phase = RiverVenusDomainIdle;
    return true;
}
