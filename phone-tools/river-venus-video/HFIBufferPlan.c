#include "HFIBufferPlan.h"
#include "NV12Layout.h"

enum { InputBuffer = 1, OutputBuffer = 2, MaxBuffersPerType = 32 };

static uint64_t align_up(uint64_t value, uint32_t alignment)
{
    return (value + alignment - 1) & ~((uint64_t)alignment - 1);
}

bool RiverHFIPlanDecodeBuffers(const struct RiverHFIBufferRequirements *requirements,
    uint32_t width, uint32_t height, uint32_t arenaBytes, struct RiverHFIBufferPlan *plan)
{
    const uint32_t start = RIVER_HFI_QUEUE_IOVA + RiverHFIUCRegionBytes;
    const uint32_t page = RiverHFIDMABackingPageBytes;
    struct RiverVenusNV12Layout layout;
    if (!requirements || !plan || requirements->count > RiverHFIMaxRequirements || !arenaBytes ||
        (arenaBytes & (page - 1)) || arenaBytes > UINT32_C(0xa1000000) - start ||
        !RiverVenusNV12Layout(width, height, &layout)) {
        return false;
    }

    struct RiverHFIBufferPlan candidate = {0};
    uint64_t next = start;
    const uint64_t end = start + (uint64_t)arenaBytes;
    for (unsigned i = 0; i < requirements->count; i++) {
        const struct RiverHFIBufferRequirement req = requirements->buffers[i];
        for (unsigned j = 0; j < i; j++) {
            if (requirements->buffers[j].type == req.type) {
                return false;
            }
        }
        if (!req.size && !req.minimum && !req.actual) {
            continue;
        }
        if (!req.type || !req.size || !req.actual || req.minimum > req.actual || req.held > req.actual ||
            req.actual > MaxBuffersPerType || req.actual > RiverHFIMaxDecodeBuffers - candidate.count ||
            req.contiguous > 1 || (req.alignment && (req.alignment & (req.alignment - 1)))) {
            return false;
        }

        uint32_t size = req.size;
        switch (req.type) {
        case InputBuffer:
            candidate.inputs = req.actual;
            break;
        case OutputBuffer:
            candidate.outputs = req.actual;
            if (size < layout.minimumAllocationBytes) {
                size = layout.minimumAllocationBytes;
            }
            break;
        case RiverHFIPersist:
        case RiverHFIPersist1:
        case RiverHFIScratch:
        case RiverHFIScratch1:
        case RiverHFIScratch2:
            break;
        default:
            /* A nonempty secondary or separate extradata allocation needs
             * the matching HFI registration and completion contract. */
            return false;
        }
        uint32_t alignment = req.alignment > page ? req.alignment : page;
        uint64_t capacity = align_up(size, page);
        for (unsigned j = 0; j < req.actual; j++) {
            next = align_up(next, alignment);
            if (next >= end || capacity > end - next) {
                return false;
            }
            candidate.buffers[candidate.count++] = (struct RiverHFIPlannedBuffer){
                .type = req.type, .buffer = {(uint32_t)next, (uint32_t)capacity, req.type == InputBuffer ? j + 1 : 0},
            };
            next += capacity;
        }
    }
    if (!candidate.inputs || !candidate.outputs) {
        return false;
    }
    candidate.arenaBytes = (uint32_t)(next - start);
    *plan = candidate;
    return true;
}
