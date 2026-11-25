#ifndef RIVER_VENUS_HFI_QUEUE_TABLE_H
#define RIVER_VENUS_HFI_QUEUE_TABLE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
    RiverHFIQueueCount = 3,
    RiverHFIQueueTableBytes = 192,
    RiverHFIQueueBytes = 1024 * 50 * 16,
    RiverHFIQueueAllocationBytes = 3 * 1024 * 1024 - 2 * 4096,
};

/* Fill the exact VIDC 3xx v0 table in the host's unpublished allocation.
 * The caller owns zeroing the rings, IOMMU mappings and device visibility.
 * On rejection the allocation is unchanged.
 */
bool RiverHFIInitQueueTable(void *storage, size_t bytes, uint64_t iova);

#endif
