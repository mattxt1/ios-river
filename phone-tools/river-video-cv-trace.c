/* Local-only diagnostic for the signed decoder probe. Forward each call and
 * report allocation metadata and status. Do not inspect pixel data. */
#include <CoreVideo/CoreVideo.h>
#include <IOSurface/IOSurfaceRef.h>
#include <stdatomic.h>
#include <stdio.h>

static atomic_uint calls;

static bool log_call(void)
{
    unsigned count = atomic_load_explicit(&calls, memory_order_relaxed);
    return count < 64 && atomic_fetch_add_explicit(&calls, 1, memory_order_relaxed) < 64;
}

static void log_pixel(const char *function, CVReturn status, CVPixelBufferRef output)
{
    if (!log_call()) return;
    if (!status && output) {
        fprintf(stderr, "river-cv %s status=0 %zux%zu format=%08x planes=%zu surface=%d\n",
                function, CVPixelBufferGetWidth(output), CVPixelBufferGetHeight(output),
                CVPixelBufferGetPixelFormatType(output), CVPixelBufferGetPlaneCount(output),
                CVPixelBufferGetIOSurface(output) != NULL);
    } else {
        fprintf(stderr, "river-cv %s status=%d\n", function, status);
    }
}

static CVReturn trace_create(CFAllocatorRef allocator, size_t width, size_t height,
                             OSType format, CFDictionaryRef attrs, CVPixelBufferRef *output)
{
    CVReturn status = CVPixelBufferCreate(allocator, width, height, format, attrs, output);
    if (status && log_call()) {
        fprintf(stderr, "river-cv buffer request %zux%zu format=%08x failed=%d\n",
                width, height, format, status);
    } else if (!status) {
        log_pixel("buffer", status, output ? *output : NULL);
    }
    return status;
}

static CVReturn trace_pool_create(CFAllocatorRef allocator, CFDictionaryRef poolAttrs,
                                  CFDictionaryRef pixelAttrs, CVPixelBufferPoolRef *output)
{
    CVReturn status = CVPixelBufferPoolCreate(allocator, poolAttrs, pixelAttrs, output);
    if (log_call()) fprintf(stderr, "river-cv pool-create status=%d\n", status);
    return status;
}

static CVReturn trace_pool_pixel(CFAllocatorRef allocator, CVPixelBufferPoolRef pool,
                                 CVPixelBufferRef *output)
{
    CVReturn status = CVPixelBufferPoolCreatePixelBuffer(allocator, pool, output);
    log_pixel("pool-pixel", status, !status && output ? *output : NULL);
    return status;
}

static CVReturn trace_pool_aux_pixel(CFAllocatorRef allocator, CVPixelBufferPoolRef pool,
                                     CFDictionaryRef attrs, CVPixelBufferRef *output)
{
    CVReturn status = CVPixelBufferPoolCreatePixelBufferWithAuxAttributes(allocator, pool, attrs, output);
    log_pixel("pool-aux-pixel", status, !status && output ? *output : NULL);
    return status;
}

static CVReturn trace_from_surface(CFAllocatorRef allocator, IOSurfaceRef surface,
                                    CFDictionaryRef attrs, CVPixelBufferRef *output)
{
    CVReturn status = CVPixelBufferCreateWithIOSurface(allocator, surface, attrs, output);
    log_pixel("from-surface", status, !status && output ? *output : NULL);
    return status;
}

#define INTERPOSE(replacement, original) \
    __attribute__((used, section("__DATA,__interpose"))) \
    static const struct { const void *replacement; const void *original; } pair_##original = { \
        (const void *)(replacement), (const void *)(original) \
    }

INTERPOSE(trace_create, CVPixelBufferCreate);
INTERPOSE(trace_pool_create, CVPixelBufferPoolCreate);
INTERPOSE(trace_pool_pixel, CVPixelBufferPoolCreatePixelBuffer);
INTERPOSE(trace_pool_aux_pixel, CVPixelBufferPoolCreatePixelBufferWithAuxAttributes);
INTERPOSE(trace_from_surface, CVPixelBufferCreateWithIOSurface);
