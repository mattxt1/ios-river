#ifndef RIVER_VENUS_HFI_DECODE_H
#define RIVER_VENUS_HFI_DECODE_H

#include "HFIPageTable.h"

enum RiverHFIDecodeCommand {
    RiverHFIBeginSession, RiverHFILoadResources, RiverHFIStartSession,
    RiverHFIStopSession, RiverHFIReleaseResources, RiverHFIEndSession, RiverHFIAbortSession,
};

enum RiverHFIInternalBufferType {
    RiverHFIPersist = 4, RiverHFIPersist1 = 5,
    RiverHFIScratch = 0x01000001, RiverHFIScratch1 = 0x01000005, RiverHFIScratch2 = 0x01000006,
};

enum { RiverHFIMaxDecodeCommandBytes = 60 };
enum RiverHFIInputFormat { RiverHFIInputFrameSize, RiverHFIOutputFrameSize, RiverHFIOutputNV12, RiverHFIInputAnnexB };
enum { RiverHFIMaxRequirements = 16 };

struct RiverHFIBufferRequirement {
    uint32_t type, size, regionBytes, held, minimum, actual, contiguous, alignment;
};

struct RiverHFIBufferRequirements {
    unsigned count;
    struct RiverHFIBufferRequirement buffers[RiverHFIMaxRequirements];
};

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
/* Successful parsing conveys the returned firmware error separately.
 * INIT properties are opaque; check capabilities before configuring decode. */
bool RiverHFIReadControlDone(const uint8_t *packet, size_t bytes, uint32_t session,
    enum RiverHFIDecodeCommand command, uint32_t *error);
size_t RiverHFIDecodeSetFormat(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIInputFormat format, uint32_t width, uint32_t height);
size_t RiverHFIRequestRequirements(uint8_t *output, size_t capacity, uint32_t session);
bool RiverHFIReadRequirements(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIBufferRequirements *requirements);
/* The caller retains DMA ownership until a matching successful release
 * response or independently verified shutdown. One internal buffer per packet. */
size_t RiverHFISetInternalBuffer(uint8_t *output, size_t capacity, uint32_t session,
    const struct RiverHFIBufferRequirement *requirement, struct RiverHFIDecodeBuffer buffer, bool release);
bool RiverHFIReadInternalRelease(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, uint32_t *error);
size_t RiverHFIQueueCompressedFrame(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, uint32_t filledBytes, uint64_t timestampUS, bool endOfStream);
bool RiverHFIReadCompressedDone(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, size_t submittedBytes, uint32_t *error);
size_t RiverHFIQueueVideoOutput(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer);
bool RiverHFIReadVideoOutput(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer owned, struct RiverHFICompletedFrame *frame);

#endif
