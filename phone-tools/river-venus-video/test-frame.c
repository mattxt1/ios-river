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

    enum { venusStride = 128, lumaRows = 64, payloadOffset = 32,
        venusBytes = venusStride * lumaRows + venusStride * (height / 2 - 1) + width };
    uint8_t venus[payloadOffset + venusBytes];
    memset(venus, 0xff, sizeof(venus));
    for (unsigned row = 0; row < height; row++) {
        memset(venus + payloadOffset + row * venusStride, row, width);
    }
    for (unsigned row = 0; row < height / 2; row++) {
        memset(venus + payloadOffset + venusStride * (lumaRows + row), 64 + row, width);
    }
    struct RiverHFICompletedFrame completion = {.width = width, .height = height,
        .offset = payloadOffset, .payloadBytes = venusBytes, .timestampUS = 500000};
    CMSampleBufferRef decoded = NULL;
    assert(RiverCreateVenusNV12Sample(&completion, venus, sizeof(venus), false, RiverYCbCrMatrix709,
        CMTimeMake(1, 24), &decoded) == noErr && decoded);
    assert(CMTimeCompare(CMSampleBufferGetPresentationTimeStamp(decoded), CMTimeMake(1, 2)) == 0);
    CVPixelBufferRef image = CMSampleBufferGetImageBuffer(decoded);
    assert(CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
    for (size_t plane = 0; plane < 2; plane++) {
        const uint8_t *base = CVPixelBufferGetBaseAddressOfPlane(image, plane);
        size_t rowBytes = CVPixelBufferGetBytesPerRowOfPlane(image, plane);
        for (size_t row = 0; row < CVPixelBufferGetHeightOfPlane(image, plane); row++) {
            for (size_t col = 0; col < width; col++) {
                assert(base[row * rowBytes + col] == row + 64 * plane);
            }
        }
    }
    assert(CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
    CFRelease(decoded);

    assert(RiverCreateVenusNV12Sample(&completion, venus, sizeof(venus) - 1, false, RiverYCbCrMatrix709,
        CMTimeMake(1, 24), &rejected) == kCVReturnInvalidArgument && !rejected);
    completion.payloadBytes--;
    assert(RiverCreateVenusNV12Sample(&completion, venus, sizeof(venus), false, RiverYCbCrMatrix709,
        CMTimeMake(1, 24), &rejected) == kCVReturnInvalidSize && !rejected);
    completion.payloadBytes++;
    const uint32_t excluded[] = {RiverHFIOutputDecodeOnly, RiverHFIOutputCorrupt,
        RiverHFIOutputCodecConfig, RiverHFIOutputTimestampInvalid, RiverHFIOutputDrop};
    for (size_t i = 0; i < sizeof(excluded) / sizeof(*excluded); i++) {
        completion.flags = excluded[i];
        assert(RiverCreateVenusNV12Sample(&completion, venus, sizeof(venus), false, RiverYCbCrMatrix709,
            CMTimeMake(1, 24), &rejected) == kCVReturnInvalidArgument && !rejected);
    }
    completion.flags = 0;
    completion.timestampUS = UINT64_MAX;
    assert(RiverCreateVenusNV12Sample(&completion, venus, sizeof(venus), false, RiverYCbCrMatrix709,
        CMTimeMake(1, 24), &rejected) == kCVReturnInvalidArgument && !rejected);
    puts("River NV12 stride, extent, color-range and sample-timing tests passed.");
}
