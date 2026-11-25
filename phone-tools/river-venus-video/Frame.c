#include "Frame.h"

#include <CoreVideo/CoreVideo.h>
#include <string.h>

static bool
valid_plane(struct RiverNV12Plane plane, size_t width, size_t rows)
{
    return plane.bytes && plane.stride >= width && rows &&
        rows - 1 <= (SIZE_MAX - width) / plane.stride &&
        plane.length >= (rows - 1) * plane.stride + width;
}

static bool
copy_plane(CVPixelBufferRef buffer, size_t index, struct RiverNV12Plane plane,
    size_t row_bytes, size_t rows)
{
    uint8_t *destination = CVPixelBufferGetBaseAddressOfPlane(buffer, index);
    size_t stride = CVPixelBufferGetBytesPerRowOfPlane(buffer, index);
    if (!destination || stride < row_bytes || CVPixelBufferGetHeightOfPlane(buffer, index) != rows) {
        return false;
    }
    for (size_t row = 0; row < rows; row++) {
        memcpy(destination + row * stride, plane.bytes + row * plane.stride, row_bytes);
    }
    return true;
}

OSStatus
RiverCreateNV12Sample(const struct RiverNV12Frame *frame, CMSampleBufferRef *sample)
{
    if (!sample) {
        return kCVReturnInvalidArgument;
    }
    *sample = NULL;
    if (!frame || !frame->width || !frame->height || (frame->width & 1) || (frame->height & 1) ||
        frame->width > 4096 || frame->height > 2176 ||
        !valid_plane(frame->luma, frame->width, frame->height) ||
        !valid_plane(frame->chroma, frame->width, frame->height / 2) ||
        !CMTIME_IS_NUMERIC(frame->presentationTime) || !CMTIME_IS_NUMERIC(frame->duration) ||
        CMTimeCompare(frame->presentationTime, kCMTimeZero) < 0 ||
        CMTimeCompare(frame->duration, kCMTimeZero) <= 0) {
        return kCVReturnInvalidArgument;
    }

    CFStringRef matrix = NULL;
    switch (frame->matrix) {
    case RiverYCbCrMatrixUnspecified: break;
    case RiverYCbCrMatrix601: matrix = kCVImageBufferYCbCrMatrix_ITU_R_601_4; break;
    case RiverYCbCrMatrix709: matrix = kCVImageBufferYCbCrMatrix_ITU_R_709_2; break;
    default: return kCVReturnInvalidArgument;
    }

    CFDictionaryRef surface = CFDictionaryCreate(NULL, NULL, NULL, 0,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    if (!surface) {
        return kCVReturnAllocationFailed;
    }
    const void *keys[] = { kCVPixelBufferIOSurfacePropertiesKey };
    const void *values[] = { surface };
    CFDictionaryRef attributes = CFDictionaryCreate(NULL, keys, values, 1,
        &kCFTypeDictionaryKeyCallBacks, &kCFTypeDictionaryValueCallBacks);
    CFRelease(surface);
    if (!attributes) {
        return kCVReturnAllocationFailed;
    }
    OSType format = frame->fullRange ? kCVPixelFormatType_420YpCbCr8BiPlanarFullRange :
        kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange;
    CVPixelBufferRef buffer = NULL;
    CVReturn status = CVPixelBufferCreate(NULL, frame->width, frame->height, format, attributes, &buffer);
    CFRelease(attributes);
    if (status != kCVReturnSuccess) {
        return status;
    }

    status = CVPixelBufferLockBaseAddress(buffer, 0);
    if (status != kCVReturnSuccess) {
        CFRelease(buffer);
        return status;
    }
    bool copied = CVPixelBufferGetPlaneCount(buffer) == 2 &&
        copy_plane(buffer, 0, frame->luma, frame->width, frame->height) &&
        copy_plane(buffer, 1, frame->chroma, frame->width, frame->height / 2);
    status = CVPixelBufferUnlockBaseAddress(buffer, 0);
    if (!copied || status != kCVReturnSuccess) {
        CFRelease(buffer);
        return copied ? status : kCVReturnInvalidSize;
    }
    if (matrix) {
        CVBufferSetAttachment(buffer, kCVImageBufferYCbCrMatrixKey, matrix, kCVAttachmentMode_ShouldPropagate);
    }

    CMVideoFormatDescriptionRef description = NULL;
    OSStatus result = CMVideoFormatDescriptionCreateForImageBuffer(NULL, buffer, &description);
    if (result == noErr) {
        CMSampleTimingInfo timing = {frame->duration, frame->presentationTime, kCMTimeInvalid};
        result = CMSampleBufferCreateReadyWithImageBuffer(NULL, buffer, description, &timing, sample);
        CFRelease(description);
    }
    CFRelease(buffer);
    return result;
}

OSStatus
RiverCreateVenusNV12Sample(const struct RiverHFICompletedFrame *frame, const uint8_t *buffer,
    size_t capacity, bool fullRange, enum RiverYCbCrMatrix matrix, CMTime duration, CMSampleBufferRef *sample)
{
    if (!sample) {
        return kCVReturnInvalidArgument;
    }
    *sample = NULL;
    if (!frame || !buffer || frame->error || !frame->width || !frame->height ||
        frame->width > 4096 || frame->height > 2176 || ((frame->width | frame->height) & 1) ||
        frame->timestampUS > INT64_MAX || frame->offset > capacity ||
        frame->payloadBytes > capacity - frame->offset) {
        return kCVReturnInvalidArgument;
    }

    /* Motorola's msm_media_info.h uses 128-byte rows and 32-line luma
     * alignment for linear NV12. The UV plane follows the padded luma. */
    size_t width = frame->width, height = frame->height;
    size_t stride = (width + 127) & ~(size_t)127;
    size_t lumaBytes = stride * ((height + 31) & ~(size_t)31);
    size_t visibleChromaBytes = stride * (height / 2 - 1) + width;
    if (frame->payloadBytes < lumaBytes + visibleChromaBytes) {
        return kCVReturnInvalidSize;
    }
    const uint8_t *pixels = buffer + frame->offset;
    const struct RiverNV12Frame decoded = {
        .width = width, .height = height,
        .luma = {pixels, lumaBytes, stride},
        .chroma = {pixels + lumaBytes, frame->payloadBytes - lumaBytes, stride},
        .fullRange = fullRange, .matrix = matrix,
        .presentationTime = CMTimeMake((int64_t)frame->timestampUS, 1000000), .duration = duration,
    };
    return RiverCreateNV12Sample(&decoded, sample);
}
