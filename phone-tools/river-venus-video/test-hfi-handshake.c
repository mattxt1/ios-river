#include "HFIHandshake.h"
#include "HFIPageTable.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct fixture { bool owned; unsigned doorbells; };

static bool held(void *context)
{
    return ((struct fixture *)context)->owned;
}

static bool notify(void *context)
{
    ((struct fixture *)context)->doorbells++;
    return true;
}

static void queue_reply(uint32_t *memory, const uint32_t *words, size_t count)
{
    uint32_t *message = memory + 20;
    uint32_t *data = memory + 48 + RiverHFIQueueBytes / 4;
    assert(message[13] + count < RiverHFIQueueBytes / 4);
    memcpy(data + message[13], words, count * sizeof(*words));
    message[13] += (uint32_t)count;
}

int main(void)
{
    uint32_t *memory = calloc(1, RiverHFIUCRegionBytes);
    assert(memory);
    struct fixture fixture = {.owned = true};
    for (unsigned variant = 0; variant < 6; variant++) {
        struct RiverHFITransport transport = {0};
        struct RiverHFIHandshake state = {0};
        assert(RiverHFIPrepareRegion(memory, RiverHFIUCRegionBytes, RIVER_HFI_QUEUE_IOVA));
        assert(RiverHFITransportBind(&transport, memory, RiverHFIUCRegionBytes,
            RIVER_HFI_QUEUE_IOVA, held, notify, &fixture));
        fixture.doorbells = 0;
        assert(RiverHFIHandshakeStep(&state, &transport, 100) == RiverHFIHandshakeWaitInit);
        assert(memory[48] == 12 && memory[49] == 0x10001 && memory[19] == 3);
        assert(RiverHFIHandshakeStep(&state, &transport, 101) == RiverHFIHandshakeWaitInit);
        const uint32_t idle[] = {8, 0x20008};
        queue_reply(memory, idle, 2);
        assert(RiverHFIHandshakeStep(&state, &transport, 102) == RiverHFIHandshakeWaitInit);
        if (variant == 1) {
            assert(RiverHFIHandshakeStep(&state, &transport, 1100) == RiverHFIHandshakeQuarantined);
        } else if (variant == 2) {
            assert(RiverHFIHandshakeStep(&state, &transport, 101) == RiverHFIHandshakeQuarantined);
        } else if (variant == 3) {
            fixture.owned = false;
            assert(RiverHFIHandshakeStep(&state, &transport, 103) == RiverHFIHandshakeQuarantined);
            fixture.owned = true;
        } else {
            const uint32_t init[] = {20, variant == 4 ? 0x20005 : 0x20001, variant == 5 ? 3 : 0, 1, 1};
            queue_reply(memory, init, 5);
            if (variant) {
                assert(RiverHFIHandshakeStep(&state, &transport, 103) == RiverHFIHandshakeQuarantined);
            } else {
                assert(RiverHFIHandshakeStep(&state, &transport, 103) == RiverHFIHandshakeSendVersion);
                assert(RiverHFIHandshakeStep(&state, &transport, 104) == RiverHFIHandshakeWaitVersion);
                assert(memory[51] == 16 && memory[52] == 0x10006 && memory[19] == 7);
                uint32_t version[36] = {144, 0x2000a, 1, 6};
                memcpy(version + 4, "fixture", 7);
                queue_reply(memory, version, 36);
                assert(RiverHFIHandshakeStep(&state, &transport, 105) == RiverHFIHandshakeReady);
                assert(!memcmp(state.version, "fixture", 7));
            }
        }
        assert(fixture.doorbells == (variant ? 1 : 2));
        unsigned oldWrite = memory[19];
        assert(RiverHFIHandshakeStep(&state, &transport, 9999) ==
            (variant ? RiverHFIHandshakeQuarantined : RiverHFIHandshakeReady));
        assert(memory[19] == oldWrite);
    }
    free(memory);
    puts("Venus HFI keeper and exact init/version round trip pass shared-ring replay.");
}
