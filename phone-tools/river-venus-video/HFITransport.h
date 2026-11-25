#ifndef RIVER_VENUS_HFI_TRANSPORT_H
#define RIVER_VENUS_HFI_TRANSPORT_H

#include "HFIQueueTable.h"

enum RiverHFITransportResult {
    RiverHFITransportOK, RiverHFITransportEmpty, RiverHFITransportFull,
    RiverHFITransportInvalid, RiverHFITransportFault,
};

struct RiverHFITransport {
    volatile uint32_t *mapped;
    bool (*owns)(void *context);
    bool (*notify)(void *context);
    void *context;
    uint32_t iova, commandWrite, messageRead;
    bool faulted;
};

/* Bind a zero-initialized state before the queue is published to firmware.
 * Caller holds its serialized transport owner and has a qualified
 * noncacheable CPU mapping or hardware-coherent DMA mapping. No cached
 * alias may coexist with noncoherent DMA. Notify issues the real VIDC
 * doorbell, with all queue writes visible before it returns. */
bool RiverHFITransportBind(struct RiverHFITransport *state, volatile void *mapping, size_t mappingBytes,
    uint64_t iova, bool (*owns)(void *), bool (*notify)(void *), void *context);
enum RiverHFITransportResult RiverHFITransportSend(struct RiverHFITransport *state,
    const uint8_t *packet, size_t bytes);
enum RiverHFITransportResult RiverHFITransportReceive(struct RiverHFITransport *state,
    uint8_t *packet, size_t capacity, size_t *bytes);

#endif
