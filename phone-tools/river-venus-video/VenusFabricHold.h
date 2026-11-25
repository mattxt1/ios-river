#ifndef RIVER_VENUS_FABRIC_HOLD_H
#define RIVER_VENUS_FABRIC_HOLD_H

#include <stdbool.h>
#include <stdint.h>

enum RiverFabricRateTarget { RiverFabricSYSMMNOC, RiverFabricBIMC };
enum RiverFabricRateContext { RiverFabricActive, RiverFabricDual };
enum RiverFabricRateResult {
    RiverFabricRateNotSent, RiverFabricRateAcked, RiverFabricRateUncertain,
};

struct RiverFabricRateReply {
    enum RiverFabricRateResult result;
    uint32_t id;
};

enum RiverFabricHoldPhase { RiverFabricFresh, RiverFabricRetained, RiverFabricQuarantined };

struct RiverFabricHold {
    enum RiverFabricHoldPhase phase;
    unsigned attempted;
    struct RiverFabricRateReply replies[4];
};

struct RiverFabricHoldIO {
    /* Owner must prove the running RPM policy, resource alias ownership,
     * matching retained ACTIVE/DUAL contract and an exclusive AP channel. */
    bool (*qualified)(void *context);
    struct RiverFabricRateReply (*request)(void *context, enum RiverFabricRateTarget target,
        enum RiverFabricRateContext set, uint32_t khz);
};

enum { RiverFabricStockHandoffKHz = 2147484 };

/* Source-qualified, boot-retained requests. Keep partial writes until reboot
 * and make no additional hardware request after ambiguity. ACK identifies a
 * request, not an unconditional effective clock rate or MMIO admission. */
bool RiverVenusHoldFabric(struct RiverFabricHold *hold, const struct RiverFabricHoldIO *io, void *context);

#endif
