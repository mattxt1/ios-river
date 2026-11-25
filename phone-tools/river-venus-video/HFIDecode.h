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
enum RiverHFIBufferProperty {
    RiverHFIInputCount, RiverHFIOutputCount, RiverHFIOutputMinimumSize, RiverHFIOutputStaticMode,
};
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

enum RiverHFIOutputFlag {
    RiverHFIOutputDecodeOnly = 0x00000004,
    RiverHFIOutputCorrupt = 0x00000008,
    RiverHFIOutputCodecConfig = 0x00000080,
    RiverHFIOutputTimestampInvalid = 0x00000100,
    RiverHFIOutputDrop = 0x20000000,
};

struct RiverHFICompletedFrame {
    uint64_t timestampUS;
    uint32_t width, height, offset, payloadBytes, flags, error;
};

struct RiverHFIDecodeSupport {
    bool width, height, nv12, staticOutput, annexB;
};

/* The caller owns buffer mapping, duration, session IDs and cache handoff. */
size_t RiverHFIDecodeControl(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIDecodeCommand command);
/* Successful parsing conveys the returned firmware error separately.
 * INIT properties are opaque; check capabilities before configuring decode. */
bool RiverHFIReadControlDone(const uint8_t *packet, size_t bytes, uint32_t session,
    enum RiverHFIDecodeCommand command, uint32_t *error);
/* Decode support records from a successful H.264 decoder session reply.
 * A missing capability stays false. This checks the negotiated format,
 * while resource, allocation and individual stream checks remain separate. */
bool RiverHFIReadDecodeSupport(const uint8_t *packet, size_t bytes, uint32_t session,
    uint32_t width, uint32_t height, struct RiverHFIDecodeSupport *support);
size_t RiverHFIDecodeSetFormat(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIInputFormat format, uint32_t width, uint32_t height);
size_t RiverHFIRequestRequirements(uint8_t *output, size_t capacity, uint32_t session);
bool RiverHFIReadRequirements(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIBufferRequirements *requirements);
/* Session properties for the nonsecure primary-output static NV12 route. */
size_t RiverHFISetBufferProperty(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIBufferProperty property, uint32_t value);
/* The caller retains DMA ownership until a matching successful release
 * response or independently verified shutdown. One internal buffer per packet. */
size_t RiverHFISetInternalBuffer(uint8_t *output, size_t capacity, uint32_t session,
    const struct RiverHFIBufferRequirement *requirement, struct RiverHFIDecodeBuffer buffer, bool release);
size_t RiverHFISetStaticOutput(uint8_t *output, size_t capacity, uint32_t session,
    const struct RiverHFIBufferRequirement *requirement, struct RiverHFIDecodeBuffer buffer, bool release);
bool RiverHFIReadBufferRelease(const uint8_t *packet, size_t bytes, uint32_t session,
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
