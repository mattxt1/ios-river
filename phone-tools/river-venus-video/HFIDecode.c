#include "HFIDecode.h"

enum {
    SessionInit = 0x00010007, SessionEnd = 0x00010008, SessionAbort = 0x00210001,
    LoadResources = 0x00211001, StartSession = 0x00211002, StopSession = 0x00211003,
    EmptyBuffer = 0x00211004, FillBuffer = 0x00211005, ReleaseResources = 0x0021100c,
    FillBufferDone = 0x00221008, SetProperty = 0x00011001, GetProperty = 0x00211009,
    PropertyInfo = 0x00221009, BufferRequirements = 0x00202001,
};

static size_t copy_words(uint8_t *output, size_t capacity, const uint32_t *words, unsigned count)
{
    size_t length = count * sizeof(*words);
    if (!output || capacity < length) {
        return 0;
    }
    for (unsigned i = 0; i < count; i++) {
        for (unsigned byte = 0; byte < 4; byte++) {
            output[4 * i + byte] = (uint8_t)(words[i] >> (8 * byte));
        }
    }
    return length;
}

static uint32_t read_word(const uint8_t *packet, unsigned index)
{
    const uint8_t *p = packet + 4 * index;
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static bool data_buffer(struct RiverHFIDecodeBuffer buffer)
{
    /* The first allocation in the stock pool is reserved for HFI queues. */
    return buffer.iova >= RIVER_HFI_QUEUE_IOVA + RiverHFIUCRegionBytes && buffer.iova < 0xa1000000 &&
        !(buffer.iova & 4095) && buffer.capacity && buffer.capacity <= 0xa1000000 - buffer.iova;
}

size_t RiverHFIDecodeControl(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIDecodeCommand command)
{
    const uint32_t types[] = {SessionInit, LoadResources, StartSession, StopSession,
                              ReleaseResources, SessionEnd, SessionAbort};
    if (!session || (unsigned)command >= sizeof(types) / sizeof(*types)) {
        return 0;
    }
    /* Decoder domain and H.264 both use value 2 in the common ABI. */
    unsigned words = command == RiverHFIBeginSession ? 5 : 3;
    const uint32_t packet[] = {words * 4, types[command], session, 2, 2};
    return copy_words(output, capacity, packet, words);
}

size_t RiverHFIDecodeSetFormat(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIInputFormat format, uint32_t width, uint32_t height)
{
    if (!session) {
        return 0;
    }
    switch (format) {
    case RiverHFIInputFrameSize:
    case RiverHFIOutputFrameSize: {
        if (!width || !height || width > 4096 || height > 2176 || ((width | height) & 1)) {
            return 0;
        }
        uint32_t buffer = format == RiverHFIInputFrameSize ? 1 : 2;
        const uint32_t packet[] = {32, SetProperty, session, 1, 0x1001, buffer, width, height};
        return copy_words(output, capacity, packet, 8);
    }
    case RiverHFIOutputNV12: {
        const uint32_t packet[] = {28, SetProperty, session, 1, 0x1003, 2, 2};
        return copy_words(output, capacity, packet, 7);
    }
    case RiverHFIInputAnnexB: {
        const uint32_t packet[] = {24, SetProperty, session, 1, 0x100b, 1};
        return copy_words(output, capacity, packet, 6);
    }
    }
    return 0;
}

size_t RiverHFIRequestRequirements(uint8_t *output, size_t capacity, uint32_t session)
{
    const uint32_t packet[] = {20, GetProperty, session, 1, BufferRequirements};
    return session ? copy_words(output, capacity, packet, 5) : 0;
}

bool RiverHFIReadRequirements(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIBufferRequirements *requirements)
{
    const size_t header = 20, entry = 32;
    if (!packet || !requirements || !session || bytes < header + entry ||
        bytes > header + RiverHFIMaxRequirements * entry || (bytes - header) % entry ||
        read_word(packet, 0) != bytes || read_word(packet, 1) != PropertyInfo ||
        read_word(packet, 2) != session || read_word(packet, 3) != 1 || read_word(packet, 4) != BufferRequirements) {
        return false;
    }
    struct RiverHFIBufferRequirements parsed = {.count = (unsigned)((bytes - header) / entry)};
    for (unsigned i = 0; i < parsed.count; i++) {
        const uint8_t *record = packet + header + entry * i;
        struct RiverHFIBufferRequirement r = {read_word(record, 0), read_word(record, 1), read_word(record, 2),
            read_word(record, 3), read_word(record, 4), read_word(record, 5), read_word(record, 6), read_word(record, 7)};
        if (!r.type || (r.size && r.minimum > r.actual)) {
            return false;
        }
        for (unsigned previous = 0; previous < i; previous++) {
            if (r.type == parsed.buffers[previous].type) {
                return false;
            }
        }
        parsed.buffers[i] = r;
    }
    *requirements = parsed;
    return true;
}

size_t RiverHFIQueueCompressedFrame(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, uint32_t filledBytes, uint64_t timestampUS, bool endOfStream)
{
    if (!session || !data_buffer(buffer) || !buffer.tag || filledBytes > buffer.capacity ||
        (!filledBytes && !endOfStream)) {
        return 0;
    }
    uint32_t flags = (filledBytes ? 0x10 : 0) | (endOfStream ? 1 : 0);
    const uint32_t packet[] = {60, EmptyBuffer, session, (uint32_t)(timestampUS >> 32),
        (uint32_t)timestampUS, flags, 0, 0, 0, buffer.capacity, filledBytes, buffer.tag, buffer.iova, 0, 0};
    return copy_words(output, capacity, packet, sizeof(packet) / sizeof(*packet));
}

size_t RiverHFIQueueVideoOutput(uint8_t *output, size_t capacity, uint32_t session,
    struct RiverHFIDecodeBuffer buffer)
{
    if (!session || !data_buffer(buffer) || buffer.tag) {
        return 0;
    }
    const uint32_t packet[] = {44, FillBuffer, session, 0, 0, buffer.capacity, 0, 0, buffer.iova, 0, 0};
    return copy_words(output, capacity, packet, sizeof(packet) / sizeof(*packet));
}

bool RiverHFIReadVideoOutput(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer owned, struct RiverHFICompletedFrame *frame)
{
    if (!packet || bytes < 100 || bytes > UINT32_MAX || bytes % 4 || !frame || !session || !data_buffer(owned) || owned.tag ||
        read_word(packet, 0) != bytes || read_word(packet, 1) != FillBufferDone ||
        read_word(packet, 2) != session || read_word(packet, 3) != 0 || read_word(packet, 4) != 0 ||
        read_word(packet, 23) != owned.iova || read_word(packet, 24) != 0) {
        return false;
    }
    uint32_t allocation = read_word(packet, 12);
    uint32_t payload = read_word(packet, 13);
    uint32_t offset = read_word(packet, 14);
    uint32_t width = read_word(packet, 15);
    uint32_t height = read_word(packet, 16);
    uint32_t flags = read_word(packet, 8);
    uint32_t error = read_word(packet, 5);
    if (allocation > owned.capacity || offset > allocation || payload > allocation - offset ||
        (payload && (!width || !height || (width & 1) || (height & 1) || width > 4096 || height > 2176 ||
                     read_word(packet, 17) != 0 || read_word(packet, 18) != 0)) ||
        (!payload && !(flags & 1) && !error)) {
        return false;
    }
    *frame = (struct RiverHFICompletedFrame){
        (uint64_t)read_word(packet, 6) << 32 | read_word(packet, 7), width, height, offset, payload, flags, error,
    };
    return true;
}
