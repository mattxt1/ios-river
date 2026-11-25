#include "HFIQueueTable.h"

#include <string.h>

static void word(uint8_t *bytes, unsigned index, uint32_t value)
{
    for (unsigned i = 0; i < 4; i++) {
        bytes[index * 4 + i] = (uint8_t)(value >> (i * 8));
    }
}

bool RiverHFIInitQueueTable(void *storage, size_t bytes, uint64_t iova)
{
    if (!storage || bytes < RiverHFIQueueAllocationBytes || !iova || (iova & 4095) ||
        iova > UINT32_MAX - (RiverHFIQueueAllocationBytes - 1)) {
        return false;
    }

    static const uint32_t table[] = {0, RiverHFIQueueTableBytes, 24, 56, RiverHFIQueueCount, RiverHFIQueueCount};
    uint8_t *memory = storage;
    for (unsigned i = 0; i < sizeof(table) / sizeof(*table); i++) {
        word(memory, i, table[i]);
    }
    for (unsigned i = 0; i < RiverHFIQueueCount; i++) {
        uint8_t *header = memory + 24 + 56 * i;
        uint32_t queue_address = (uint32_t)iova + RiverHFIQueueTableBytes + i * RiverHFIQueueBytes;
        const uint32_t values[] = {1, queue_address, 0x01010000 | i, RiverHFIQueueBytes / 4,
                                  0, 0, 1, 1, i == 2 ? 0 : 1, 0, 0, 0, 0, 0};
        for (unsigned field = 0; field < sizeof(values) / sizeof(*values); field++) {
            word(header, field, values[field]);
        }
    }
    return true;
}

bool RiverHFIPlanMemoryMap(uint64_t iova, size_t mappedBytes,
    struct RiverHFIRegisterValue writes[static RiverHFIRegionRegisterCount])
{
    if (mappedBytes < RiverHFIUCRegionBytes || !iova || (iova & 0x3fff) ||
        iova > UINT32_MAX - (RiverHFIUCRegionBytes - 1)) {
        return false;
    }
    const uint32_t base = (uint32_t)iova;
    writes[0] = (struct RiverHFIRegisterValue){0x000d2064, base};       /* UC_REGION_ADDR */
    writes[1] = (struct RiverHFIRegisterValue){0x000d2068, RiverHFIUCRegionBytes};
    writes[2] = (struct RiverHFIRegisterValue){0x000d2054, base};       /* SCIACMDARG2 */
    writes[3] = (struct RiverHFIRegisterValue){0x000d2050, 1};          /* SCIACMDARG1 */
    writes[4] = (struct RiverHFIRegisterValue){0x000d205c, base + RiverHFIQueueAllocationBytes};
    return true;
}

bool RiverHFIPrepareRegion(void *storage, size_t bytes, uint64_t iova)
{
    if (!storage || bytes != RiverHFIUCRegionBytes || !iova || (iova & 0x3fff) ||
        iova > UINT32_MAX - (RiverHFIUCRegionBytes - 1)) {
        return false;
    }
    memset(storage, 0, bytes);
    if (!RiverHFIInitQueueTable(storage, bytes, iova)) {
        return false;
    }
    word((uint8_t *)storage + RiverHFIQueueAllocationBytes, 0, RiverHFISFRBytes);
    return true;
}
