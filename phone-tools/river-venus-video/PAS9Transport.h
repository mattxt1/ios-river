#ifndef RIVER_VENUS_PAS9_TRANSPORT_H
#define RIVER_VENUS_PAS9_TRANSPORT_H

#include "PILBundle.h"

enum RiverPAS9Step { RiverPAS9InitImage, RiverPAS9MemorySetup, RiverPAS9Authenticate, RiverPAS9Shutdown };
enum RiverSCMCompletion { RiverSCMNotIssued, RiverSCMReturned, RiverSCMResumeExhausted };
enum { RiverVenusPILMetadataBytes = 6812 };

#define RIVER_PAS9_PHYSICAL_BASE UINT64_C(0x80000000)

struct RiverPAS9Request {
    uint64_t function, arginfo, args[3];
};

struct RiverSCMReply {
    enum RiverSCMCompletion completion;
    int64_t status;
    uint64_t secureResult;
};

/* The caller holds the current resource and secure-call owners. The held
 * callback delegates actual lifetime, exclusivity, permissions and cache
 * checks to those owners. No local bitmask can confer them. */
struct RiverPAS9Transport {
    bool (*held)(void *context, enum RiverPAS9Step step);
    struct RiverSCMReply (*invoke)(void *context, const struct RiverPAS9Request *request);
    void *context;
};

static inline bool RiverPAS9Request(enum RiverPAS9Step step, struct RiverPAS9Request *request)
{
    if (!request) {
        return false;
    }
    struct RiverPAS9Request call = {.args = {9, 0, 0}};
    switch (step) {
    case RiverPAS9InitImage:
        /* Standard ARMv8 PIL call, SCM_ARGS(2, SCM_VAL, SCM_RW).
         * The original MDT is staged at region_start, like the stock loader. */
        call.function = UINT64_C(0x42000201);
        call.arginfo = 0x82;
        call.args[1] = RIVER_PAS9_PHYSICAL_BASE;
        break;
    case RiverPAS9MemorySetup:
        call.function = UINT64_C(0x42000202);
        call.arginfo = 3;
        call.args[1] = RIVER_PAS9_PHYSICAL_BASE;
        call.args[2] = RiverVenusPILImageBytes;
        break;
    case RiverPAS9Authenticate:
        call.function = UINT64_C(0x42000205);
        call.arginfo = 1;
        break;
    case RiverPAS9Shutdown:
        call.function = UINT64_C(0x42000206);
        call.arginfo = 1;
        break;
    default:
        return false;
    }
    *request = call;
    return true;
}

static inline struct RiverSCMReply
RiverPAS9Call(const struct RiverPAS9Transport *transport, enum RiverPAS9Step step)
{
    struct RiverPAS9Request request;
    if (!transport || !transport->held || !transport->invoke || !RiverPAS9Request(step, &request) ||
        !transport->held(transport->context, step)) {
        return (struct RiverSCMReply){.completion = RiverSCMNotIssued};
    }
    /* The underlying SMC transport must separately distinguish returned -1
     * from resume exhaustion. This layer never resends a PAS action. */
    return transport->invoke(transport->context, &request);
}

#endif
