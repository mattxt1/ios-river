#include "HFIQueueTable.h"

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
