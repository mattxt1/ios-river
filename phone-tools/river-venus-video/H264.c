#include "H264.h"

#include <string.h>

static const uint8_t startCode[] = {0, 0, 0, 1};

static unsigned
nal_type(uint8_t header)
{
    return (header & 0x80) ? 0 : (header & 0x1f);
}

static size_t
nal_length(const uint8_t *field)
{
    return (uint32_t)field[0] << 24 | (uint32_t)field[1] << 16 |
        (uint32_t)field[2] << 8 | field[3];
}

static bool
can_fit(size_t amount, size_t *remaining)
{
    if (amount > *remaining) {
        return false;
    }
    *remaining -= amount;
    return true;
}

static uint8_t *
write_nal(uint8_t *destination, const uint8_t *nal, size_t length)
{
    memcpy(destination, startCode, sizeof(startCode));
    memcpy(destination + sizeof(startCode), nal, length);
    return destination + sizeof(startCode) + length;
}

bool
RiverH264AnnexB(struct RiverH264Bytes sample, struct RiverH264Bytes sps,
    struct RiverH264Bytes pps, uint8_t *destination, size_t capacity, size_t *written)
{
    if (!written) {
        return false;
    }
    *written = 0;
    if (!destination || !sample.bytes || sample.length <= sizeof(startCode)) {
        return false;
    }

    bool addParameters = sps.length || pps.length;
    size_t remaining = capacity;
    if (!can_fit(sample.length, &remaining) ||
        (addParameters && (!sps.bytes || !pps.bytes || !sps.length || !pps.length ||
        nal_type(sps.bytes[0]) != 7 || nal_type(pps.bytes[0]) != 8 ||
        !can_fit(sizeof(startCode) * 2, &remaining) ||
        !can_fit(sps.length, &remaining) || !can_fit(pps.length, &remaining)))) {
        return false;
    }

    bool hasSlice = false;
    bool hasIDR = false;
    for (size_t offset = 0; offset < sample.length;) {
        if (sample.length - offset <= sizeof(startCode)) {
            return false;
        }
        size_t length = nal_length(sample.bytes + offset);
        offset += sizeof(startCode);
        if (!length || length > sample.length - offset) {
            return false;
        }
        unsigned type = nal_type(sample.bytes[offset]);
        if (!type || type >= 24) {
            return false;
        }
        hasSlice |= type == 1 || type == 5;
        hasIDR |= type == 5;
        offset += length;
    }
    if (!hasSlice || (addParameters && !hasIDR)) {
        return false;
    }

    if (addParameters) {
        destination = write_nal(destination, sps.bytes, sps.length);
        destination = write_nal(destination, pps.bytes, pps.length);
    }
    for (size_t offset = 0; offset < sample.length;) {
        size_t length = nal_length(sample.bytes + offset);
        offset += sizeof(startCode);
        destination = write_nal(destination, sample.bytes + offset, length);
        offset += length;
    }
    *written = capacity - remaining;
    return true;
}
