#include "HFIDecode.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    uint8_t packet[RiverHFIMaxDecodeCommandBytes];
    assert(RiverHFIDecodeControl(packet, sizeof(packet), 9, RiverHFIBeginSession) == 20);
    const uint32_t init[] = {20, 0x10007, 9, 2, 2};
    assert(!memcmp(packet, init, sizeof(init)));
    assert(RiverHFIDecodeControl(packet, sizeof(packet), 9, RiverHFIStartSession) == 12);
    const uint32_t start[] = {12, 0x211002, 9};
    assert(!memcmp(packet, start, sizeof(start)));
    assert(!RiverHFIDecodeControl(packet, 11, 9, RiverHFIStartSession));
    assert(!RiverHFIDecodeControl(packet, sizeof(packet), 0, RiverHFIStartSession));

    assert(RiverHFIDecodeSetFormat(packet, sizeof(packet), 9, RiverHFIInputFrameSize, 320, 180) == 32);
    const uint32_t frame_size[] = {32, 0x11001, 9, 1, 0x1001, 1, 320, 180};
    assert(!memcmp(packet, frame_size, sizeof(frame_size)));
    assert(!RiverHFIDecodeSetFormat(packet, sizeof(packet), 9, RiverHFIOutputFrameSize, 321, 180));
    assert(RiverHFIDecodeSetFormat(packet, sizeof(packet), 9, RiverHFIOutputNV12, 0, 0) == 28);
    const uint32_t nv12[] = {28, 0x11001, 9, 1, 0x1003, 2, 2};
    assert(!memcmp(packet, nv12, sizeof(nv12)));
    assert(RiverHFIDecodeSetFormat(packet, sizeof(packet), 9, RiverHFIInputAnnexB, 0, 0) == 24);
    const uint32_t annex_b[] = {24, 0x11001, 9, 1, 0x100b, 1};
    assert(!memcmp(packet, annex_b, sizeof(annex_b)));
    assert(RiverHFIRequestRequirements(packet, sizeof(packet), 9) == 20);
    const uint32_t request[] = {20, 0x211009, 9, 1, 0x202001};
    assert(!memcmp(packet, request, sizeof(request)));
    uint32_t requirements_packet[] = {84, 0x221009, 9, 1, 0x202001,
        1, 4096, 4096, 0, 3, 4, 1, 4096, 2, 131072, 131072, 0, 4, 8, 1, 4096};
    struct RiverHFIBufferRequirements requirements;
    assert(RiverHFIReadRequirements((uint8_t *)requirements_packet, sizeof(requirements_packet), 9, &requirements));
    assert(requirements.count == 2 && requirements.buffers[1].actual == 8 && requirements.buffers[1].alignment == 4096);
    assert(!RiverHFIReadRequirements((uint8_t *)requirements_packet, sizeof(requirements_packet) - 1, 9, &requirements));
    requirements_packet[13] = 1;
    assert(!RiverHFIReadRequirements((uint8_t *)requirements_packet, sizeof(requirements_packet), 9, &requirements));
    requirements_packet[13] = 2;
    requirements_packet[17] = 9;
    assert(!RiverHFIReadRequirements((uint8_t *)requirements_packet, sizeof(requirements_packet), 9, &requirements));

    const struct RiverHFIDecodeBuffer input = {0x79300000, 4096, 5};
    uint64_t stamp = UINT64_C(0x123456789);
    assert(RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 400, stamp, false) == 60);
    const uint32_t etb[] = {60, 0x211004, 9, 1, 0x23456789, 16, 0, 0, 0, 4096, 400, 5, input.iova, 0, 0};
    assert(!memcmp(packet, etb, sizeof(etb)));
    assert(!RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 4097, stamp, false));
    assert(!RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 0, stamp, false));
    assert(RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 0, stamp, true) == 60);
    assert(packet[20] == 1 && !packet[40]);

    const struct RiverHFIDecodeBuffer output = {0x79301000, 0x20000, 0};
    assert(RiverHFIQueueVideoOutput(packet, sizeof(packet), 9, output) == 44);
    const uint32_t ftb[] = {44, 0x211005, 9, 0, 0, output.capacity, 0, 0, output.iova, 0, 0};
    assert(!memcmp(packet, ftb, sizeof(ftb)));
    struct RiverHFIDecodeBuffer misplaced = {RIVER_HFI_QUEUE_IOVA, 0x20000, 0};
    assert(!RiverHFIQueueVideoOutput(packet, sizeof(packet), 9, misplaced));
    misplaced.iova = 0xa0fff000;
    assert(!RiverHFIQueueVideoOutput(packet, sizeof(packet), 9, misplaced));

    uint32_t done[25] = {100, 0x221008, 9, 0, 0, 0, 1, 0x23456789, 0, 0, 0, 0,
        output.capacity, 86400, 32, 320, 180, 0, 0, input.tag, 0, 0, 0, output.iova, 0};
    struct RiverHFICompletedFrame frame = {0};
    assert(RiverHFIReadVideoOutput((uint8_t *)done, sizeof(done), 9, output, &frame));
    assert(frame.timestampUS == stamp && frame.width == 320 && frame.height == 180 && frame.offset == 32 &&
           frame.payloadBytes == 86400 && !frame.error);
    for (size_t bytes = 0; bytes < sizeof(done); bytes++) {
        assert(!RiverHFIReadVideoOutput((uint8_t *)done, bytes, 9, output, &frame));
    }
    assert(!RiverHFIReadVideoOutput((uint8_t *)done, sizeof(done), 8, output, &frame));
    done[23] = input.iova;
    assert(!RiverHFIReadVideoOutput((uint8_t *)done, sizeof(done), 9, output, &frame));
    done[23] = output.iova;
    done[13] = output.capacity;
    assert(!RiverHFIReadVideoOutput((uint8_t *)done, sizeof(done), 9, output, &frame));
    done[13] = 0;
    done[8] = 1;
    assert(RiverHFIReadVideoOutput((uint8_t *)done, sizeof(done), 9, output, &frame) && !frame.payloadBytes);
    puts("River HFI decoder commands, submitted bounds and completion ownership tests passed.");
}
