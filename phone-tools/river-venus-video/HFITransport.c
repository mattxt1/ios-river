#include "HFITransport.h"
#include "ring_plan.h"

enum {
    QueueWords = RiverHFIQueueBytes / 4,
    QueueHeaderWords = 14, QueueTableHeaderWords = 6,
    QueueStatus = 0, QueueAddress = 1, QueueType = 2, QueueSize = 3,
    RxRequest = 8, TxRequest = 9, ReadIndex = 12, WriteIndex = 13,
    CommandQueue = 0, MessageQueue = 1,
    MinPacket = 8, MaxPacket = 12 * 1024,
};

static void peer_barrier(void)
{
#if defined(__aarch64__)
    __asm__ volatile("dmb osh" ::: "memory");
#else
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
#endif
}

static volatile uint32_t *header(const struct RiverHFITransport *state, unsigned queue)
{
    return state->mapped + QueueTableHeaderWords + queue * QueueHeaderWords;
}

static volatile uint32_t *ring(const struct RiverHFITransport *state, unsigned queue)
{
    return state->mapped + RiverHFIQueueTableBytes / 4 + queue * QueueWords;
}

static bool descriptor(const struct RiverHFITransport *state, unsigned queue)
{
    const volatile uint32_t *h = header(state, queue);
    return h[QueueStatus] == 1 && h[QueueType] == (0x01010000U | queue) && h[QueueSize] == QueueWords &&
        h[QueueAddress] == state->iova + RiverHFIQueueTableBytes + queue * RiverHFIQueueBytes;
}

bool RiverHFITransportBind(struct RiverHFITransport *state, volatile void *mapping, size_t mappingBytes,
    uint64_t iova, bool (*owns)(void *), bool (*notify)(void *), void *context)
{
    if (!state || state->mapped || state->faulted || !mapping || ((uintptr_t)mapping & 3) ||
        mappingBytes < RiverHFIQueueAllocationBytes ||
        !iova || (iova & 4095) || iova > UINT32_MAX - (RiverHFIQueueAllocationBytes - 1) ||
        !owns || !notify || !owns(context)) {
        return false;
    }
    struct RiverHFITransport pending = {.mapped = mapping, .owns = owns, .notify = notify,
                                      .context = context, .iova = (uint32_t)iova};
    peer_barrier();
    const volatile uint32_t *table = pending.mapped;
    if (table[0] || table[1] != RiverHFIQueueTableBytes || table[2] != QueueTableHeaderWords * 4 ||
        table[3] != QueueHeaderWords * 4 || table[4] != RiverHFIQueueCount || table[5] != RiverHFIQueueCount) {
        return false;
    }
    for (unsigned queue = 0; queue < RiverHFIQueueCount; queue++) {
        const volatile uint32_t *h = header(&pending, queue);
        if (!descriptor(&pending, queue) || h[ReadIndex] || h[WriteIndex]) {
            return false;
        }
    }
    *state = pending;
    return true;
}

static uint32_t packet_word(const uint8_t *bytes)
{
    return (uint32_t)bytes[0] | (uint32_t)bytes[1] << 8 | (uint32_t)bytes[2] << 16 |
        (uint32_t)bytes[3] << 24;
}

static void publish_payload(volatile uint32_t *destination, const uint8_t *source, unsigned bytes)
{
    for (unsigned i = 0; i < bytes; i += 4) {
        destination[i / 4] = packet_word(source + i);
    }
}

static void copy_payload(uint8_t *destination, const volatile uint32_t *source, unsigned bytes)
{
    for (unsigned i = 0; i < bytes; i += 4) {
        uint32_t value = source[i / 4];
        for (unsigned byte = 0; byte < 4; byte++) {
            destination[i + byte] = (uint8_t)(value >> (byte * 8));
        }
    }
}

static enum RiverHFITransportResult fault(struct RiverHFITransport *state)
{
    state->faulted = true;
    return RiverHFITransportFault;
}

static bool ready(struct RiverHFITransport *state)
{
    return state && state->mapped && !state->faulted && state->owns(state->context);
}

static enum RiverHFITransportResult notify_if_requested(struct RiverHFITransport *state, uint32_t request)
{
    if (request > 1 || (request == 1 && !state->notify(state->context))) {
        return fault(state);
    }
    return RiverHFITransportOK;
}

enum RiverHFITransportResult RiverHFITransportSend(struct RiverHFITransport *state,
    const uint8_t *packet, size_t bytes)
{
    if (!packet || bytes < MinPacket || bytes > MaxPacket || (bytes & 3) || packet_word(packet) != bytes) {
        return RiverHFITransportInvalid;
    }
    if (!ready(state)) {
        return RiverHFITransportFault;
    }
    peer_barrier();
    volatile uint32_t *h = header(state, CommandQueue);
    uint32_t read = h[ReadIndex];
    if (!descriptor(state, CommandQueue) || h[WriteIndex] != state->commandWrite ||
        read >= QueueWords || h[RxRequest] > 1) {
        return fault(state);
    }
    struct vr_plan plan;
    enum vr_result result = vr_ring_plan(true, QueueWords, RiverHFIQueueBytes, read, state->commandWrite,
        (uint32_t)bytes, bytes, MaxPacket, &plan);
    if (result == VR_NO_SPACE) {
        h[TxRequest] = 1;
        peer_barrier();
        return RiverHFITransportFull;
    }
    if (result != VR_OK) {
        return fault(state);
    }
    h[TxRequest] = 0;
    volatile uint32_t *data = ring(state, CommandQueue);
    publish_payload(data + plan.first_offset / 4, packet, plan.first_bytes);
    publish_payload(data, packet + plan.first_bytes, plan.second_bytes);
    peer_barrier();
    h[WriteIndex] = state->commandWrite = plan.next_index;
    peer_barrier();
    return notify_if_requested(state, h[RxRequest]);
}

enum RiverHFITransportResult RiverHFITransportReceive(struct RiverHFITransport *state,
    uint8_t *packet, size_t capacity, size_t *bytes)
{
    if (!bytes || !packet) {
        return RiverHFITransportInvalid;
    }
    *bytes = 0;
    if (!ready(state)) {
        return RiverHFITransportFault;
    }
    volatile uint32_t *h = header(state, MessageQueue);
    uint32_t written = h[WriteIndex];
    peer_barrier();
    if (!descriptor(state, MessageQueue) || h[ReadIndex] != state->messageRead ||
        written >= QueueWords || h[TxRequest] > 1) {
        return fault(state);
    }
    if (written == state->messageRead) {
        h[RxRequest] = 1;
        peer_barrier();
        written = h[WriteIndex];
        peer_barrier();
        if (written == state->messageRead) {
            return RiverHFITransportEmpty;
        }
    }
    uint32_t offset, available;
    if (vr_ring_peek(QueueWords, RiverHFIQueueBytes, state->messageRead, written,
            &offset, &available) != VR_OK) {
        return fault(state);
    }
    const volatile uint32_t *data = ring(state, MessageQueue);
    uint32_t length = data[offset / 4];
    if (length < MinPacket || length > available) {
        return fault(state);
    }
    struct vr_plan plan;
    enum vr_result planned = vr_ring_plan(false, QueueWords, RiverHFIQueueBytes, state->messageRead,
        written, length, capacity, MaxPacket, &plan);
    if (planned == VR_BAD_BUFFER) {
        return RiverHFITransportInvalid;
    }
    if (planned != VR_OK) {
        return fault(state);
    }
    copy_payload(packet, data + plan.first_offset / 4, plan.first_bytes);
    copy_payload(packet + plan.first_bytes, data, plan.second_bytes);
    if (packet_word(packet) != length) {
        return fault(state);
    }
    peer_barrier();
    h[ReadIndex] = state->messageRead = plan.next_index;
    peer_barrier();
    h[RxRequest] = state->messageRead == h[WriteIndex];
    peer_barrier();
    enum RiverHFITransportResult result = notify_if_requested(state, h[TxRequest]);
    if (result == RiverHFITransportOK) {
        *bytes = length;
    }
    return result;
}
