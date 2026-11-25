#include "HFIPageTable.h"

#include <string.h>

static bool overlaps(uint64_t start, uint64_t size, uint64_t other, uint64_t otherSize)
{
    return other >= start ? other - start < size : start - other < otherSize;
}

static void descriptor(void *page, unsigned index, uint64_t value)
{
    uint8_t *slot = (uint8_t *)page + index * sizeof(value);
    for (unsigned i = 0; i < sizeof(value); i++) {
        slot[i] = (uint8_t)(value >> (8 * i));
    }
}

bool RiverHFIBuildPageTables(const struct RiverHFIPageTable tables[static RiverHFIPageTableCount],
    uint64_t backing, unsigned physicalBits, bool coherent)
{
    if (!coherent || physicalBits < 32 || physicalBits > 48 || !backing || (backing & 0x3fff)) {
        return false;
    }
    uint64_t physicalLimit = UINT64_C(1) << physicalBits;
    if (backing > physicalLimit - RiverHFIUCRegionBytes ||
        overlaps(backing, RiverHFIUCRegionBytes, 0x80000000, 0x800000)) {
        return false;
    }
    for (unsigned i = 0; i < RiverHFIPageTableCount; i++) {
        uint64_t address = tables[i].physicalAddress;
        if (!tables[i].bytes || !address || (address & (RiverHFIPageBytes - 1)) ||
            ((uintptr_t)tables[i].bytes & (RiverHFIPageBytes - 1)) ||
            address > physicalLimit - RiverHFIPageBytes ||
            overlaps(address, RiverHFIPageBytes, backing, RiverHFIUCRegionBytes) ||
            overlaps(address, RiverHFIPageBytes, 0x80000000, 0x800000)) {
            return false;
        }
        for (unsigned previous = 0; previous < i; previous++) {
            if (address == tables[previous].physicalAddress || tables[i].bytes == tables[previous].bytes) {
                return false;
            }
        }
    }
    for (unsigned i = 0; i < RiverHFIPageTableCount; i++) {
        memset(tables[i].bytes, 0, RiverHFIPageBytes);
    }
    const unsigned rootIndex = (RIVER_HFI_QUEUE_IOVA >> 30) & 511;
    const unsigned middleIndex = (RIVER_HFI_QUEUE_IOVA >> 21) & 511;
    descriptor(tables[0].bytes, rootIndex, tables[1].physicalAddress | 3);
    descriptor(tables[1].bytes, middleIndex, tables[2].physicalAddress | 3);
    descriptor(tables[1].bytes, middleIndex + 1, tables[3].physicalAddress | 3);

    /* Motorola ARM LPAE S1 normal-cacheable privileged RW, outer-shareable,
     * access flag, non-global, XN and page descriptor. */
    const uint64_t attributes = (UINT64_C(3) << 53) | 0xe07;
    for (unsigned page = 0; page < RiverHFIUCRegionBytes / RiverHFIPageBytes; page++) {
        uint64_t address = backing + page * RiverHFIPageBytes;
        descriptor(tables[2 + page / 512].bytes, page % 512, address | attributes);
    }
    return true;
}
