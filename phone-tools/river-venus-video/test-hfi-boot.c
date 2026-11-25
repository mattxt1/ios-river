#include "HFIBootPort.h"
#include "HFIPageTable.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

struct fixture {
    unsigned writes, reads, delays, failWrite;
    uint32_t initial, terminal;
    bool held;
};

static bool held(void *context)
{
    return ((struct fixture *)context)->held;
}

static bool read_port(void *context, uint32_t offset, uint32_t *value)
{
    struct fixture *fixture = context;
    assert(offset == 0xd204c);
    unsigned read = fixture->reads++;
    *value = read == 0 ? fixture->initial : read < 3 ? 0 : fixture->terminal;
    return true;
}

static bool write_port(void *context, uint32_t offset, uint32_t value)
{
    struct fixture *fixture = context;
    const unsigned offsets[] = {0xd2064, 0xd2068, 0xd2054, 0xd2050, 0xd205c, 0xd2048, 0xdf018};
    const unsigned values[] = {0x79000000, 0x300000, 0x79000000, 1, 0x792fe000, 1, 0x8000};
    unsigned index = fixture->writes++;
    assert(index < sizeof(offsets) / sizeof(*offsets));
    assert(offsets[index] == offset && values[index] == value);
    return fixture->failWrite != index + 1;
}

static void wait_port(void *context, unsigned microseconds)
{
    struct fixture *fixture = context;
    assert(microseconds == 750);
    fixture->delays++;
}

int main(void)
{
    uint8_t *pool = malloc(RiverHFIUCRegionBytes);
    assert(pool);
    memset(pool, 0x12, RiverHFIUCRegionBytes);
    assert(!RiverHFIPrepareRegion(pool, RiverHFIUCRegionBytes - 1, RIVER_HFI_QUEUE_IOVA));
    assert(pool[0] == 0x12 && pool[RiverHFIUCRegionBytes - 1] == 0x12);
    assert(RiverHFIPrepareRegion(pool, RiverHFIUCRegionBytes, RIVER_HFI_QUEUE_IOVA));
    const uint8_t *sfr = pool + RiverHFIQueueAllocationBytes;
    assert(sfr[0] == 0 && sfr[1] == 16 && !sfr[2] && !sfr[3]);
    for (unsigned offset = RiverHFIQueueTableBytes; offset < RiverHFIUCRegionBytes; offset++) {
        assert(pool[offset] == (offset == RiverHFIQueueAllocationBytes + 1 ? 16 : 0));
    }
    free(pool);

    struct fixture f = {.held = true, .terminal = 1};
    const struct RiverHFIBootPort port = {held, read_port, write_port, wait_port, &f};
    struct RiverHFIBoot boot = {0};
    assert(!RiverHFIBootRing(&boot));
    assert(!RiverHFIBootStart(&boot, &port, 0, RiverHFIUCRegionBytes) && !f.writes && !f.reads);
    f.held = false;
    assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes) && !f.reads);
    f.held = true;
    assert(RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes));
    assert(boot.state == RiverHFIBootReady && boot.lastControlStatus == 1 && f.delays == 2 && f.writes == 6);
    assert(RiverHFIBootRing(&boot));
    f.held = false;
    assert(!RiverHFIBootRing(&boot) && boot.state == RiverHFIBootQuarantined && f.writes == 7);

    for (unsigned fault = 1; fault <= 6; fault++) {
        f = (struct fixture){.held = true, .failWrite = fault};
        boot = (struct RiverHFIBoot){0};
        assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes));
        assert(boot.state == RiverHFIBootQuarantined && f.writes == fault && f.reads == 1);
        assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes) && f.writes == fault);
    }
    f = (struct fixture){.held = true, .initial = 1};
    boot = (struct RiverHFIBoot){0};
    assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes) && !f.writes);

    f = (struct fixture){.held = true};
    assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes));
    assert(boot.state == RiverHFIBootQuarantined && f.delays == 100 && f.reads == 101);
    f = (struct fixture){.held = true, .terminal = 5};
    boot = (struct RiverHFIBoot){0};
    assert(!RiverHFIBootStart(&boot, &port, RIVER_HFI_QUEUE_IOVA, RiverHFIUCRegionBytes));
    assert(boot.state == RiverHFIBootQuarantined && f.delays == 2 && boot.lastControlStatus == 5);
    puts("Venus HFI startup register order, readiness, timeout, doorbell and quarantine passed.");
}
