#ifndef RIVER_VENUS_HFI_DECODE_H
#define RIVER_VENUS_HFI_DECODE_H

#include "HFIPageTable.h"

enum RiverHFIDecodeCommand {
    RiverHFIBeginSession, RiverHFILoadResources, RiverHFIStartSession,
    RiverHFIStopSession, RiverHFIReleaseResources, RiverHFIEndSession, RiverHFIAbortSession,
};

enum { RiverHFIMaxDecodeCommandBytes = 60 };

struct RiverHFIDecodeBuffer {
    /* Input carries a nonzero client tag. Primary output is matched by IOVA. */
    uint32_t iova, capacity, tag;
};

struct RiverHFICompletedFrame {
    uint64_t timestampUS;
    uint32_t width, height, offset, payloadBytes, flags, error;
};

/* The caller owns buffer mapping, duration, session IDs and cache handoff. */
size_t RiverHFIDecodeControl(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIDecodeCommand command);
size_t RiverHFIQueueCompressedFrame(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, uint32_t filledBytes, uint64_t timestampUS, bool endOfStream);
size_t RiverHFIQueueVideoOutput(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer);
bool RiverHFIReadVideoOutput(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer owned, struct RiverHFICompletedFrame *frame);

#endif
