#include "HFITransport.h"

#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { QueueWords = RiverHFIQueueBytes / 4 };
struct device {
    uint32_t *memory;
    unsigned notifications, expected_read, expected_write;
    bool owns, notification_ok;
};

static bool owned(void *context)
{
    return ((struct device *)context)->owns;
}

static bool notify(void *context)
{
    struct device *d = context;
    assert(d->memory[6 + 13] == d->expected_write && d->memory[20 + 12] == d->expected_read);
    d->notifications++;
    return d->notification_ok;
}

int main(void)
{
    struct RiverHFITransport state = {0};
    struct device device = {.memory = calloc(1, RiverHFIQueueAllocationBytes),
                            .owns = true, .notification_ok = true};
    assert(device.memory);
    const uint32_t iova = 0x79000000;
    assert(RiverHFIInitQueueTable(device.memory, RiverHFIQueueAllocationBytes, iova));
    assert(!RiverHFITransportBind(&state, device.memory, 100, iova, owned, notify, &device));
    assert(!RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova + 4,
                                 owned, notify, &device));
    device.memory[20 + 3]--;
    assert(!RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova,
                                 owned, notify, &device));
    device.memory[20 + 3]++;
    assert(RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova,
                                 owned, notify, &device));
    assert(!RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova,
                                 owned, notify, &device));

    static const uint8_t packet[] = {12, 0, 0, 0, 0x23, 0x45, 0x67, 0x89, 0xab, 0xcd, 0xef, 0x10};
    uint32_t *command = device.memory + 6;
    uint32_t *message = device.memory + 20;
    uint32_t *command_data = device.memory + 48;
    uint32_t *message_data = command_data + QueueWords;
    uint8_t received[sizeof(packet)];
    size_t bytes;
    assert(RiverHFITransportSend(&state, packet, 8) == RiverHFITransportInvalid);
    device.owns = false;
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportFault && !command[13]);
    device.owns = true;
    device.expected_write = 3;
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportOK &&
           device.notifications == 1);
    assert(command_data[0] == 12 && command_data[1] == 0x89674523 && command_data[2] == 0x10efcdab);

    state.commandWrite = command[13] = QueueWords - 1;
    command[12] = 1;
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportFull &&
           command[13] == QueueWords - 1 && command[9] == 1);
    command[12] = 4;
    device.expected_write = 2;
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportOK && !command[9]);
    assert(command_data[QueueWords - 1] == 12 && command_data[0] == 0x89674523 &&
           command_data[1] == 0x10efcdab);

    assert(RiverHFITransportReceive(&state, received, sizeof(received), &bytes) == RiverHFITransportEmpty &&
           !bytes && message[8] == 1);
    state.messageRead = message[12] = QueueWords - 1;
    message[13] = 2;
    message_data[QueueWords - 1] = 12;
    message_data[0] = 0x89674523;
    message_data[1] = 0x10efcdab;
    message[9] = 1;
    assert(RiverHFITransportReceive(&state, received, 8, &bytes) == RiverHFITransportInvalid &&
           !bytes && message[12] == QueueWords - 1);
    device.expected_read = 2;
    assert(RiverHFITransportReceive(&state, received, sizeof(received), &bytes) == RiverHFITransportOK &&
           message[12] == 2 && message[8] == 1 && bytes == sizeof(packet) &&
           !memcmp(received, packet, sizeof(received)) && device.notifications == 3);

    device.notification_ok = false;
    device.expected_write = 5;
    command[12] = 0;
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportFault &&
           state.faulted && command[13] == 5 && device.notifications == 4);
    assert(RiverHFITransportSend(&state, packet, sizeof(packet)) == RiverHFITransportFault &&
           command[13] == 5 && device.notifications == 4);
    assert(!RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova,
                                 owned, notify, &device));
    for (unsigned mode = 0; mode < 5; mode++) {
        memset(&state, 0, sizeof(state));
        assert(RiverHFIInitQueueTable(device.memory, RiverHFIQueueAllocationBytes, iova));
        assert(RiverHFITransportBind(&state, device.memory, RiverHFIQueueAllocationBytes, iova,
                                     owned, notify, &device));
        message[13] = mode == 0 ? QueueWords : 3;
        message_data[0] = mode == 1 ? 16 : mode == 2 ? 9 : 12;
        if (mode == 3) {
            message[3] = 1;
        } else if (mode == 4) {
            message[9] = 3;
        }
        assert(RiverHFITransportReceive(&state, received, sizeof(received), &bytes) == RiverHFITransportFault &&
               !message[12] && !bytes && state.faulted);
    }
    free(device.memory);
    puts("HFI transport wrap, full and empty handshakes, malformed frames, and publication fault containment passed.");
}
