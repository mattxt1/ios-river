#include "VenusPowerDomain.h"

/* Exact Motorola gdsc.c with River's software-controlled, unclamped
 * Venus parent/core0 devices. Mode, retention and reset stay unchanged.
 */
static const uint32_t powered = UINT32_C(1) << 31;
static const uint32_t hardwareControl = UINT32_C(1) << 1;
static const uint32_t softwareOverride = UINT32_C(1) << 2;
static const uint32_t softwareCollapse = UINT32_C(1);
static const uint32_t timingMask = UINT32_C(0x00fff000);
static const uint32_t stockTiming = UINT32_C(0x00282000);

static bool set_power(enum RiverVenusDomain domain, struct RiverVenusDomainLease *state,
    const struct RiverVenusDomainIO *io, void *context, bool on)
{
    uint32_t value;
    if ((domain != RiverVenusParent && domain != RiverVenusCore0) ||
        !state || state->phase != (on ? RiverVenusDomainIdle : RiverVenusDomainOwned) ||
        !io->ownsDependencies(context, domain) || !io->read(context, domain, &value)) {
        return false;
    }
    const uint32_t mask = powered | hardwareControl | softwareOverride | softwareCollapse;
    if ((value & mask) != (on ? softwareCollapse : powered)) {
        /* Do not change a hardware-controlled or externally held domain. */
        return false;
    }
    if (on) {
        state->originalTiming = value & timingMask;
        if (state->originalTiming != stockTiming) {
            state->phase = RiverVenusDomainQuarantined;
            enum RiverVenusWrite timing = io->writeMasked(context, domain, value, timingMask, stockTiming);
            if (timing == RiverVenusWriteUnchanged) {
                state->phase = RiverVenusDomainIdle;
                return false;
            }
            if (timing != RiverVenusWriteConfirmed || !io->read(context, domain, &value) ||
                (value & (mask | timingMask)) != (softwareCollapse | stockTiming)) {
                return false;
            }
        }
    }
    enum RiverVenusWrite result = io->writeMasked(context, domain, value, softwareCollapse,
        on ? 0 : softwareCollapse);
    if (result == RiverVenusWriteUnchanged) {
        return false;
    }
    state->phase = RiverVenusDomainQuarantined;
    if (result != RiverVenusWriteConfirmed) {
        return false;
    }
    io->waitUS(context, 1);
    for (unsigned i = 0; i < 100; i++) {
        if (!io->read(context, domain, &value) || (value & (hardwareControl | softwareOverride))) {
            return false;
        }
        if ((value & mask) == (on ? powered : softwareCollapse)) {
            if (on) {
                io->waitUS(context, 2);
                if (!io->read(context, domain, &value) || (value & mask) != powered) {
                    return false;
                }
            }
            if (!on && (value & timingMask) != state->originalTiming) {
                if (io->writeMasked(context, domain, value, timingMask, state->originalTiming) !=
                        RiverVenusWriteConfirmed || !io->read(context, domain, &value) ||
                    (value & (mask | timingMask)) != (softwareCollapse | state->originalTiming)) {
                    return false;
                }
            }
            state->phase = on ? RiverVenusDomainOwned : RiverVenusDomainIdle;
            return true;
        }
        io->waitUS(context, 1);
    }
    return false;
}

bool RiverVenusDomainEnable(enum RiverVenusDomain domain, struct RiverVenusDomainLease *state,
    const struct RiverVenusDomainIO *io, void *context)
{
    return set_power(domain, state, io, context, true);
}

bool RiverVenusDomainDisable(enum RiverVenusDomain domain, struct RiverVenusDomainLease *state,
    const struct RiverVenusDomainIO *io, void *context, bool quiesced)
{
    return quiesced && set_power(domain, state, io, context, false);
}
