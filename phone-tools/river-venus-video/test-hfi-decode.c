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
    uint32_t init_done[] = {24, 0x20006, 9, 2, 1, 0xffff};
    uint32_t error = 99;
    assert(RiverHFIReadControlDone((uint8_t *)init_done, sizeof(init_done), 9, RiverHFIBeginSession, &error));
    assert(error == 2);
    init_done[4] = 2;
    assert(!RiverHFIReadControlDone((uint8_t *)init_done, sizeof(init_done), 9, RiverHFIBeginSession, &error));
    assert(error == 2);
    uint32_t decoder_support[] = {0, 0x20006, 9, 0, 5,
        0x100e, 2, 2, /* Codec and domain. */
        0x1007, 2, 1, 64, 4096, 2, 2, 64, 2176, 2,
        0x1004, 2, 1, 2, 2, 128, 4096, 32, 4096, 128, 4096, 16, 4096,
        0x20100b, 2, 1, 0x1000001,
        0x100a, 1};
    decoder_support[0] = sizeof(decoder_support);
    struct RiverHFIDecodeSupport support = {0};
    assert(RiverHFIReadDecodeSupport((uint8_t *)decoder_support, sizeof(decoder_support), 9, 320, 180, &support));
    assert(support.width && support.height && support.nv12 && support.staticOutput && support.annexB);
    for (size_t partial = 0; partial < sizeof(decoder_support); partial++) {
        assert(!RiverHFIReadDecodeSupport((uint8_t *)decoder_support, partial, 9, 320, 180, &support));
    }
    decoder_support[6] = 4;
    assert(RiverHFIReadDecodeSupport((uint8_t *)decoder_support, sizeof(decoder_support), 9, 320, 180, &support));
    assert(!support.width && !support.height && !support.nv12 && !support.staticOutput && !support.annexB);
    decoder_support[6] = 2;
    decoder_support[23] = 256; /* Reported stride constraint excludes 384-byte rows. */
    assert(RiverHFIReadDecodeSupport((uint8_t *)decoder_support, sizeof(decoder_support), 9, 320, 180, &support));
    assert(support.width && support.height && !support.nv12 && support.staticOutput && support.annexB);
    decoder_support[23] = 128;
    decoder_support[22] = UINT32_MAX;
    assert(!RiverHFIReadDecodeSupport((uint8_t *)decoder_support, sizeof(decoder_support), 9, 320, 180, &support));
    decoder_support[22] = 2;
    decoder_support[4]++;
    assert(!RiverHFIReadDecodeSupport((uint8_t *)decoder_support, sizeof(decoder_support), 9, 320, 180, &support));
    const unsigned completionTypes[] = {0x221001, 0x221002, 0x221003, 0x22100a, 0x20007, 0x220004};
    for (unsigned i = 0; i < sizeof(completionTypes) / sizeof(*completionTypes); i++) {
        uint32_t reply[] = {16, completionTypes[i], 9, 0};
        assert(RiverHFIReadControlDone((uint8_t *)reply, sizeof(reply), 9, i + 1, &error) && !error);
        assert(!RiverHFIReadControlDone((uint8_t *)reply, sizeof(reply), 8, i + 1, &error));
        assert(!RiverHFIReadControlDone((uint8_t *)reply, sizeof(reply) - 1, 9, i + 1, &error));
        assert(!RiverHFIReadControlDone((uint8_t *)reply, sizeof(reply), 9, RiverHFIBeginSession, &error));
    }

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
    const struct RiverHFIDecodeBuffer scratch = {0x79400000, 8192, 0};
    struct RiverHFIBufferRequirement scratch_req = {.type = RiverHFIScratch1, .size = 4097, .actual = 2,
                                                      .minimum = 1, .alignment = 4096};
    const uint32_t set_scratch[] = {36, 0x11002, 9, RiverHFIScratch1, 8192, 0, 8192, 1, 0x79400000};
    assert(RiverHFISetInternalBuffer(packet, sizeof(packet), 9, &scratch_req, scratch, false) == 36);
    assert(!memcmp(packet, set_scratch, sizeof(set_scratch)));
    const uint32_t rel_scratch[] = {36, 0x21100b, 9, RiverHFIScratch1, 8192, 0, 1, 1, 0x79400000};
    assert(RiverHFISetInternalBuffer(packet, sizeof(packet), 9, &scratch_req, scratch, true) == 36);
    assert(!memcmp(packet, rel_scratch, sizeof(rel_scratch)));
    scratch_req.alignment = 0x800000;
    assert(!RiverHFISetInternalBuffer(packet, sizeof(packet), 9, &scratch_req, scratch, false));
    scratch_req.alignment = 4096;
    scratch_req.size = 8193;
    assert(!RiverHFISetInternalBuffer(packet, sizeof(packet), 9, &scratch_req, scratch, false));
    scratch_req.size = 8192;
    scratch_req.type = 2;
    assert(!RiverHFISetInternalBuffer(packet, sizeof(packet), 9, &scratch_req, scratch, false));
    uint32_t released[] = {28, 0x22100c, 9, 0, 1, 0x79400000, 0};
    assert(RiverHFIReadBufferRelease((uint8_t *)released, sizeof(released), 9, scratch, &error) && !error);
    released[5] = 0x79401000;
    assert(!RiverHFIReadBufferRelease((uint8_t *)released, sizeof(released), 9, scratch, &error));
    uint64_t stamp = UINT64_C(0x123456789);
    assert(RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 400, stamp, false) == 60);
    const uint32_t etb[] = {60, 0x211004, 9, 1, 0x23456789, 16, 0, 0, 0, 4096, 400, 5, input.iova, 0, 0};
    assert(!memcmp(packet, etb, sizeof(etb)));
    assert(!RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 4097, stamp, false));
    assert(!RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 0, stamp, false));
    assert(RiverHFIQueueCompressedFrame(packet, sizeof(packet), 9, input, 0, stamp, true) == 60);
    assert(packet[20] == 1 && !packet[40]);
    uint32_t returned[] = {36, 0x221007, 9, 0, 20, 380, 5, input.iova, 0};
    assert(RiverHFIReadCompressedDone((uint8_t *)returned, sizeof(returned), 9, input, 400, &error) && !error);
    returned[3] = 15;
    assert(RiverHFIReadCompressedDone((uint8_t *)returned, sizeof(returned), 9, input, 400, &error) && error == 15);
    assert(!RiverHFIReadCompressedDone((uint8_t *)returned, sizeof(returned), 9, input, 399, &error));
    returned[6] = 6;
    assert(!RiverHFIReadCompressedDone((uint8_t *)returned, sizeof(returned), 9, input, 400, &error));

    const struct RiverHFIDecodeBuffer output = {0x79301000, 0x20000, 0};
    const struct RiverHFIBufferRequirement capture_req = {.type = 2, .size = 0x1f000, .actual = 7};
    const uint32_t set_output[] = {40, 0x11002, 9, 2, output.capacity, 0, output.capacity, 1, output.iova, 0};
    assert(RiverHFISetStaticOutput(packet, sizeof(packet), 9, &capture_req, output, false) == 40);
    assert(!memcmp(packet, set_output, sizeof(set_output)));
    const uint32_t rel_output[] = {40, 0x21100b, 9, 2, output.capacity, 0, 1, 1, output.iova, 0};
    assert(RiverHFISetStaticOutput(packet, sizeof(packet), 9, &capture_req, output, true) == 40);
    assert(!memcmp(packet, rel_output, sizeof(rel_output)));
    assert(!RiverHFISetStaticOutput(packet, sizeof(packet), 9, &capture_req, input, false));
    const uint32_t minimum[] = {28, 0x11001, 9, 1, 0x20100c, 2, 0x20000};
    assert(RiverHFISetBufferProperty(packet, sizeof(packet), 9, RiverHFIOutputMinimumSize, 0x20000) == 28);
    assert(!memcmp(packet, minimum, sizeof(minimum)));
    assert(!RiverHFISetBufferProperty(packet, sizeof(packet), 9, RiverHFIOutputMinimumSize, 65537));
    const uint32_t count[] = {28, 0x11001, 9, 1, 0x201001, 1, 4};
    assert(RiverHFISetBufferProperty(packet, sizeof(packet), 9, RiverHFIInputCount, 4) == 28);
    assert(!memcmp(packet, count, sizeof(count)));
    assert(!RiverHFISetBufferProperty(packet, sizeof(packet), 9, RiverHFIOutputCount, 33));
    const uint32_t mode[] = {28, 0x11001, 9, 1, 0x201008, 2, 0x1000001};
    assert(RiverHFISetBufferProperty(packet, sizeof(packet), 9, RiverHFIOutputStaticMode, 0) == 28);
    assert(!memcmp(packet, mode, sizeof(mode)));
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
