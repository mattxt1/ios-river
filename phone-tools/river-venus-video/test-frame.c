#include "Frame.h"

#include <CoreVideo/CoreVideo.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    enum { width = 80, height = 48, stride = 96 };
    uint8_t luma[stride * height];
    uint8_t chroma[stride * height / 2];
    for (size_t i = 0; i < sizeof(luma); i++) {
        luma[i] = (uint8_t)i;
    }
    for (size_t i = 0; i < sizeof(chroma); i++) {
        chroma[i] = (uint8_t)(255 - i);
    }
    struct RiverNV12Frame frame = {
        .width = width, .height = height,
        .luma = {luma, (height - 1) * stride + width, stride},
        .chroma = {chroma, (height / 2 - 1) * stride + width, stride},
        .matrix = RiverYCbCrMatrix709,
        .presentationTime = CMTimeMake(12, 24), .duration = CMTimeMake(1, 24),
    };
    for (unsigned full = 0; full < 2; full++) {
        frame.fullRange = (bool)full;
        CMSampleBufferRef sample;
        OSStatus status = RiverCreateNV12Sample(&frame, &sample);
        if (status != noErr || !sample) {
            fprintf(stderr, "Creating the NV12 sample failed (%d)\n", (int)status);
            return 1;
        }
        assert(CMSampleBufferDataIsReady(sample) && CMSampleBufferGetNumSamples(sample) == 1);
        assert(CMTimeCompare(CMSampleBufferGetPresentationTimeStamp(sample), frame.presentationTime) == 0);
        assert(CMTimeCompare(CMSampleBufferGetDuration(sample), frame.duration) == 0);
        CVPixelBufferRef buffer = CMSampleBufferGetImageBuffer(sample);
        assert(buffer && CVPixelBufferGetPlaneCount(buffer) == 2 && CVPixelBufferGetIOSurface(buffer));
        assert(CVPixelBufferGetPixelFormatType(buffer) == (full ? kCVPixelFormatType_420YpCbCr8BiPlanarFullRange :
            kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange));
        CFTypeRef matrix = CVBufferCopyAttachment(buffer, kCVImageBufferYCbCrMatrixKey, NULL);
        assert(matrix && CFEqual(matrix, kCVImageBufferYCbCrMatrix_ITU_R_709_2));
        CFRelease(matrix);
        assert(CVPixelBufferLockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
        for (size_t plane = 0; plane < 2; plane++) {
            const uint8_t *pixels = CVPixelBufferGetBaseAddressOfPlane(buffer, plane);
            size_t outStride = CVPixelBufferGetBytesPerRowOfPlane(buffer, plane);
            const uint8_t *input = plane == 0 ? luma : chroma;
            for (size_t row = 0; row < CVPixelBufferGetHeightOfPlane(buffer, plane); row++) {
                assert(memcmp(pixels + row * outStride, input + row * stride, width) == 0);
            }
        }
        assert(CVPixelBufferUnlockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
        CFRelease(sample);
    }
    CMSampleBufferRef rejected = NULL;
    frame.chroma.length--;
    assert(RiverCreateNV12Sample(&frame, &rejected) == kCVReturnInvalidArgument && !rejected);
    frame.chroma.length++;
    frame.luma.stride = SIZE_MAX;
    assert(RiverCreateNV12Sample(&frame, &rejected) == kCVReturnInvalidArgument && !rejected);
    frame.luma.stride = stride;
    frame.width++;
    assert(RiverCreateNV12Sample(&frame, &rejected) == kCVReturnInvalidArgument && !rejected);
    frame.width--;
    frame.presentationTime = kCMTimeInvalid;
    assert(RiverCreateNV12Sample(&frame, &rejected) == kCVReturnInvalidArgument && !rejected);
    puts("River NV12 stride, extent, color-range and sample-timing tests passed.");
}
