/* Run in a disposable process on the pinned iOS cache. Verify a decoder
 * object's storage and lifetime before attempting any provider registration. */
#include <CoreFoundation/CoreFoundation.h>
#include <CoreMedia/CoreMedia.h>
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <uuid/uuid.h>

typedef OSStatus (*Start)(void *, void *, CMVideoFormatDescriptionRef);
typedef OSStatus (*Decode)(void *, void *, CMSampleBufferRef, uint32_t, uint32_t *);
typedef OSStatus (*Finish)(void *);

static unsigned finalized;

static void finalize(void *object)
{
    (void)object;
    finalized++;
}

static OSStatus no_start(void *decoder, void *session, CMVideoFormatDescriptionRef format)
{
    (void)decoder;
    (void)session;
    (void)format;
    return -12906;
}

static OSStatus no_decode(void *decoder, void *picture, CMSampleBufferRef sample, uint32_t flags,
    uint32_t *info)
{
    (void)decoder;
    (void)picture;
    (void)sample;
    (void)flags;
    if (info) *info = 0;
    return -12906;
}

static OSStatus no_finish(void *decoder)
{
    (void)decoder;
    return -12906;
}

/* The exported stock depth wrapper uses these prefixes in this cache.
 * Slots are neither registered nor called by this isolation test. */
static const struct {
    uint64_t version, storage;
    void *equal, *invalidate;
    void (*finalize)(void *);
    void *describe, *copy_property, *set_property, *barrier, *protocol;
} base_table = {1, sizeof(uint64_t), .finalize = finalize};

static const struct {
    uint64_t version;
    Start start;
    Decode decode;
    void *supported, *set, *serializable, *accept;
    Finish finish;
    void *tail[2];
} decoder_table = {2, .start = no_start, .decode = no_decode, .finish = no_finish};

static const struct { void *reserved; const void *base, *decoder; } vtable = {
    NULL, &base_table, &decoder_table
};

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1)
        return 64;
    alarm(4);
    uuid_t runtime;
    static const uuid_t expected = {0x8f,0x97,0x04,0x52,0xc9,0xe3,0x3e,0x88,
                                    0xb1,0x14,0xfe,0xb1,0x86,0x4b,0xc9,0xe0};
    bool (*cache_uuid)(uuid_t) = dlsym(RTLD_DEFAULT, "_dyld_get_shared_cache_uuid");
    if (!cache_uuid || !cache_uuid(runtime) || memcmp(runtime, expected, sizeof(expected))) {
        puts("cache_match=0 object_created=0 registration_attempted=0");
        return 0;
    }
    void *vt = dlopen("/System/Library/Frameworks/VideoToolbox.framework/VideoToolbox", RTLD_LAZY | RTLD_LOCAL);
    void *cm = dlopen("/System/Library/Frameworks/CoreMedia.framework/CoreMedia", RTLD_LAZY | RTLD_LOCAL);
    if (!vt || !cm)
        return 65;
    uintptr_t (*class_id)(void) = dlsym(vt, "VTVideoDecoderGetClassID");
    void *(*base)(void *) = dlsym(vt, "VTVideoDecoderGetCMBaseObject");
    OSStatus (*create)(CFAllocatorRef, const void *, uintptr_t, void **) = dlsym(cm, "CMDerivedObjectCreate");
    uint64_t *(*storage)(void *) = dlsym(cm, "CMBaseObjectGetDerivedStorage");
    if (!class_id || !base || !create || !storage)
        return 66;

    void *object = NULL;
    OSStatus status = create(kCFAllocatorDefault, &vtable, class_id(), &object);
    if (status || !object) {
        printf("cache_match=1 object_created=0 create_status=%d registration_attempted=0\n", status);
        return 67;
    }
    uint64_t *raw = storage(object);
    bool matches = false;
    if (raw) {
        *raw = UINT64_C(0xd617b1380b6d66ff);
        uint64_t *roundtrip = storage(base(object));
        matches = roundtrip == raw && *roundtrip == UINT64_C(0xd617b1380b6d66ff);
    }
    CFRelease(object);
    printf("cache_match=1 object_created=1 storage_roundtrip=%d finalizations=%u registration_attempted=0\n",
           matches, finalized);
    return !(matches && finalized == 1);
}
