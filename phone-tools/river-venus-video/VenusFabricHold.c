#include "VenusFabricHold.h"

bool
RiverVenusHoldFabric(struct RiverFabricHold *hold, const struct RiverFabricHoldIO *io, void *context)
{
    if (!hold || !io || !io->qualified || !io->request || hold->phase != RiverFabricFresh ||
        hold->attempted || !io->qualified(context)) {
        return false;
    }
    hold->phase = RiverFabricQuarantined;
    uint32_t last = 0;
    for (unsigned index = 0; index < 4; index++) {
        if (!io->qualified(context)) {
            return false;
        }
        hold->attempted++;
        struct RiverFabricRateReply reply = io->request(context, index % 2 == 0 ? RiverFabricSYSMMNOC : RiverFabricBIMC,
            index < 2 ? RiverFabricActive : RiverFabricDual, RiverFabricStockHandoffKHz);
        hold->replies[index] = reply;
        if (reply.result != RiverFabricRateAcked || reply.id <= last) {
            return false;
        }
        last = reply.id;
    }
    if (!io->qualified(context)) {
        return false;
    }
    hold->phase = RiverFabricRetained;
    return true;
}
