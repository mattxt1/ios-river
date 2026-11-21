#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurfaceRef.h>
#include <mach/mach.h>
#include "river-video-deadline.h"

static BOOL check(OSType format)
{
    CVPixelBufferRef original = NULL;
    NSDictionary *attrs = @{(id)kCVPixelBufferIOSurfacePropertiesKey: @{}};
    CVReturn status = CVPixelBufferCreate(NULL,320,180,format,(__bridge CFDictionaryRef)attrs,&original);
    printf("format=%08x create=%d\n",format,status);
    if (status) return NO;
    if (CVPixelBufferLockBaseAddress(original,0)) { CFRelease(original); return NO; }
    size_t planes = CVPixelBufferGetPlaneCount(original);
    if (planes != (format==kCVPixelFormatType_32BGRA?0:2)) {
        CVPixelBufferUnlockBaseAddress(original,0);
        CFRelease(original);
        return NO;
    }
    if (planes) {
        for (size_t i=0;i<planes;++i) {
            uint8_t *base=CVPixelBufferGetBaseAddressOfPlane(original,i);
            if (!base) {
                CVPixelBufferUnlockBaseAddress(original,0);
                CFRelease(original);
                return NO;
            }
            size_t length=CVPixelBufferGetBytesPerRowOfPlane(original,i)*CVPixelBufferGetHeightOfPlane(original,i);
            memset(base,i?128:64,length);
        }
    } else {
        void *base=CVPixelBufferGetBaseAddress(original);
        if (!base) {
            CVPixelBufferUnlockBaseAddress(original,0);
            CFRelease(original);
            return NO;
        }
        memset(base,0x22,
            CVPixelBufferGetBytesPerRow(original)*CVPixelBufferGetHeight(original));
    }
    CVPixelBufferUnlockBaseAddress(original,0);
    mach_port_t port=IOSurfaceCreateMachPort(CVPixelBufferGetIOSurface(original));
    CFRelease(original);
    if (port==MACH_PORT_NULL) return NO;
    IOSurfaceRef surface=IOSurfaceLookupFromMachPort(port);
    printf("format=%08x after_producer_release import=%d\n",format,surface!=NULL);
    CVPixelBufferRef received=NULL;
    status=surface?CVPixelBufferCreateWithIOSurface(NULL,surface,NULL,&received):-1;
    printf("format=%08x reconstruct=%d\n",format,status);
    BOOL okay=NO;
    if (!status && !CVPixelBufferLockBaseAddress(received,kCVPixelBufferLock_ReadOnly)) {
        okay=CVPixelBufferGetWidth(received)==320 && CVPixelBufferGetHeight(received)==180 &&
            CVPixelBufferGetPixelFormatType(received)==format && CVPixelBufferGetPlaneCount(received)==planes;
        for (size_t i=0;i<(planes?planes:1);++i) {
            const uint8_t *base=planes?CVPixelBufferGetBaseAddressOfPlane(received,i):CVPixelBufferGetBaseAddress(received);
            size_t stride=planes?CVPixelBufferGetBytesPerRowOfPlane(received,i):CVPixelBufferGetBytesPerRow(received);
            size_t height=planes?CVPixelBufferGetHeightOfPlane(received,i):CVPixelBufferGetHeight(received);
            size_t visible=planes?320:1280;
            if (!base || stride<visible) { okay=NO; break; }
            uint8_t expected=planes?(i?128:64):0x22;
            for(size_t y=0;y<height;++y) for(size_t x=0;x<visible;++x) {
                if(base[y*stride+x]!=expected) okay=NO;
            }
        }
        CVPixelBufferUnlockBaseAddress(received,kCVPixelBufferLock_ReadOnly);
    }
    printf("format=%08x geometry_and_pixels=%d\n",format,okay);
    if(received) CFRelease(received);
    if(surface) CFRelease(surface);
    mach_port_deallocate(mach_task_self(),port);
    return okay;
}
int main(void) { @autoreleasepool {
    setvbuf(stdout,NULL,_IOLBF,0);
    if (river_video_start_deadline()) return 1;
    BOOL bgra=check(kCVPixelFormatType_32BGRA);
    BOOL nv12=check(kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange);
    return !(bgra && nv12);
} }
