#import "Frames.h"
#import <CoreVideo/CoreVideo.h>
#import <VideoToolbox/VideoToolbox.h>
#include <dlfcn.h>
#include "../river-video-fixture.h"

@implementation RiverVideoFrame
- (CGImageRef)copyImage
{
    CGDataProviderRef provider = CGDataProviderCreateWithCFData((__bridge CFDataRef)self.pixels);
    CGColorSpaceRef color = CGColorSpaceCreateDeviceRGB();
    CGImageRef result = CGImageCreate(self.width, self.height, 8, 32, self.stride, color,
        kCGImageAlphaNoneSkipFirst | kCGBitmapByteOrder32Little, provider, NULL, false,
        kCGRenderingIntentDefault);
    CGColorSpaceRelease(color);
    CGDataProviderRelease(provider);
    return result;
}
@end

@interface RiverDecodeState : NSObject
@property(nonatomic, strong) NSMutableArray<RiverVideoFrame *> *frames;
@property(nonatomic) OSStatus error;
@end
@implementation RiverDecodeState
@end

static void frameOutput(void *context, void *source, OSStatus status, VTDecodeInfoFlags flags,
                        CVImageBufferRef image, CMTime pts, CMTime duration)
{
    (void)source; (void)flags; (void)pts; (void)duration;
    RiverDecodeState *state = (__bridge RiverDecodeState *)context;
    if (status || !image) { state.error = status ? status : -1; return; }
    if (CVPixelBufferGetPixelFormatType(image) != kCVPixelFormatType_32BGRA ||
        CVPixelBufferGetPlaneCount(image) != 0) { state.error = -2; return; }
    CVReturn lock = CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
    if (lock) { state.error = lock; return; }
    size_t width = CVPixelBufferGetWidth(image), height = CVPixelBufferGetHeight(image);
    size_t stride = CVPixelBufferGetBytesPerRow(image);
    const uint8_t *base = CVPixelBufferGetBaseAddress(image);
    // This app presents the verified fixture and bounds its copied frame memory.
    if (!base || width != 320 || height != 180 || stride < width * 4 || stride > 8192) {
        state.error = -3;
    } else if (state.frames.count >= 96) {
        state.error = -4;
    } else {
        RiverVideoFrame *frame = [RiverVideoFrame new];
        frame.width = width; frame.height = height; frame.stride = width * 4;
        NSMutableData *pixels = [NSMutableData dataWithLength:frame.stride * height];
        uint8_t *copy = pixels.mutableBytes;
        uint64_t hash = 14695981039346656037ULL;
        for (size_t y = 0; y < height; ++y) {
            memcpy(copy + y * frame.stride, base + y * stride, frame.stride);
            for (size_t x = 0; x < frame.stride; ++x) {
                hash ^= copy[y * frame.stride + x]; hash *= 1099511628211ULL;
            }
        }
        frame.pixels = pixels;
        frame.pixelHash = hash;
        @synchronized (state) {
            if (!state.frames.count) NSLog(@"RiverVideo first output BGRA %zux%zu hash=%016llx",
                width, height, (unsigned long long)hash);
            [state.frames addObject:frame];
        }
    }
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
}

NSArray<RiverVideoFrame *> *RiverDecodeFrames(NSString *path, NSError **error)
{
    struct Fixture fixture = {0};
    if (!loadFixture(path, &fixture)) {
        if (error) *error = [NSError errorWithDomain:@"RiverVideo" code:1 userInfo:
            @{NSLocalizedDescriptionKey: @"The bundled clip could not be read."}];
        return nil;
    }
    typedef OSStatus (*CreateWithOptions)(CFAllocatorRef, CMVideoFormatDescriptionRef,
        CFDictionaryRef, CFDictionaryRef, const VTDecompressionOutputCallbackRecord *,
        CFDictionaryRef, VTDecompressionSessionRef *);
    CreateWithOptions create = dlsym(RTLD_DEFAULT, "VTDecompressionSessionCreateWithOptions");
    const CFStringRef *key = dlsym(RTLD_DEFAULT, "kVTDecompressionSessionOption_AllowClientProcessDecode");
    VTDecompressionSessionRef session = NULL;
    RiverDecodeState *state = [RiverDecodeState new];
    state.frames = [NSMutableArray array];
    OSStatus status = -5;
    NSLog(@"RiverVideo session create start packets=%lu", (unsigned long)fixture.packets.count);
    if (create && key && *key) {
        NSDictionary *options = @{(__bridge NSString *)*key: @YES};
        NSDictionary *attributes = @{(id)kCVPixelBufferPixelFormatTypeKey: @(kCVPixelFormatType_32BGRA)};
        VTDecompressionOutputCallbackRecord callback = {frameOutput, (__bridge void *)state};
        status = create(NULL, fixture.format, NULL, (__bridge CFDictionaryRef)attributes,
            &callback, (__bridge CFDictionaryRef)options, &session);
    }
    NSLog(@"RiverVideo session=%d hardwareSupport=%d", status,
        VTIsHardwareDecodeSupported(kCMVideoCodecType_H264));
    if (!status) {
        CMSampleBufferRef sample;
        while ((sample = nextPacket(&fixture))) {
            status = VTDecompressionSessionDecodeFrame(session, sample, 0, NULL, NULL);
            CFRelease(sample);
            if (status) break;
        }
        OSStatus finish = VTDecompressionSessionFinishDelayedFrames(session);
        OSStatus wait = VTDecompressionSessionWaitForAsynchronousFrames(session);
        if (!status) status = finish ? finish : wait;
        CFTypeRef hardware = NULL;
        OSStatus property = VTSessionCopyProperty(session, CFSTR("UsingHardwareAcceleratedVideoDecoder"),
            NULL, &hardware);
        NSLog(@"RiverVideo hardwareProperty=%d value=%@", property, (__bridge id)hardware);
        if (hardware) CFRelease(hardware);
        VTDecompressionSessionInvalidate(session);
        CFRelease(session);
    }
    CFRelease(fixture.format);
    if (!status) status = state.error;
    if (!status && (fixture.index != fixture.packets.count || state.frames.count != fixture.packets.count))
        status = -6;
    NSLog(@"RiverVideo decoded=%lu inputs=%lu status=%d", (unsigned long)state.frames.count,
        (unsigned long)fixture.packets.count, status);
    if (status) {
        if (error) *error = [NSError errorWithDomain:@"RiverVideo" code:status userInfo:
            @{NSLocalizedDescriptionKey: @"The clip could not be decoded."}];
        return nil;
    }
    return [state.frames copy];
}
