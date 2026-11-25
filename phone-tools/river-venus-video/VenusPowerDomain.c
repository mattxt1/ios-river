#include "VenusPowerDomain.h"

/* Exact Motorola gdsc.c with River's software-controlled, unclamped
 * Venus parent/core0 devices. Mode, retention and reset stay unchanged.
 */
static const uint32_t powered = UINT32_C(1) << 31;
static const uint32_t hardwareControl = UINT32_C(1) << 1;
static const uint32_t softwareCollapse = UINT32_C(1);

static bool set_power(enum RiverVenusDomain domain, enum RiverVenusDomainState *state,
    const struct RiverVenusDomainIO *io, void *context, bool on)
{
    uint32_t value;
    if ((domain != RiverVenusParent && domain != RiverVenusCore0) ||
        !state || *state != (on ? RiverVenusDomainIdle : RiverVenusDomainOwned) ||
        !io->ownsDependencies(context, domain) || !io->read(context, domain, &value)) {
        return false;
    }
    const uint32_t mask = powered | hardwareControl | softwareCollapse;
    if ((value & mask) != (on ? softwareCollapse : powered)) {
        /* Do not change a hardware-controlled or externally held domain. */
        return false;
    }
    enum RiverVenusWrite result = io->setCollapse(context, domain, value, !on);
    if (result == RiverVenusWriteUnchanged) {
        return false;
    }
    *state = RiverVenusDomainQuarantined;
    if (result != RiverVenusWriteConfirmed) {
        return false;
    }
    io->waitUS(context, 1);
    for (unsigned i = 0; i < 100; i++) {
        if (!io->read(context, domain, &value) || (value & hardwareControl)) {
            return false;
        }
        if ((value & mask) == (on ? powered : softwareCollapse)) {
            if (on) {
                io->waitUS(context, 2);
                if (!io->read(context, domain, &value) || (value & mask) != powered) {
                    return false;
                }
            }
            *state = on ? RiverVenusDomainOwned : RiverVenusDomainIdle;
            return true;
        }
        io->waitUS(context, 1);
    }
    return false;
}

bool RiverVenusDomainEnable(enum RiverVenusDomain domain, enum RiverVenusDomainState *state,
    const struct RiverVenusDomainIO *io, void *context)
{
    return set_power(domain, state, io, context, true);
}

bool RiverVenusDomainDisable(enum RiverVenusDomain domain, enum RiverVenusDomainState *state,
    const struct RiverVenusDomainIO *io, void *context, bool quiesced)
{
    return quiesced && set_power(domain, state, io, context, false);
}
