#include "HFIBufferPlan.h"
#include "NV12Layout.h"
#include <assert.h>
#include <stdio.h>

int main(void)
{
    struct RiverHFIBufferRequirements requirements = {.count = 4, .buffers = {
        {.type = 1, .size = 65537, .minimum = 2, .actual = 3},
        {.type = 2, .size = 4096, .minimum = 3, .actual = 4},
        {.type = RiverHFIScratch, .size = 4097, .actual = 2, .alignment = 1048576},
        {.type = RiverHFIPersist, .size = 32, .actual = 1},
    }};
    struct RiverVenusNV12Layout layout;
    assert(RiverVenusNV12Layout(1920, 1080, &layout));
    struct RiverHFIBufferPlan plan = {0};
    assert(RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, 24 * 1024 * 1024, &plan));
    assert(plan.count == 10 && plan.inputs == 3 && plan.outputs == 4 && plan.arenaBytes);
    uint32_t end = RIVER_HFI_QUEUE_IOVA + RiverHFIUCRegionBytes;
    for (unsigned i = 0; i < plan.count; i++) {
        const struct RiverHFIPlannedBuffer row = plan.buffers[i];
        assert(row.buffer.iova >= end && row.buffer.iova % 16384 == 0);
        assert(row.buffer.capacity % 16384 == 0);
        if (row.type == 1) {
            assert(row.buffer.tag == i + 1 && row.buffer.capacity == 81920);
        } else if (row.type == 2) {
            assert(row.buffer.capacity >= layout.minimumAllocationBytes && row.buffer.tag == 0);
        } else if (row.type == RiverHFIScratch) {
            assert(row.buffer.iova % 1048576 == 0 && row.buffer.tag == 0);
        }
        end = row.buffer.iova + row.buffer.capacity;
    }
    assert(plan.arenaBytes == end - (RIVER_HFI_QUEUE_IOVA + RiverHFIUCRegionBytes));
    assert(!RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, plan.arenaBytes - 16384, &plan));
    assert(plan.count == 10);
    requirements.buffers[2].type = 2;
    assert(!RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, plan.arenaBytes, &plan));
    requirements.buffers[2].type = 0x01000003;
    assert(!RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, plan.arenaBytes, &plan));
    requirements.buffers[2] = (struct RiverHFIBufferRequirement){.type = 0x01000003};
    assert(RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, plan.arenaBytes, &plan) && plan.count == 8);
    requirements.buffers[0].size = UINT32_MAX;
    assert(!RiverHFIPlanDecodeBuffers(&requirements, 1920, 1080, plan.arenaBytes, &plan));
    puts("Venus decoder buffer reservations match negotiated sizes, alignments, and capacity.");
}
