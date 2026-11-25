#include "HFIPageTable.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static _Alignas(RiverHFIPageBytes) uint64_t bytes[RiverHFIPageTableCount][RiverHFIPageBytes / 8];

int main(void)
{
    const uint64_t backing = 0x30000000;
    struct RiverHFIPageTable tables[RiverHFIPageTableCount];
    for (unsigned i = 0; i < RiverHFIPageTableCount; i++) {
        tables[i] = (struct RiverHFIPageTable){bytes[i], 0x40000000 + i * RiverHFIPageBytes};
    }
    memset(bytes, 0x9c, sizeof(bytes));
    assert(!RiverHFIBuildPageTables(tables, backing, 39, false));
    assert(!RiverHFIBuildPageTables(tables, backing + 1, 39, true));
    assert(!RiverHFIBuildPageTables(tables, backing, 31, true));
    assert(!RiverHFIBuildPageTables(tables, 0x80000000, 39, true));
    struct RiverHFIPageTable original = tables[3];
    tables[3].physicalAddress = tables[2].physicalAddress;
    assert(!RiverHFIBuildPageTables(tables, backing, 39, true));
    tables[3].physicalAddress = backing + RiverHFIPageBytes;
    assert(!RiverHFIBuildPageTables(tables, backing, 39, true));
    tables[3] = original;
    for (unsigned i = 0; i < RiverHFIPageTableCount; i++) {
        for (unsigned slot = 0; slot < RiverHFIPageBytes / 8; slot++) {
            assert(bytes[i][slot] == UINT64_C(0x9c9c9c9c9c9c9c9c));
        }
    }
    assert(RiverHFIBuildPageTables(tables, backing, 39, true));
    unsigned l1 = RIVER_HFI_QUEUE_IOVA >> 30;
    unsigned l2 = (RIVER_HFI_QUEUE_IOVA >> 21) & 511;
    for (unsigned slot = 0; slot < 512; slot++) {
        assert(bytes[0][slot] == (slot == l1 ? (tables[1].physicalAddress | 3) : 0));
        assert(bytes[1][slot] == (slot == l2 ? (tables[2].physicalAddress | 3) :
            slot == l2 + 1 ? (tables[3].physicalAddress | 3) : 0));
    }
    for (unsigned page = 0; page < 1024; page++) {
        const uint64_t flags = (UINT64_C(3) << 53) | 0xe07;
        uint64_t expected = page < 768 ? ((backing + page * RiverHFIPageBytes) | flags) : 0;
        assert(bytes[2 + page / 512][page % 512] == expected);
    }
    puts("River HFI page-table layout covers only the queue region and preserves rejected allocations.");
}
