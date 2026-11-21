#import <AVFoundation/AVFoundation.h>
#import <CoreVideo/CoreVideo.h>
#import <VideoToolbox/VideoToolbox.h>
#include "river-video-deadline.h"
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

struct FrameStats {
    unsigned frames;
    unsigned changingFrames;
    unsigned badFrames;
    uint64_t lastHash;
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

static CMSampleBufferRef nextCompressedSample(AVAssetReaderTrackOutput *output)
{
    CMSampleBufferRef sample;
    while ((sample = [output copyNextSampleBuffer])) {
        if (CMSampleBufferGetDataBuffer(sample) && CMSampleBufferGetNumSamples(sample) > 0)
            return sample;
        CFRelease(sample);
    }
    return NULL;
}

int main(int argc, const char *argv[])
{
    @autoreleasepool {
        setvbuf(stdout, NULL, _IOLBF, 0);
        if (argc != 4 || (strcmp(argv[2], "default") && strcmp(argv[2], "software") && strcmp(argv[2], "local")) ||
            (strcmp(argv[3], "auto") && strcmp(argv[3], "nv12") && strcmp(argv[3], "bgra"))) {
            fprintf(stderr, "usage: river-video-decode FILE default|software|local auto|nv12|bgra\n");
            return 2;
        }
        if (river_video_start_deadline()) {
            fprintf(stderr, "could not start self deadline\n");
            return 1;
        }
        fprintf(stderr, "phase=asset-open deadline=10s hard_exit=12s\n");
        AVURLAsset *asset = [AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:@(argv[1])] options:nil];
        AVAssetTrack *track = [asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
        NSError *error = nil;
        AVAssetReader *reader = [[AVAssetReader alloc] initWithAsset:asset error:&error];
        if (!track || !reader) {
            NSLog(@"open failed: %@", error);
            return 1;
        }
        AVAssetReaderTrackOutput *samples =
            [[AVAssetReaderTrackOutput alloc] initWithTrack:track outputSettings:nil];
        if (![reader canAddOutput:samples]) return 1;
        [reader addOutput:samples];
        if (![reader startReading]) {
            NSLog(@"reader start failed: %@", reader.error);
            return 1;
        }
        CMSampleBufferRef sample = nextCompressedSample(samples);
        if (!sample) {
            NSLog(@"first sample missing: %@", reader.error);
            return 1;
        }
        CMVideoFormatDescriptionRef format = CMSampleBufferGetFormatDescription(sample);
        FourCharCode subtype = CMFormatDescriptionGetMediaSubType(format);
        if (subtype != kCMVideoCodecType_H264) {
            CFRelease(sample);
            fprintf(stderr, "expected H.264 input\n");
            return 1;
        }
        OSType requested = !strcmp(argv[3], "nv12") ? kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange :
            kCVPixelFormatType_32BGRA;
        NSDictionary *attributes = !strcmp(argv[3], "auto") ? nil :
            @{(id)kCVPixelBufferPixelFormatTypeKey: @(requested)};
        // iOS 16 predates the public declarations. Log the actual return value of
        // the decoder property, since accepting the request alone proves nothing.
        NSDictionary *spec = !strcmp(argv[2], "software") ?
            @{@"EnableHardwareAcceleratedVideoDecoder": @NO} : nil;
        struct FrameStats stats = {0};
        VTDecompressionOutputCallbackRecord callback = {output, &stats};
        VTDecompressionSessionRef session = NULL;
        OSStatus status;
        if (!strcmp(argv[2], "local")) {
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
        } else {
            status = VTDecompressionSessionCreate(NULL, format, (__bridge CFDictionaryRef)spec,
                (__bridge CFDictionaryRef)attributes, &callback, &session);
        }
        printf("create=%d mode=%s format=%s hardwareSupport=%d\n", status, argv[2], argv[3],
               VTIsHardwareDecodeSupported(kCMVideoCodecType_H264));
        if (status) {
            CFRelease(sample);
            return 1;
        }

        unsigned inputs = 0;
        do {
            ++inputs;
            if (inputs == 1) fprintf(stderr, "phase=first-decode\n");
            status = VTDecompressionSessionDecodeFrame(session, sample, 0, NULL, NULL);
            CFRelease(sample);
            if (status) break;
        } while ((sample = nextCompressedSample(samples)));

        fprintf(stderr, "phase=drain inputs=%u\n", inputs);
        OSStatus finish = VTDecompressionSessionFinishDelayedFrames(session);
        OSStatus wait = VTDecompressionSessionWaitForAsynchronousFrames(session);
        CFTypeRef property = NULL;
        OSStatus propertyStatus = VTSessionCopyProperty(session, CFSTR("UsingHardwareAcceleratedVideoDecoder"),
                                                        NULL, &property);
        printf("inputs=%u outputs=%u changing=%u bad=%u decode=%d drain=%d wait=%d "
               "reader=%ld hardwarePropertyStatus=%d hardware=%s\n",
               inputs, stats.frames, stats.changingFrames, stats.badFrames, status, finish, wait,
               (long)reader.status, propertyStatus,
               !propertyStatus && property == kCFBooleanFalse ? "no" :
               !propertyStatus && property == kCFBooleanTrue ? "yes" : "unknown");
        if (property) CFRelease(property);
        VTDecompressionSessionInvalidate(session);
        CFRelease(session);
        if (reader.error) NSLog(@"reader: %@", reader.error);
        return status || finish || wait || reader.status != AVAssetReaderStatusCompleted ||
            stats.badFrames || stats.frames != inputs || stats.changingFrames < 2;
    }
}
