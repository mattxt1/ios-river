#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurfaceRef.h>

int main(void)
{
    @autoreleasepool {
        const OSType formats[] = {kCVPixelFormatType_32BGRA, kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,
            kCVPixelFormatType_420YpCbCr8BiPlanarFullRange, kCVPixelFormatType_420YpCbCr8Planar};
        for (size_t i = 0; i < sizeof(formats) / sizeof(formats[0]); ++i) {
            for (int surface = 0; surface <= 1; ++surface) {
                CVPixelBufferRef pixel = NULL;
                NSDictionary *attrs = surface ? @{(id)kCVPixelBufferIOSurfacePropertiesKey: @{}} : nil;
                CVReturn ret = CVPixelBufferCreate(NULL, 320, 180, formats[i], (__bridge CFDictionaryRef)attrs, &pixel);
                printf("format=%08x requestedSurface=%d result=%d", formats[i], surface, ret);
                if (pixel) {
                    printf(" actualSurface=%d planes=%zu stride=%zu", CVPixelBufferGetIOSurface(pixel) != NULL,
                        CVPixelBufferGetPlaneCount(pixel), CVPixelBufferGetBytesPerRow(pixel));
                    CFRelease(pixel);
                }
                putchar('\n');
                fflush(stdout);
            }
        }
    }
}
