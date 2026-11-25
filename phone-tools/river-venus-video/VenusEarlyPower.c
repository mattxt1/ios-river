#include "VenusEarlyPower.h"

static bool unwind(struct RiverVenusEarlyPower *state,
    const struct RiverVenusEarlyPowerIO *io, void *context)
{
    if (!io->ownedAndQuiescent(context) || state->parent.phase == RiverVenusDomainQuarantined ||
        state->core0.phase == RiverVenusDomainQuarantined || state->rate.phase == RiverVenusDomainQuarantined) {
        return false;
    }
    /* The exact VIDC driver disables clocks in clock-names order. No
     * wrapper clock register is needed during this clock-only phase. */
    for (unsigned branch = 0; branch < RiverVenusBranchCount; branch++) {
        if (state->confirmedBranches & (1U << branch)) {
            io->domain.waitUS(context, 100);
            if (!io->ownedAndQuiescent(context) ||
                io->branch(context, (enum RiverVenusBranch)branch, false) != RiverVenusWriteConfirmed) {
                return false;
            }
            state->confirmedBranches &= ~(1U << branch);
        }
    }
    if (state->rate.phase == RiverVenusDomainOwned && (!io->ownedAndQuiescent(context) ||
            !RiverVenusClockRestore(&state->rate, &io->rate, context))) {
        return false;
    }
    if (state->core0.phase == RiverVenusDomainOwned && (!io->ownedAndQuiescent(context) ||
            !RiverVenusDomainDisable(RiverVenusCore0, &state->core0, &io->domain, context, true))) {
        return false;
    }
    if (state->parent.phase == RiverVenusDomainOwned && (!io->ownedAndQuiescent(context) ||
            !RiverVenusDomainDisable(RiverVenusParent, &state->parent, &io->domain, context, true))) {
        return false;
    }
    state->phase = RiverVenusDomainIdle;
    return true;
}

bool RiverVenusEarlyPowerStart(struct RiverVenusEarlyPower *state,
    const struct RiverVenusEarlyPowerIO *io, void *context)
{
    if (!state || state->phase != RiverVenusDomainIdle || !io->ownedAndQuiescent(context)) {
        return false;
    }
    state->phase = RiverVenusDomainQuarantined;
    if (!RiverVenusDomainEnable(RiverVenusParent, &state->parent, &io->domain, context) ||
        !io->ownedAndQuiescent(context) ||
        !RiverVenusDomainEnable(RiverVenusCore0, &state->core0, &io->domain, context) ||
        !io->ownedAndQuiescent(context) || !RiverVenusClockConfigure(&state->rate, &io->rate, context)) {
        (void)unwind(state, io, context);
        return false;
    }
    for (unsigned branch = 0; branch < RiverVenusBranchCount; branch++) {
        if (!io->ownedAndQuiescent(context)) {
            return false;
        }
        enum RiverVenusWrite result = io->branch(context, (enum RiverVenusBranch)branch, true);
        if (result == RiverVenusWriteUnchanged) {
            (void)unwind(state, io, context);
            return false;
        }
        if (result != RiverVenusWriteConfirmed) {
            return false;
        }
        state->confirmedBranches |= 1U << branch;
    }
    if (!io->ownedAndQuiescent(context)) {
        return false;
    }
    state->phase = RiverVenusDomainOwned;
    return true;
}

bool RiverVenusEarlyPowerStop(struct RiverVenusEarlyPower *state,
    const struct RiverVenusEarlyPowerIO *io, void *context)
{
    if (!state || state->phase != RiverVenusDomainOwned || !io->ownedAndQuiescent(context)) {
        return false;
    }
    state->phase = RiverVenusDomainQuarantined;
    return unwind(state, io, context);
}
