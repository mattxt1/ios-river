#import <Foundation/Foundation.h>
#import <CoreMedia/CoreMedia.h>
#import <CoreVideo/CoreVideo.h>
#import <VideoToolbox/VideoToolbox.h>
#include "river-video-phases.h"
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

struct FrameStats {
    unsigned frames;
    unsigned changingFrames;
    unsigned badFrames;
    uint64_t lastHash;
    uint64_t decodeStarted;
};

static void output(void *context, void *source, OSStatus status, VTDecodeInfoFlags flags,
                   CVImageBufferRef image, CMTime pts, CMTime duration)
{
    (void)source;
    (void)duration;
    struct FrameStats *stats = context;
    if (status || !image || CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly)) {
        stats->badFrames++;
        if (stats->badFrames <= 3) fprintf(stderr, "callback failure status=%d flags=%u image=%d\n", status, flags, image != NULL);
        return;
    }
    OSType pixelFormat = CVPixelBufferGetPixelFormatType(image);
    BOOL isBGRA = pixelFormat == kCVPixelFormatType_32BGRA;
    BOOL isPlanar = CVPixelBufferGetPlaneCount(image) == 2;
    const uint8_t *base = isPlanar ? CVPixelBufferGetBaseAddressOfPlane(image, 0) :
        CVPixelBufferGetBaseAddress(image);
    size_t stride = isPlanar ? CVPixelBufferGetBytesPerRowOfPlane(image, 0) :
        CVPixelBufferGetBytesPerRow(image);
    size_t width = CVPixelBufferGetWidth(image), height = CVPixelBufferGetHeight(image);
    size_t visibleBytes = width * (isBGRA ? 4 : 1);
    uint64_t hash = 14695981039346656037ULL;
    if (base && (isBGRA || isPlanar) && visibleBytes <= stride) {
        for (size_t y = 0; y < height; ++y) {
            for (size_t x = 0; x < visibleBytes; ++x) {
                hash ^= base[y * stride + x];
                hash *= 1099511628211ULL;
            }
        }
        if (!stats->frames) printf("phase=first-output decode_seconds=%.6f\n",
            (river_video_now()-stats->decodeStarted)/1e9);
        if (!stats->frames || stats->lastHash != hash) stats->changingFrames++;
        if (!stats->frames || !(stats->frames % 24))
            printf("frame=%u pts=%.3f dimensions=%zux%zu format=%08x planes=%zu hash=%016" PRIx64 "\n",
                   stats->frames, CMTimeGetSeconds(pts), width, height, pixelFormat, CVPixelBufferGetPlaneCount(image), hash);
        stats->lastHash = hash;
        stats->frames++;
    } else {
        stats->badFrames++;
    }
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
}

struct Fixture {
    NSArray<NSData *> *packets;
    CMVideoFormatDescriptionRef format;
    unsigned index;
};

static uint32_t read32(NSData *data, NSUInteger *offset)
{
    uint32_t value;
    memcpy(&value, (const uint8_t *)data.bytes + *offset, 4);
    *offset += 4;
    return CFSwapInt32BigToHost(value);
}

static BOOL loadFixture(NSString *path, struct Fixture *fixture)
{
    NSNumber *size = [[NSFileManager defaultManager] attributesOfItemAtPath:path error:nil][NSFileSize];
    if (!size || size.unsignedLongLongValue > 8 * 1024 * 1024) return NO;
    NSData *data = [NSData dataWithContentsOfFile:path];
    if (data.length < 24 || memcmp(data.bytes, "RVH26401", 8)) return NO;
    NSUInteger offset = 8;
    uint32_t spsSize = read32(data, &offset), ppsSize = read32(data, &offset);
    uint32_t count = read32(data, &offset), rate = read32(data, &offset);
    if (!spsSize || !ppsSize || spsSize > 65536 || ppsSize > 65536 ||
        !count || count > 96 || rate != 24 || (uint64_t)offset + spsSize + ppsSize > data.length) return NO;
    const uint8_t *params[] = {(const uint8_t *)data.bytes + offset,
        (const uint8_t *)data.bytes + offset + spsSize};
    const size_t sizes[] = {spsSize, ppsSize};
    offset += spsSize + ppsSize;
    NSMutableArray<NSData *> *packets = [NSMutableArray array];
    for (unsigned i = 0; i < count; ++i) {
        if (offset + 4 > data.length) return NO;
        uint32_t length = read32(data, &offset);
        if (!length || (uint64_t)offset + length > data.length) return NO;
        [packets addObject:[data subdataWithRange:NSMakeRange(offset, length)]];
        offset += length;
    }
    if (offset != data.length) return NO;
    OSStatus status = CMVideoFormatDescriptionCreateFromH264ParameterSets(NULL, 2, params,
        sizes, 4, &fixture->format);
    if (status) return NO;
    fixture->packets = packets;
    return YES;
}

static CMSampleBufferRef nextPacket(struct Fixture *fixture)
{
    if (fixture->index >= fixture->packets.count) return NULL;
    NSData *packet = fixture->packets[fixture->index];
    CMBlockBufferRef block = NULL;
    OSStatus status = CMBlockBufferCreateWithMemoryBlock(NULL, NULL, packet.length, NULL,
        NULL, 0, packet.length, 0, &block);
    if (status) return NULL;
    status = CMBlockBufferReplaceDataBytes(packet.bytes, block, 0, packet.length);
    CMSampleBufferRef sample = NULL;
    CMSampleTimingInfo timing = {CMTimeMake(1,24), CMTimeMake(fixture->index,24), kCMTimeInvalid};
    size_t length = packet.length;
    if (!status) status = CMSampleBufferCreateReady(NULL, block, fixture->format, 1,
        1, &timing, 1, &length, &sample);
    CFRelease(block);
    if (status) return NULL;
    fixture->index++;
    return sample;
}

int main(int argc, const char *argv[])
{
    @autoreleasepool {
        setvbuf(stdout, NULL, _IOLBF, 0);
        if (argc != 2) {
            fprintf(stderr, "usage: river-video-elementary FILE.h264pack\n");
            return 2;
        }
        struct timespec started;
        clock_gettime(CLOCK_MONOTONIC, &started);
        if (river_video_start_phased_deadline()) return 1;
        fprintf(stderr, "phase=reader-start reader=local-fixture setup_budget=20s\n");
        struct Fixture fixture = {0};
        if (!loadFixture(@(argv[1]), &fixture)) {
            fprintf(stderr, "invalid or unavailable H.264 fixture\n");
            return 1;
        }
        fprintf(stderr, "phase=reader-complete packets=%lu reader_seconds=%.6f\n",
            (unsigned long)fixture.packets.count, (river_video_now()-river_video_setup_started)/1e9);
        CMSampleBufferRef sample = nextPacket(&fixture);
        if (!sample) { CFRelease(fixture.format); return 1; }
        CMVideoFormatDescriptionRef format = CMSampleBufferGetFormatDescription(sample);
        FourCharCode subtype = CMFormatDescriptionGetMediaSubType(format);
        if (subtype != kCMVideoCodecType_H264) {
            CFRelease(sample);
            fprintf(stderr, "expected H.264 input\n");
            return 1;
        }
        OSType requested = kCVPixelFormatType_32BGRA;
        NSDictionary *attributes = @{(id)kCVPixelBufferPixelFormatTypeKey: @(requested)};
        // iOS 16 predates the public declarations. Log the actual return value of
        // the decoder property, since accepting the request alone proves nothing.
        NSDictionary *spec = nil;
        struct FrameStats stats = {0};
        VTDecompressionOutputCallbackRecord callback = {output, &stats};
        VTDecompressionSessionRef session = NULL;
        OSStatus status;
        uint64_t sessionStarted = river_video_now();
        fprintf(stderr, "phase=session-create-start\n");
        {
            // Verified against the iOS 16.7 export and call site. The option
            // makes the standalone process own decoding and its diagnostics.
            typedef OSStatus (*CreateWithOptions)(CFAllocatorRef, CMVideoFormatDescriptionRef,
                CFDictionaryRef, CFDictionaryRef, const VTDecompressionOutputCallbackRecord *,
                CFDictionaryRef, VTDecompressionSessionRef *);
            CreateWithOptions create = dlsym(RTLD_DEFAULT, "VTDecompressionSessionCreateWithOptions");
            const CFStringRef *key = dlsym(RTLD_DEFAULT,
                "kVTDecompressionSessionOption_AllowClientProcessDecode");
            if (!create || !key || !*key) {
                CFRelease(sample);
                fprintf(stderr, "local decoder API unavailable\n");
                return 1;
            }
            NSDictionary *options = @{(__bridge NSString *)*key: @YES};
            status = create(NULL, format, (__bridge CFDictionaryRef)spec,
                (__bridge CFDictionaryRef)attributes, &callback,
                (__bridge CFDictionaryRef)options, &session);
        }
        struct timespec ready;
        clock_gettime(CLOCK_MONOTONIC, &ready);
        double setupSeconds = ready.tv_sec - started.tv_sec + (ready.tv_nsec-started.tv_nsec)/1e9;
        printf("phase=session-create-complete status=%d setup_seconds=%.6f session_seconds=%.6f hardwareSupport=%d\n",
            status, setupSeconds, (river_video_now()-sessionStarted)/1e9, VTIsHardwareDecodeSupported(kCMVideoCodecType_H264));
        if (status) {
            CFRelease(sample);
            return 1;
        }

        river_video_begin_decode();
        uint64_t decodeStarted = river_video_now();
        stats.decodeStarted = decodeStarted;
        unsigned inputs = 0;
        do {
            ++inputs;
            if (inputs == 1) fprintf(stderr, "phase=first-decode\n");
            status = VTDecompressionSessionDecodeFrame(session, sample, 0, NULL, NULL);
            if (inputs == 1) printf("phase=first-decode-complete status=%d decode_seconds=%.6f\n",
                status, (river_video_now()-decodeStarted)/1e9);
            CFRelease(sample);
            if (status) break;
        } while ((sample = nextPacket(&fixture)));

        fprintf(stderr, "phase=drain inputs=%u\n", inputs);
        OSStatus finish = VTDecompressionSessionFinishDelayedFrames(session);
        OSStatus wait = VTDecompressionSessionWaitForAsynchronousFrames(session);
        CFTypeRef property = NULL;
        OSStatus propertyStatus = VTSessionCopyProperty(session, CFSTR("UsingHardwareAcceleratedVideoDecoder"),
                                                        NULL, &property);
        printf("inputs=%u outputs=%u changing=%u bad=%u decode=%d drain=%d wait=%d "
               "packets=%lu hardwarePropertyStatus=%d hardware=%s\n",
               inputs, stats.frames, stats.changingFrames, stats.badFrames, status, finish, wait,
               (unsigned long)fixture.packets.count, propertyStatus,
               !propertyStatus && property == kCFBooleanFalse ? "no" :
               !propertyStatus && property == kCFBooleanTrue ? "yes" : "unknown");
        printf("phase=decode-complete decode_seconds=%.6f\n", (river_video_now()-decodeStarted)/1e9);
        if (property) CFRelease(property);
        VTDecompressionSessionInvalidate(session);
        CFRelease(session);
        CFRelease(fixture.format);
        return status || finish || wait || fixture.index != fixture.packets.count ||
            stats.badFrames || stats.frames != fixture.packets.count || inputs != fixture.packets.count || stats.changingFrames < 2;
    }
}
