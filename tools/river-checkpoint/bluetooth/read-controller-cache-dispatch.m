#import <Foundation/Foundation.h>
#import <objc/message.h>
#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <uuid/uuid.h>

extern int proc_kmsgbuf(void *, uint32_t);

static CFDataRef read_address(CFTypeRef (*property)(uint32_t, CFStringRef, CFAllocatorRef, unsigned),
                              uint32_t entry, CFStringRef key)
{
    CFTypeRef value = entry && property ? property(entry, key, kCFAllocatorDefault, 0) : NULL;
    if (value && CFGetTypeID(value) == CFDataGetTypeID() && CFDataGetLength((CFDataRef)value) == 6)
        return (CFDataRef)value;
    if (value) CFRelease(value);
    return NULL;
}

static int nonzero_address(CFDataRef value)
{
    if (!value) return -1;
    const uint8_t *bytes = CFDataGetBytePtr(value);
    uint8_t any = 0, all = 255;
    for (unsigned i = 0; i < 6; i++) {
        any |= bytes[i];
        all &= bytes[i];
    }
    return any != 0 && all != 255;
}

static bool formatted_matches(CFTypeRef value, CFDataRef address)
{
    if (!value || !address || CFGetTypeID(value) != CFStringGetTypeID())
        return false;
    const uint8_t *b = CFDataGetBytePtr(address);
    char expected[18], observed[18];
    snprintf(expected, sizeof(expected), "%02x:%02x:%02x:%02x:%02x:%02x",
             b[0], b[1], b[2], b[3], b[4], b[5]);
    return CFStringGetCString((CFStringRef)value, observed, sizeof(observed), kCFStringEncodingASCII)
        && strcasecmp(expected, observed) == 0;
}

static int capability(CFTypeRef (*answer)(CFStringRef), CFStringRef key)
{
    CFTypeRef value = answer ? answer(key) : NULL;
    if (!value) return -1;
    int result = -2;
    if (CFGetTypeID(value) == CFBooleanGetTypeID())
        result = CFBooleanGetValue((CFBooleanRef)value);
    else if (CFGetTypeID(value) == CFNumberGetTypeID())
        (void)CFNumberGetValue((CFNumberRef)value, kCFNumberIntType, &result);
    CFRelease(value);
    return result;
}

static int uncached_classic(void *exported_answer)
{
    uuid_t current, expected;
    bool (*cache_uuid)(uuid_t) = dlsym(RTLD_DEFAULT, "_dyld_get_shared_cache_uuid");
    if (!exported_answer || !cache_uuid || !cache_uuid(current) ||
        uuid_parse("8F970452-C9E3-3E88-B114-FEB1864BC9E0", expected) ||
        uuid_compare(current, expected))
        return -1;
    const unsigned char export_code[] = {0x01, 0x00, 0x80, 0xd2, 0xaa, 0xfe, 0xff, 0x17};
    const unsigned char provider_code[] = {0xf4, 0x4f, 0xbe, 0xa9, 0xfd, 0x7b, 0x01, 0xa9,
                                            0xfd, 0x43, 0x00, 0x91, 0x46, 0xd7, 0xff, 0x97};
    const unsigned char *answer = exported_answer;
    const unsigned char *provider = answer + (0x19c572b18 - 0x19c556994);
    if (memcmp(answer, export_code, sizeof(export_code)) ||
        memcmp(provider, provider_code, sizeof(provider_code)))
        return -2;
    int (*predicate)(void) = (int (*)(void))(uintptr_t)provider;
    int result = predicate();
    return result == 0 || result == 1 ? result : -3;
}

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1 || geteuid() != 0)
        return 64;
    alarm(5);
    @autoreleasepool {
        void *mg = dlopen("/usr/lib/libMobileGestalt.dylib", RTLD_LAZY | RTLD_LOCAL);
        CFTypeRef (*answer)(CFStringRef) = mg ? dlsym(mg, "MGCopyAnswer") : NULL;
        CFTypeRef (*cache)(CFStringRef) = mg ? dlsym(mg, "_MGCacheCopyValueForKey") : NULL;
        int cached_before = capability(cache, CFSTR("bluetooth"));
        int classic = capability(answer, CFSTR("bluetooth"));
        int le = capability(answer, CFSTR("bluetooth-le"));
        void *bt = dlopen("/System/Library/PrivateFrameworks/BluetoothManager.framework/BluetoothManager",
                          RTLD_LAZY | RTLD_LOCAL);
        Class type = bt ? objc_getClass("BluetoothManager") : Nil;
        SEL shared = sel_registerName("sharedInstance");
        id manager = type && [type respondsToSelector:shared] ?
            ((id (*)(id, SEL))objc_msgSend)(type, shared) : nil;
        int available = -1, enabled = -1, powered = -1;
        if (manager) {
            CFRunLoopRunInMode(kCFRunLoopDefaultMode, 1.0, false);
            SEL selector = sel_registerName("available");
            if ([manager respondsToSelector:selector])
                available = ((int (*)(id, SEL))objc_msgSend)(manager, selector);
            selector = sel_registerName("enabled");
            if ([manager respondsToSelector:selector])
                enabled = ((BOOL (*)(id, SEL))objc_msgSend)(manager, selector);
            selector = sel_registerName("powered");
            if ([manager respondsToSelector:selector])
                powered = ((BOOL (*)(id, SEL))objc_msgSend)(manager, selector);
        }
        void *io = dlopen("/System/Library/Frameworks/IOKit.framework/IOKit", RTLD_LAZY | RTLD_LOCAL);
        uint32_t (*find)(uint32_t, const char *) = io ? dlsym(io, "IORegistryEntryFromPath") : NULL;
        CFTypeRef (*property)(uint32_t, CFStringRef, CFAllocatorRef, unsigned) =
            io ? dlsym(io, "IORegistryEntryCreateCFProperty") : NULL;
        int (*release)(uint32_t) = io ? dlsym(io, "IOObjectRelease") : NULL;
        uint32_t node = find ? find(0, "IODeviceTree:/bluetooth") : 0;
        uint32_t chosen = find ? find(0, "IODeviceTree:/chosen") : 0;
        CFDataRef node_address = read_address(property, node, CFSTR("local-mac-address"));
        CFDataRef chosen_address = read_address(property, chosen, CFSTR("mac-address-bluetooth0"));
        CFTypeRef mg_address = answer ? answer(CFSTR("BluetoothAddress")) : NULL;
        int description_present = mg_address && CFGetTypeID(mg_address) == CFStringGetTypeID();
        int chosen_valid = nonzero_address(chosen_address);
        int registry_agrees = node_address && chosen_address && CFEqual(node_address, chosen_address);
        bool description_matches = formatted_matches(mg_address, chosen_address);
        if (mg_address) CFRelease(mg_address);
        CFTypeRef raw = answer ? answer(CFSTR("jSDzacs4RYWnWxn142UBLQ")) : NULL;
        int raw_matches = raw && chosen_address && CFGetTypeID(raw) == CFDataGetTypeID()
            && CFEqual(raw, chosen_address);
        if (raw) CFRelease(raw);

        void (*clear_local_cache)(void) = mg ? dlsym(mg, "_MGClearInProcessCache") : NULL;
        int classic_after = -1, cached_after = -1, cached_cleared = -1;
        if (clear_local_cache) {
            /* The exact stock implementation only releases this process's cached objects. */
            clear_local_cache();
            cached_cleared = capability(cache, CFSTR("bluetooth"));
            classic_after = capability(answer, CFSTR("bluetooth"));
            cached_after = capability(cache, CFSTR("bluetooth"));
        }
        if (node_address) CFRelease(node_address);
        if (chosen_address) CFRelease(chosen_address);
        if (node && release) (void)release(node);
        if (chosen && release) (void)release(chosen);
        static char log[1024 * 1024];
        const int bytes = proc_kmsgbuf(log, sizeof(log));
        const size_t count = bytes >= 0 && (size_t)bytes <= sizeof(log) ? (size_t)bytes : 0;
        #define MARKER(text) (memmem(log, count, text, sizeof(text) - 1) != NULL)
        printf("gestalt_bt=%d gestalt_le=%d manager=%d available=%d enabled=%d powered=%d "
               "dt_node=%d dt_address=%d chosen_node=%d chosen_address=%d "
               "attach_log=%d identity_log=%d radio_scan_log=%d "
               "chosen_valid=%d registry_agrees=%d mg_address_string=%d mg_address_matches=%d\n",
               classic, le, manager != nil, available, enabled, powered, node != 0, node_address != NULL,
               chosen != 0, chosen_address != NULL, MARKER("RIVER BT: DeviceTree controller attached=1"),
               MARKER("RIVER BT: DeviceTree verified controller identity published=1"),
               MARKER("opcode=0x200c status=0"), chosen_valid, registry_agrees,
               description_present, description_matches);
        printf("classic_cached_before=%d classic_cache_just_cleared=%d classic_after_local_clear=%d "
               "classic_cached_after=%d raw_address_matches=%d direct_provider=%d\n",
               cached_before, cached_cleared, classic_after, cached_after, raw_matches,
               uncached_classic((void *)answer));
        #undef MARKER
    }
    return 0;
}
