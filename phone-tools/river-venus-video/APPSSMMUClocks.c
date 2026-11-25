#include "APPSSMMUClocks.h"

enum {
    TCUVote = 1u << 1,
    TBUVote = 1u << 5,
    ConfigVote = 1u << 12,
    HaltCheckAttempts = 500,
};

static bool
running(const struct RiverSMMUClockIO *io, void *context, enum RiverSMMUClockRegister reg)
{
    for (unsigned attempt = 0; attempt < HaltCheckAttempts; attempt++) {
        uint32_t value;
        if (!io->ownsVote(context) || !io->read(context, reg, &value)) {
            return false;
        }
        unsigned status = value >> 28;
        if (status == 0 || status == 2) {
            return true;
        }
        io->waitUS(context, 1);
    }
    return false;
}

bool
RiverSMMUHoldClocks(struct RiverSMMUClocks *state, const struct RiverSMMUClockIO *io,
    void *context, bool tbu)
{
    if (!state || !io || !io->ownsVote || !io->read || !io->replaceVote || !io->waitUS ||
        state->phase != RiverSMMUClocksFresh || !io->ownsVote(context)) {
        return false;
    }
    uint32_t original;
    if (!io->read(context, RiverSMMUAPVote, &original)) {
        return false;
    }
    const uint32_t mask = ConfigVote | TCUVote | (tbu ? TBUVote : 0);
    const uint32_t requested = original | mask;
    /* A failed confirmation leaves any received vote held. */
    state->phase = RiverSMMUClocksUncertain;
    state->initialVote = original;
    state->heldMask = mask;
    if (requested != original && (!io->ownsVote(context) || !io->replaceVote(context, original, requested))) {
        return false;
    }
    uint32_t before, after;
    if (!io->ownsVote(context) || !io->read(context, RiverSMMUAPVote, &before) || before != requested ||
        !running(io, context, RiverSMMUConfigStatus) || !running(io, context, RiverSMMUTCUStatus) ||
        (tbu && !running(io, context, RiverSMMUTBUStatus)) ||
        !io->ownsVote(context) || !io->read(context, RiverSMMUAPVote, &after) || after != before) {
        return false;
    }
    state->phase = RiverSMMUClocksHeld;
    return true;
}
