#include "watchdog.h"

#include <assert.h>
#include <stdio.h>

struct fixture {
    uint8_t enable;
    uint8_t timing;
    bool attached;
    bool charging;
    unsigned operations;
    unsigned fail;
    unsigned writes;
};

static bool read_reg(void *context, enum river_wdog_register reg, uint8_t *result)
{
    struct fixture *f = context;
    assert(reg == RIVER_WDOG_ENABLE || reg == RIVER_WDOG_TIMING);
    if (++f->operations == f->fail) {
        return false;
    }
    *result = reg == RIVER_WDOG_ENABLE ? f->enable : f->timing;
    return true;
}

static bool write_reg(void *context, enum river_wdog_register reg, uint8_t mask, uint8_t value)
{
    struct fixture *f = context;
    assert(!f->charging && !(value & ~mask));
    assert((reg == RIVER_WDOG_ENABLE && mask == 0xc2) ||
           (reg == RIVER_WDOG_TIMING && mask == 0x8f));
    uint8_t *byte = reg == RIVER_WDOG_ENABLE ? &f->enable : &f->timing;
    *byte = (*byte & ~mask) | value;
    f->writes++;
    return ++f->operations != f->fail;
}

static bool disconnected(void *context)
{
    const struct fixture *f = context;
    return !f->attached && !f->charging;
}

static bool disabled(void *context)
{
    return !((const struct fixture *)context)->charging;
}

static const struct river_wdog_backend io = { read_reg, write_reg, disconnected, disabled };

int main(void)
{
    const struct fixture original = { .enable = 0x10, .timing = 0xff };
    struct fixture f = original;
    struct river_wdog state = {0};
    assert(river_wdog_prepare(&state, &io, &f));
    assert(state.saved && state.configured && !state.fault);
    assert(f.enable == 0x52 && f.timing == 0xf3 && f.writes == 2);
    unsigned prepare_operations = f.operations;
    assert(!river_wdog_prepare(&state, &io, &f));
    f.attached = true;
    assert(river_wdog_restore(&state, &io, &f));
    assert(f.enable == original.enable && f.timing == original.timing && !state.saved);

    for (unsigned fail = 1; fail <= prepare_operations; fail++) {
        state = (struct river_wdog){0};
        f = original;
        f.fail = fail;
        assert(!river_wdog_prepare(&state, &io, &f));
        assert(!state.configured && f.enable == original.enable && f.timing == original.timing);
        assert(!state.saved);
    }

    state = (struct river_wdog){0};
    f = original;
    f.attached = true;
    assert(!river_wdog_prepare(&state, &io, &f) && !f.writes);
    f.attached = false;
    f.enable |= 0x02;
    assert(!river_wdog_prepare(&state, &io, &f) && !f.writes);
    f = original;
    assert(river_wdog_prepare(&state, &io, &f));
    f.charging = true;
    assert(!river_wdog_restore(&state, &io, &f) && state.fault && state.saved && f.writes == 2);
    f.charging = false;
    assert(river_wdog_restore(&state, &io, &f) && !state.saved);
    assert(!river_wdog_prepare(&state, &io, &f) && f.writes == 4);
    puts("River watchdog configuration, readback, rollback and hardware-state guards passed.");
}
