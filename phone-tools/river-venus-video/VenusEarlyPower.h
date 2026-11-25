#ifndef RIVER_VENUS_EARLY_POWER_H
#define RIVER_VENUS_EARLY_POWER_H

#include "VenusClock.h"

enum RiverVenusBranch {
    RiverVenusBranchCore, RiverVenusBranchCore0, RiverVenusBranchAHB, RiverVenusBranchAXI,
    RiverVenusBranchCount,
};

struct RiverVenusEarlyPowerIO {
    struct RiverVenusDomainIO domain;
    struct RiverVenusClockIO rate;
    /* Includes exclusive GCC ownership and physical non-use by firmware.
     * The run does not acquire or release shared rail and fabric votes. */
    bool (*ownedAndQuiescent)(void *context);
    enum RiverVenusWrite (*branch)(void *context, enum RiverVenusBranch branch, bool on);
};

struct RiverVenusEarlyPower {
    struct RiverVenusDomainLease parent;
    struct RiverVenusDomainLease core0;
    struct RiverVenusClockState rate;
    unsigned confirmedBranches;
    enum RiverVenusDomainState phase;
};

/* One serialized owner. The resource owner must keep its votes through
 * both calls. In quarantine the caller retains its dependencies and
 * cannot start, stop, or hand these resources to PAS or the decoder. */
bool RiverVenusEarlyPowerStart(struct RiverVenusEarlyPower *state,
    const struct RiverVenusEarlyPowerIO *io, void *context);
bool RiverVenusEarlyPowerStop(struct RiverVenusEarlyPower *state,
    const struct RiverVenusEarlyPowerIO *io, void *context);

#endif
