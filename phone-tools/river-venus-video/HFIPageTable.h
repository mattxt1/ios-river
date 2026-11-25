#ifndef RIVER_VENUS_HFI_PAGE_TABLE_H
#define RIVER_VENUS_HFI_PAGE_TABLE_H

#include "HFIQueueTable.h"

enum { RiverHFIPageBytes = 4096, RiverHFIPageTableCount = 4 };
#define RIVER_HFI_QUEUE_IOVA UINT32_C(0x79000000)

struct RiverHFIPageTable {
    void *bytes;
    uint64_t physicalAddress;
};

/* Build an unpublished 39-bit, 4 KiB nonsecure stage-1 map for the fixed
 * 3 MiB HFI region. The owner supplies four distinct page-table allocations
 * and coherent read/write backing owned by this disabled context. Root,
 * middle and both leaf pages appear in that order. No installation occurs.
 */
bool RiverHFIBuildPageTables(const struct RiverHFIPageTable tables[static RiverHFIPageTableCount],
    uint64_t backing, unsigned physicalBits, bool coherent);

#endif
