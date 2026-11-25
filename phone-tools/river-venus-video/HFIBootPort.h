#ifndef RIVER_VENUS_HFI_BOOT_PORT_H
#define RIVER_VENUS_HFI_BOOT_PORT_H

#include "HFIQueueTable.h"

enum RiverHFIBootState {
    RiverHFIBootCold, RiverHFIBootStarting, RiverHFIBootReady, RiverHFIBootQuarantined,
};

struct RiverHFIBootPort {
    /* The native owner must cover VIDC power and clocks, PAS startup,
     * interrupt containment, exclusive MMIO and coherent DMA backing.
     * Register offsets are relative to VIDC at 0x01d00000. */
    bool (*held)(void *context);
    bool (*read)(void *context, uint32_t offset, uint32_t *value);
    bool (*write)(void *context, uint32_t offset, uint32_t value);
    void (*wait)(void *context, unsigned microseconds);
    void *context;
};

struct RiverHFIBoot {
    enum RiverHFIBootState state;
    const struct RiverHFIBootPort *port;
    uint32_t lastControlStatus;
};

/* Program the published, DMA-qualified 3 MiB HFI pool. A fault after
 * initial publication retains the allocation until independent shutdown. */
bool RiverHFIBootStart(struct RiverHFIBoot *boot, const struct RiverHFIBootPort *port,
    uint64_t iova, size_t mappedBytes);

/* Suitable as the transport's doorbell callback after real boot readiness.
 * The caller ensures queue publication and I/O ordering before the write. */
bool RiverHFIBootRing(void *context);

#endif
