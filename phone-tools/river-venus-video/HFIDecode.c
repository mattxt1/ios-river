#include "HFIDecode.h"
#include "NV12Layout.h"

enum {
    SessionInit = 0x00010007, SessionEnd = 0x00010008, SessionAbort = 0x00210001,
    LoadResources = 0x00211001, StartSession = 0x00211002, StopSession = 0x00211003,
    EmptyBuffer = 0x00211004, FillBuffer = 0x00211005, ReleaseResources = 0x0021100c,
    FillBufferDone = 0x00221008, SetProperty = 0x00011001, GetProperty = 0x00211009,
    PropertyInfo = 0x00221009, BufferRequirements = 0x00202001,
    InitDone = 0x00020006, EndDone = 0x00020007, AbortDone = 0x00220004,
    LoadDone = 0x00221001, StartDone = 0x00221002, StopDone = 0x00221003,
    ReleaseResourcesDone = 0x0022100a, ReleaseBuffersDone = 0x0022100c,
    SetBuffers = 0x00011002, ReleaseBuffers = 0x0021100b, EmptyBufferDone = 0x00221007,
    InputBuffer = 1, OutputBuffer = 2, StaticBufferMode = 0x01000001,
    CountActual = 0x00201001, AllocationMode = 0x00201008, MinimumSize = 0x0020100c,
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

static bool session_reply(const uint8_t *packet, size_t bytes, uint32_t session, uint32_t type)
{
    return packet && session && bytes >= 16 && bytes <= UINT32_MAX && !(bytes & 3) &&
        read_word(packet, 0) == bytes && read_word(packet, 1) == type && read_word(packet, 2) == session;
}

bool RiverHFIReadControlDone(const uint8_t *packet, size_t bytes, uint32_t session,
    enum RiverHFIDecodeCommand command, uint32_t *error)
{
    const uint32_t types[] = {InitDone, LoadDone, StartDone, StopDone, ReleaseResourcesDone, EndDone, AbortDone};
    if (!error || (unsigned)command >= sizeof(types) / sizeof(*types) ||
        !session_reply(packet, bytes, session, types[command])) {
        return false;
    }
    if (command == RiverHFIBeginSession) {
        if (bytes < 24 || read_word(packet, 4) > (bytes - 20) / 4) {
            return false;
        }
    } else if (bytes != 16) {
        return false;
    }
    *error = read_word(packet, 3);
    return true;
}

static bool dimension_supported(uint32_t value, const uint8_t *record)
{
    uint32_t minimum = read_word(record, 1);
    uint32_t maximum = read_word(record, 2);
    uint32_t step = read_word(record, 3);
    return minimum && minimum <= value && value <= maximum && (!step || (value - minimum) % step == 0);
}

static bool plane_matches(const uint8_t *constraints, uint32_t stride, uint32_t rows)
{
    uint32_t strideMultiple = read_word(constraints, 0), maxStride = read_word(constraints, 1);
    uint32_t rowMultiple = read_word(constraints, 2);
    return (!strideMultiple || stride % strideMultiple == 0) && (!maxStride || stride <= maxStride) &&
        (!rowMultiple || rows % rowMultiple == 0);
}

bool RiverHFIReadDecodeSupport(const uint8_t *packet, size_t bytes, uint32_t session,
    uint32_t width, uint32_t height, struct RiverHFIDecodeSupport *support)
{
    uint32_t error;
    struct RiverVenusNV12Layout layout;
    if (!support || !RiverVenusNV12Layout(width, height, &layout) || bytes > 1024 ||
        !RiverHFIReadControlDone(packet, bytes, session, RiverHFIBeginSession, &error) || error) {
        return false;
    }
    struct RiverHFIDecodeSupport parsed = {0};
    bool selectedCodec = true, seenWidth = false, seenHeight = false;
    size_t cursor = 20;
    const uint32_t properties = read_word(packet, 4);
    for (uint32_t i = 0; i < properties; i++) {
        if (bytes - cursor < 4) {
            return false;
        }
        uint32_t type = read_word(packet + cursor, 0);
        cursor += 4;
        size_t words = (bytes - cursor) / 4;
        const uint8_t *value = packet + cursor;
        size_t consumed;
        switch (type) {
        case 0x100e: /* Codec and domain scope. */
            if (words < 2) {
                return false;
            }
            selectedCodec = (read_word(value, 0) & 2) && (read_word(value, 1) & 2);
            consumed = 2;
            break;
        case 0x1007: { /* Capability rows, four words each. */
            if (!words || read_word(value, 0) > (words - 1) / 4) {
                return false;
            }
            uint32_t count = read_word(value, 0);
            for (unsigned row = 0; selectedCodec && row < count; row++) {
                const uint8_t *record = value + 4 + row * 16;
                uint32_t dimension = read_word(record, 0);
                if (dimension == 1) {
                    if (seenWidth) {
                        return false;
                    }
                    seenWidth = true;
                    parsed.width = dimension_supported(width, record);
                } else if (dimension == 2) {
                    if (seenHeight) {
                        return false;
                    }
                    seenHeight = true;
                    parsed.height = dimension_supported(height, record);
                }
            }
            consumed = 1 + 4 * count;
            break;
        }
        case 0x1004: { /* Format list with per-plane constraints. */
            if (words < 2 || read_word(value, 1) > (words - 2) / 2) {
                return false;
            }
            uint32_t count = read_word(value, 1);
            consumed = 2;
            for (unsigned row = 0; row < count; row++) {
                if (words - consumed < 2) {
                    return false;
                }
                uint32_t format = read_word(value, (unsigned)consumed);
                uint32_t planes = read_word(value, (unsigned)consumed + 1);
                consumed += 2;
                if (!planes || planes > (words - consumed) / 4) {
                    return false;
                }
                if (selectedCodec && read_word(value, 0) == OutputBuffer && format == 2 && planes == 2) {
                    const uint8_t *luma = value + consumed * 4;
                    const uint8_t *chroma = luma + 16;
                    parsed.nv12 |= plane_matches(luma, layout.stride, (height + 31) & ~31u) &&
                        plane_matches(chroma, layout.stride, (height / 2 + 15) & ~15u);
                }
                consumed += planes * 4;
            }
            break;
        }
        case 0x0020100b: { /* Buffer allocation-mode list. */
            if (words < 2 || read_word(value, 1) >= 32 || read_word(value, 1) > words - 2) {
                return false;
            }
            uint32_t count = read_word(value, 1);
            for (unsigned j = 0; selectedCodec && read_word(value, 0) == OutputBuffer && j < count; j++) {
                parsed.staticOutput |= read_word(value, 2 + j) == StaticBufferMode;
            }
            consumed = 2 + count;
            break;
        }
        case 0x100a: /* Start-code NAL framing support. */
            if (!words) {
                return false;
            }
            parsed.annexB |= selectedCodec && (read_word(value, 0) & 1);
            consumed = 1;
            break;
        case 0x1006: /* Profile/level pairs. */
        case 0x1008: { /* Property ID list. */
            size_t stride = type == 0x1006 ? 2 : 1;
            if (!words || read_word(value, 0) > (words - 1) / stride) {
                return false;
            }
            consumed = 1 + stride * read_word(value, 0);
            break;
        }
        case 0x100b: /* Current NAL framing. */
        case 0x100d: /* Maximum sequence-header size. */
            consumed = 1;
            break;
        case 0x00201003: /* Interlace formats. */
            consumed = 2;
            break;
        case 0x0200500d: /* Encoder intra refresh. */
            consumed = 4;
            break;
        default:
            return false;
        }
        if (consumed > words) {
            return false;
        }
        cursor += consumed * 4;
    }
    if (cursor != bytes) {
        return false;
    }
    *support = parsed;
    return true;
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

size_t RiverHFISetBufferProperty(uint8_t *output, size_t capacity, uint32_t session,
    enum RiverHFIBufferProperty property, uint32_t value)
{
    if (!session) {
        return 0;
    }
    uint32_t type = OutputBuffer, id;
    switch (property) {
    case RiverHFIInputCount:
    case RiverHFIOutputCount:
        if (!value || value > 32) {
            return 0;
        }
        type = property == RiverHFIInputCount ? InputBuffer : OutputBuffer;
        id = CountActual;
        break;
    case RiverHFIOutputMinimumSize:
        if (!value || value > 0x28000000 || (value & 4095)) {
            return 0;
        }
        id = MinimumSize;
        break;
    case RiverHFIOutputStaticMode:
        if (value) {
            return 0;
        }
        value = StaticBufferMode;
        id = AllocationMode;
        break;
    default:
        return 0;
    }
    const uint32_t packet[] = {28, SetProperty, session, 1, id, type, value};
    return copy_words(output, capacity, packet, sizeof(packet) / sizeof(*packet));
}

static bool suitable_reserved_buffer(const struct RiverHFIBufferRequirement *requirement,
    struct RiverHFIDecodeBuffer buffer)
{
    return requirement && data_buffer(buffer) && !buffer.tag &&
        requirement->actual && requirement->size && requirement->size <= buffer.capacity &&
        (!requirement->alignment || (!(requirement->alignment & (requirement->alignment - 1)) &&
         !(buffer.iova & (requirement->alignment - 1))));
}

size_t RiverHFISetInternalBuffer(uint8_t *output, size_t capacity, uint32_t session,
    const struct RiverHFIBufferRequirement *requirement, struct RiverHFIDecodeBuffer buffer, bool release)
{
    if (!session || !suitable_reserved_buffer(requirement, buffer)) {
        return 0;
    }
    switch (requirement->type) {
    case RiverHFIPersist:
    case RiverHFIPersist1:
    case RiverHFIScratch:
    case RiverHFIScratch1:
    case RiverHFIScratch2:
        break;
    default:
        return 0;
    }
    const uint32_t packet[] = {36, release ? ReleaseBuffers : SetBuffers, session,
        requirement->type, buffer.capacity, 0, release ? 1 : buffer.capacity, 1, buffer.iova};
    return copy_words(output, capacity, packet, sizeof(packet) / sizeof(*packet));
}

size_t RiverHFISetStaticOutput(uint8_t *output, size_t capacity, uint32_t session,
    const struct RiverHFIBufferRequirement *requirement, struct RiverHFIDecodeBuffer buffer, bool release)
{
    if (!session || !suitable_reserved_buffer(requirement, buffer) || requirement->type != OutputBuffer) {
        return 0;
    }
    /* One primary plane, with no separate extradata allocation. */
    const uint32_t packet[] = {40, release ? ReleaseBuffers : SetBuffers, session,
        OutputBuffer, buffer.capacity, 0, release ? 1 : buffer.capacity, 1, buffer.iova, 0};
    return copy_words(output, capacity, packet, sizeof(packet) / sizeof(*packet));
}

bool RiverHFIReadBufferRelease(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, uint32_t *error)
{
    if (!error || !data_buffer(buffer) || buffer.tag || bytes != 28 ||
        !session_reply(packet, bytes, session, ReleaseBuffersDone) || read_word(packet, 4) != 1 ||
        read_word(packet, 5) != buffer.iova || read_word(packet, 6) != 0) {
        return false;
    }
    *error = read_word(packet, 3);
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

bool RiverHFIReadCompressedDone(const uint8_t *packet, size_t bytes, uint32_t session,
    struct RiverHFIDecodeBuffer buffer, size_t submittedBytes, uint32_t *error)
{
    if (!error || !data_buffer(buffer) || !buffer.tag || submittedBytes > buffer.capacity || bytes < 36 ||
        !session_reply(packet, bytes, session, EmptyBufferDone) || read_word(packet, 6) != buffer.tag ||
        read_word(packet, 7) != buffer.iova || read_word(packet, 8) != 0) {
        return false;
    }
    uint32_t offset = read_word(packet, 4);
    if (offset > submittedBytes || read_word(packet, 5) > submittedBytes - offset) {
        return false;
    }
    *error = read_word(packet, 3);
    return true;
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
