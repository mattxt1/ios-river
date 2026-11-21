#ifndef RIVER_VIDEO_FIXTURE_H
#define RIVER_VIDEO_FIXTURE_H
#import <Foundation/Foundation.h>
#import <CoreMedia/CoreMedia.h>
#include <string.h>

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

#endif
