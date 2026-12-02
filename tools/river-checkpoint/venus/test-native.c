#include <assert.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>

#define RIVER_VENUS_MEMORY_STAGE_XNU_H
#define LCK_MTX_ASSERT_OWNED 1
#define lck_mtx_assert(lock,mode) assert((lock) && (mode) == 1)
static bool adsp = true;
static bool rpm = true;
#define ri_adsp_lock adsp
#define ri_rpm_lock rpm

#define RI_VENUS_STAGE_BASE UINT64_C(0x80000000)
enum { RI_VENUS_STAGE_MDT_BYTES = 6812, RI_VENUS_STAGE_BYTES = 0x500000 };
enum ri_venus_stage_operation { RI_VENUS_STAGE_MDT, RI_VENUS_STAGE_IMAGE, RI_VENUS_STAGE_CLEAR };
struct ri_venus_stage_owner {
    bool (*access_held)(void *, enum ri_venus_stage_operation);
    void *context;
};

static unsigned calls, stages, acquired, confirmed, released;
static unsigned fail_call, exhaust, fail_stage;
static const uint8_t boot_mdt[RI_VENUS_STAGE_MDT_BYTES];
static const uint8_t boot_segment2[928492] = {2};
static const uint8_t boot_segment3[29456] = {3};
static const uint8_t boot_segment4[32] = {4};
static bool drop_segment;
typedef int DTEntry;
#define kSuccess 0
#define Z_WAITOK 1
#define Z_ZERO 2

static int SecureDTLookupEntry(void *ignored, const char *path, DTEntry *root)
{
    assert(!ignored && !strcmp(path, "/"));
    *root = 1;
    return kSuccess;
}

static int SecureDTGetProperty(DTEntry root, const char *name, const void **data, unsigned *bytes)
{
    assert(root == 1);
    if (!strcmp(name, "river-venus-mdt")) {
        *data = boot_mdt;
        *bytes = sizeof(boot_mdt);
    } else if (!strcmp(name, "river-venus-segment-2")) {
        *data = boot_segment2;
        *bytes = sizeof(boot_segment2);
    } else if (!strcmp(name, "river-venus-segment-3")) {
        *data = boot_segment3;
        *bytes = sizeof(boot_segment3);
    } else if (!strcmp(name, "river-venus-segment-4") && !drop_segment) {
        *data = boot_segment4;
        *bytes = sizeof(boot_segment4);
    } else {
        return -1;
    }
    return kSuccess;
}

static void *kalloc_data(size_t size, int flags)
{
    assert(flags == (Z_WAITOK | Z_ZERO));
    return calloc(1, size);
}

static void kfree_data(void *pointer, size_t size)
{
    assert(size == RI_VENUS_STAGE_BYTES);
    free(pointer);
}

static bool ri_venus_stage_file_matches(enum ri_venus_stage_operation op, const void *bytes, size_t size)
{
    return bytes && size == (op == RI_VENUS_STAGE_MDT ? RI_VENUS_STAGE_MDT_BYTES : RI_VENUS_STAGE_BYTES);
}

static bool ri_venus_stage_window(const struct ri_venus_stage_owner *owner,
    enum ri_venus_stage_operation op, const uint8_t *bytes, size_t size)
{
    assert(owner->access_held(owner->context, op));
    if (op == RI_VENUS_STAGE_CLEAR)
        assert(!bytes && !size);
    return ++stages != fail_stage;
}

static int64_t river_scm_call(uint64_t function, unsigned limit, uint64_t arginfo, uint64_t a0,
        uint64_t a1, uint64_t a2, uint64_t *secure, bool *returned)
{
    static const uint64_t ids[] = {0x42000201,0x42000202,0x42000205,0x42000206};
    static const uint64_t info[] = {0x82,3,1,1};
    assert(calls < 4 && function == ids[calls] && arginfo == info[calls]);
    assert(limit == 1024 && a0 == 9);
    assert(a1 == (calls < 2 ? RI_VENUS_STAGE_BASE : 0));
    assert(a2 == (calls == 1 ? RI_VENUS_STAGE_BYTES : 0));
    ++calls;
    *secure = 0;
    *returned = calls != exhaust;
    return calls == exhaust || calls == fail_call ? -1 : 0;
}

#include "river_venus_pas_native.h"

static bool acquire(void *context) { assert(context); ++acquired; return true; }
static bool stage(void *context, enum ri_venus_stage_operation op)
{ return context && op <= RI_VENUS_STAGE_CLEAR; }
static bool held(void *context, enum v9_action action)
{ return context && action >= V9_INIT_IMAGE && action <= V9_SHUTDOWN; }
static bool confirm(void *context) { assert(context); ++confirmed; return true; }
static bool release(void *context) { assert(context); ++released; return true; }

int main(void)
{
    struct ri_venus_pas_resources owner = {acquire, held, confirm, release, {stage, &owner}, &owner};
    static const uint8_t mdt[RI_VENUS_STAGE_MDT_BYTES], image[RI_VENUS_STAGE_BYTES];
    struct ri_venus_pas_inputs inputs = {0};
    assert(ri_venus_pas_prepare_inputs(&inputs));
    assert(inputs.mdt == boot_mdt && inputs.image[0] == 2 && inputs.image[0x100000] == 3 &&
        inputs.image[0x4ff000] == 4 && inputs.image[0x4fffff] == 0 && inputs.image[928492] == 0);
    assert(!ri_venus_pas_prepare_inputs(&inputs));
    ri_venus_pas_free_inputs(&inputs);
    assert(!inputs.mdt && !inputs.image);
    drop_segment = true;
    assert(!ri_venus_pas_prepare_inputs(&inputs));
    for (unsigned index = 0; index < 4; ++index) {
        struct ri_venus_pas_record record = {0};
        calls = stages = acquired = confirmed = released = 0;
        fail_call = index == 1 ? 3 : 0;
        exhaust = index == 2 ? 2 : 0;
        fail_stage = index == 3 ? 2 : 0;
        bool ok = ri_venus_pas_run_locked(&record, &owner, mdt, sizeof(mdt), image, sizeof(image));
        assert(acquired == 1 && ok == (index == 0));
        if (index < 2) {
            assert(record.transaction.action == V9_COMPLETE && stages == 3);
            assert(calls == 4 && confirmed == 1 && released == 1 && record.call[3].returned);
            assert(record.call[2].status == (index == 1 ? -1 : 0));
        } else {
            assert(record.transaction.action == V9_QUARANTINE && calls == 2);
            assert(!confirmed && !released && !record.call[3].issued);
            assert(record.call[1].returned == (index == 3));
        }
        assert(!ri_venus_pas_run_locked(&record, &owner, mdt, sizeof(mdt), image, sizeof(image)));
        assert(acquired == 1);
    }
}
