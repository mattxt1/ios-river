#include <CommonCrypto/CommonDigest.h>
#include <CoreFoundation/CoreFoundation.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#define CACHE_PATH "/private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/Library/Caches/com.apple.MobileGestalt.plist"
enum { MAX_FILE = 1024 * 1024, CACHE_SIZE = 0x14e2, CLASSIC_PRESENT = 0x12c0,
       CLASSIC_VALUE = 0x180, RAW_PRESENT = 0x12bf };

static int refuse(const char *reason) {
    fprintf(stderr, "cache_meta=refused reason=%s\n", reason);
    return 1;
}

static int has_type(CFTypeRef value, CFTypeID type) {
    return value && CFGetTypeID(value) == type;
}

static int inspect(const uint8_t *bytes, size_t size) {
    CFDataRef input = CFDataCreateWithBytesNoCopy(kCFAllocatorDefault, bytes,
                                                 (CFIndex)size, kCFAllocatorNull);
    if (!input) return refuse("allocation");
    CFPropertyListFormat format = 0;
    CFPropertyListRef plist = CFPropertyListCreateWithData(
        kCFAllocatorDefault, input, kCFPropertyListImmutable, &format, NULL);
    CFRelease(input);
    if (!has_type(plist, CFDictionaryGetTypeID())) {
        if (plist) CFRelease(plist);
        return refuse("plist_envelope");
    }

    CFTypeRef version = CFDictionaryGetValue(plist, CFSTR("CacheVersion"));
    CFTypeRef uuid = CFDictionaryGetValue(plist, CFSTR("CacheUUID"));
    CFTypeRef data = CFDictionaryGetValue(plist, CFSTR("CacheData"));
    CFTypeRef extras = CFDictionaryGetValue(plist, CFSTR("CacheExtra"));
    const char *error = NULL;
    if (!has_type(version, CFStringGetTypeID()) || !CFEqual(version, CFSTR("20H392")) ||
        !has_type(uuid, CFStringGetTypeID()) ||
        !CFEqual(uuid, CFSTR("42F6FA57-C5A1-4134-9BF4-AB00F962EAE8"))) {
        error = "build_or_schema";
    } else if (!has_type(data, CFDataGetTypeID()) || CFDataGetLength(data) != CACHE_SIZE) {
        error = "cache_data";
    } else if (!has_type(extras, CFDictionaryGetTypeID())) {
        error = "cache_extra";
    } else if (format != kCFPropertyListBinaryFormat_v1_0 &&
               format != kCFPropertyListXMLFormat_v1_0) {
        error = "plist_format";
    } else {
        const uint8_t *slots = CFDataGetBytePtr(data);
        if (slots[CLASSIC_PRESENT] > 1 || slots[CLASSIC_VALUE] > 1 ||
            slots[RAW_PRESENT] > 1) {
            error = "slot_encoding";
        } else {
            const int alias = CFDictionaryContainsKey(extras, CFSTR("bluetooth")) ||
                CFDictionaryContainsKey(extras, CFSTR("XSLlJd/8sMyXO0qtvvUTBQ")) ||
                CFDictionaryContainsKey(extras, CFSTR("BluetoothAddressData")) ||
                CFDictionaryContainsKey(extras, CFSTR("jSDzacs4RYWnWxn142UBLQ"));
            unsigned char sha[CC_SHA256_DIGEST_LENGTH];
            CC_SHA256(bytes, (CC_LONG)size, sha);
            printf("cache_meta=ok format=%s build=20H392 "
                   "schema_uuid=42F6FA57-C5A1-4134-9BF4-AB00F962EAE8 sha256=",
                   format == kCFPropertyListBinaryFormat_v1_0 ? "binary" : "xml");
            for (size_t i = 0; i < sizeof sha; i++) printf("%02x", sha[i]);
            printf(" classic_slot=48 classic_present=%u classic_value=%s "
                   "raw_slot=47 raw_present=%u related_extra_alias=%d\n",
                   (unsigned)slots[CLASSIC_PRESENT],
                   !slots[CLASSIC_PRESENT] ? "absent" :
                       slots[CLASSIC_VALUE] ? "true" : "false",
                   (unsigned)slots[RAW_PRESENT], alias);
        }
    }
    CFRelease(plist);
    return error ? refuse(error) : 0;
}

int main(int argc, char **argv) {
    (void)argv;
    if (argc != 1) return refuse("arguments");
    int fd = open(CACHE_PATH, O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK);
    if (fd < 0) {
        fprintf(stderr, "cache_meta=refused reason=open errno=%d\n", errno);
        return 1;
    }

    struct stat before, after;
    uint8_t *bytes = NULL;
    size_t size = 0;
    const char *error = NULL;
    if (fstat(fd, &before) || !S_ISREG(before.st_mode) || before.st_nlink != 1 ||
        before.st_size < 1 || before.st_size > MAX_FILE) {
        error = "file_type_or_size";
    } else {
        size = (size_t)before.st_size;
        bytes = malloc(size);
        if (!bytes) error = "allocation";
    }
    for (size_t pos = 0; !error && pos < size;) {
        ssize_t got = read(fd, bytes + pos, size - pos);
        if (got > 0) pos += (size_t)got;
        else if (got < 0 && errno == EINTR) continue;
        else error = "read";
    }
    if (!error && (fstat(fd, &after) || after.st_size != before.st_size ||
        after.st_nlink != before.st_nlink ||
        memcmp(&after.st_mtimespec, &before.st_mtimespec, sizeof before.st_mtimespec) ||
        memcmp(&after.st_ctimespec, &before.st_ctimespec, sizeof before.st_ctimespec))) {
        error = "file_changed";
    }
    close(fd);
    int result = error ? refuse(error) : inspect(bytes, size);
    free(bytes);
    return result;
}
