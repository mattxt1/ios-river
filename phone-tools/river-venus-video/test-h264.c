#include "H264.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    const uint8_t access[] = {0, 0, 0, 2, 0x06, 0x80, 0, 0, 0, 3, 0x65, 0xab, 0xcd};
    const uint8_t sps[] = {0x67, 0x42};
    const uint8_t pps[] = {0x68, 0x81};
    const uint8_t expected[] = {0, 0, 0, 1, 0x67, 0x42, 0, 0, 0, 1, 0x68, 0x81,
                                0, 0, 0, 1, 0x06, 0x80, 0, 0, 0, 1, 0x65, 0xab, 0xcd};
    struct RiverH264Bytes sample = {access, sizeof(access)};
    struct RiverH264Bytes sequence = {sps, sizeof(sps)};
    struct RiverH264Bytes picture = {pps, sizeof(pps)};
    uint8_t output[sizeof(expected)];
    size_t written;
    assert(RiverH264AnnexB(sample, sequence, picture, output, sizeof(output), &written));
    assert(written == sizeof(expected) && memcmp(output, expected, written) == 0);

    for (size_t capacity = 0; capacity < sizeof(output); capacity++) {
        assert(!RiverH264AnnexB(sample, sequence, picture, output, capacity, &written));
        assert(!written && memcmp(output, expected, sizeof(output)) == 0);
    }
    for (size_t length = 0; length < sizeof(access); length++) {
        sample.length = length;
        assert(!RiverH264AnnexB(sample, sequence, picture, output, sizeof(output), &written));
        assert(!written && memcmp(output, expected, sizeof(output)) == 0);
    }
    uint8_t mutation[sizeof(access)];
    memcpy(mutation, access, sizeof(access));
    sample = (struct RiverH264Bytes){mutation, sizeof(mutation)};
    mutation[6] = 0xff;
    assert(!RiverH264AnnexB(sample, sequence, picture, output, sizeof(output), &written));
    mutation[6] = 0;
    mutation[10] = 0xe5;
    assert(!RiverH264AnnexB(sample, sequence, picture, output, sizeof(output), &written));
    mutation[10] = 0x61;
    assert(!RiverH264AnnexB(sample, sequence, picture, output, sizeof(output), &written));
    assert(!RiverH264AnnexB(sample, sequence, (struct RiverH264Bytes){0}, output, sizeof(output), &written));
    assert(!written && memcmp(output, expected, sizeof(output)) == 0);
    assert(RiverH264AnnexB(sample, (struct RiverH264Bytes){0}, (struct RiverH264Bytes){0},
                           output, sizeof(output), &written));
    assert(written == sizeof(access) && output[10] == 0x61);
    puts("River H.264 framing and malformed access-unit tests passed.");
}
