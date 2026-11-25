#ifndef RIVER_VENUS_HFI_BUFFER_PLAN_H
#define RIVER_VENUS_HFI_BUFFER_PLAN_H

#include "HFIDecode.h"

enum { RiverHFIMaxDecodeBuffers = 64, RiverHFIDMABackingPageBytes = 16384 };

struct RiverHFIPlannedBuffer {
    uint32_t type;
    struct RiverHFIDecodeBuffer buffer;
};

struct RiverHFIBufferPlan {
    unsigned count, inputs, outputs;
    uint32_t arenaBytes;
    struct RiverHFIPlannedBuffer buffers[RiverHFIMaxDecodeBuffers];
};

/* Plan a fixed, non-overlapping IOVA layout after negotiating primary
 * static linear NV12. No mapping or ownership is conferred here.
 * Separate metadata and secondary output are outside this first route. */
bool RiverHFIPlanDecodeBuffers(const struct RiverHFIBufferRequirements *requirements,
    uint32_t width, uint32_t height, uint32_t arenaBytes, struct RiverHFIBufferPlan *plan);

#endif
