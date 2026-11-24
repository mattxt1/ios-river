#ifndef RIVER_VENUS_H264_H
#define RIVER_VENUS_H264_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

struct RiverH264Bytes {
    const uint8_t *bytes;
    size_t length;
};

/* Convert a single immutable AVCC access unit with four-byte NAL lengths.
 * Pass both parameter sets on the initial IDR or pass two empty views.
 * A non-overlapping destination is required. Failure leaves it unchanged.
 */
bool RiverH264AnnexB(struct RiverH264Bytes sample, struct RiverH264Bytes sps,
    struct RiverH264Bytes pps, uint8_t *destination, size_t capacity, size_t *written);

#endif
