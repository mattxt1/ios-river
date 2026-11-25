#ifndef RIVER_VENUS_HFI_QUEUE_TABLE_H
#define RIVER_VENUS_HFI_QUEUE_TABLE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum {
    RiverHFIQueueCount = 3,
    RiverHFIQueueTableBytes = 192,
    RiverHFIQueueBytes = 1024 * 50 * 16,
    RiverHFIUCRegionBytes = 3 * 1024 * 1024,
    RiverHFISFRBytes = 4096,
    RiverHFIQueueAllocationBytes = RiverHFIUCRegionBytes - 2 * 4096,
};

/* Fill the exact VIDC 3xx v0 table in the host's unpublished allocation.
 * The caller owns zeroing the rings, IOMMU mappings and device visibility.
 * On rejection the allocation is unchanged.
 */
bool RiverHFIInitQueueTable(void *storage, size_t bytes, uint64_t iova);
/* Prepare the whole unpublished region, including three empty rings and
 * the 4 KiB SFR length header. The owner publishes it to DMA after return. */
bool RiverHFIPrepareRegion(void *storage, size_t bytes, uint64_t iova);

struct RiverHFIRegisterValue { uint32_t offset, value; };
enum { RiverHFIRegionRegisterCount = 5 };

/* Plan the five firmware memory-map register writes with QDSS disabled.
 * Uses a contiguous 3 MiB mapping, with the SFR in the first spare page.
 * The native caller must zero the mapping and initialize the SFR buffer.
 */
bool RiverHFIPlanMemoryMap(uint64_t iova, size_t mappedBytes,
    struct RiverHFIRegisterValue writes[static RiverHFIRegionRegisterCount]);

#endif
