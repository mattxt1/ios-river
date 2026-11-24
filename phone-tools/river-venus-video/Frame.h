#ifndef RIVER_VENUS_VIDEO_FRAME_H
#define RIVER_VENUS_VIDEO_FRAME_H

#include <CoreMedia/CoreMedia.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum RiverYCbCrMatrix {
    RiverYCbCrMatrixUnspecified,
    RiverYCbCrMatrix601,
    RiverYCbCrMatrix709,
};

struct RiverNV12Plane {
    const uint8_t *bytes;
    size_t length;
    size_t stride;
};

struct RiverNV12Frame {
    size_t width;
    size_t height;
    struct RiverNV12Plane luma;
    struct RiverNV12Plane chroma;
    bool fullRange;
    enum RiverYCbCrMatrix matrix;
    CMTime presentationTime;
    CMTime duration;
};

/* Copy one completed linear NV12 frame into a retained, IOSurface-backed
 * Core Media sample. Input planes remain owned by the decoder.
 */
OSStatus RiverCreateNV12Sample(const struct RiverNV12Frame *frame, CMSampleBufferRef *sample);

#endif
