#ifndef RIVER_VENUS_NV12_LAYOUT_H
#define RIVER_VENUS_NV12_LAYOUT_H

#include <stdbool.h>
#include <stdint.h>

struct RiverVenusNV12Layout {
    uint32_t stride;
    uint32_t chromaOffset;
    uint32_t visibleBytes;
    uint32_t minimumAllocationBytes;
};

/* Exact linear-NV12 rules from Motorola River's msm_media_info.h.
 * This scope only accepts the existing progressive, even-size decode limits. */
static inline bool
RiverVenusNV12Layout(uint32_t width, uint32_t height, struct RiverVenusNV12Layout *layout)
{
    if (!layout || !width || !height || width > 4096 || height > 2176 || ((width | height) & 1)) {
        return false;
    }
    uint32_t stride = (width + 127) & ~127u;
    uint32_t luma = stride * ((height + 31) & ~31u);
    uint32_t chroma = stride * ((height / 2 + 15) & ~15u);
    uint32_t extradata = 8 * stride;
    if (extradata < 16384) {
        extradata = 16384;
    }
    /* The additional stock padding branch requires height >= 2400,
     * which is above the supported progressive height limit. */
    *layout = (struct RiverVenusNV12Layout){
        .stride = stride,
        .chromaOffset = luma,
        .visibleBytes = luma + stride * (height / 2 - 1) + width,
        .minimumAllocationBytes = (luma + chroma + 4096 + extradata + 4095) & ~4095u,
    };
    return true;
}

#endif
