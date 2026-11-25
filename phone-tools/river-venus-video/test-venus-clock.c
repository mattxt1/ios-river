#include "VenusClock.h"

#include <assert.h>
#include <stdio.h>

struct fixture {
    uint32_t registers[5];
    bool owned, complete;
    unsigned writes, waits, failWrite;
};

static bool ready(void *context) { return ((struct fixture *)context)->owned; }

static bool readRegister(void *context, enum RiverVenusClockRegister reg, uint32_t *value)
{
    struct fixture *f = context;
    unsigned index = (reg - RiverVenusClockCommand) / 4;
    assert(index < 5 && !(reg % 4));
    *value = f->registers[index];
    return true;
}

static enum RiverVenusWrite writeRegister(void *context, enum RiverVenusClockRegister reg,
    uint32_t mask, uint32_t value)
{
    struct fixture *f = context;
    unsigned index = (reg - RiverVenusClockCommand) / 4;
    assert(f->owned && index < 5 && !(reg % 4) && !(value & ~mask));
    f->registers[index] = (f->registers[index] & ~mask) | value;
    return ++f->writes == f->failWrite ? RiverVenusWriteUnknown : RiverVenusWriteConfirmed;
}

static void waitUS(void *context, unsigned delay)
{
    struct fixture *f = context;
    assert(delay == 1);
    f->waits++;
    if (f->complete) {
        f->registers[0] &= ~1U;
    }
}

int main(void)
{
    const struct RiverVenusClockIO io = {ready, readRegister, writeRegister, waitUS};
    const struct fixture baseline = {.registers = {0x80000000, 0x80000300, 9, 19, 31},
        .owned = true, .complete = true};
    struct fixture f = baseline;
    struct RiverVenusClockState state = {0};
    assert(RiverVenusClockConfigure(&state, &io, &f) && state.phase == RiverVenusDomainOwned);
    assert(f.writes == 5 && f.waits == 1 && f.registers[1] == 0x80000406 && f.registers[2] == 0 &&
           f.registers[3] == 0 && f.registers[4] == RiverVenusClockDMask);
    assert(!RiverVenusClockConfigure(&state, &io, &f) && f.writes == 5);
    assert(RiverVenusClockRestore(&state, &io, &f) && state.phase == RiverVenusDomainIdle && f.writes == 10);
    for (unsigned i = 0; i < 5; i++) {
        assert(f.registers[i] == baseline.registers[i]);
    }

    for (unsigned failed = 1; failed <= 5; failed++) {
        state = (struct RiverVenusClockState){0};
        f = baseline;
        f.failWrite = failed;
        assert(!RiverVenusClockConfigure(&state, &io, &f) && state.phase == RiverVenusDomainQuarantined);
        if (failed == 5) {
            assert(!RiverVenusClockRestore(&state, &io, &f));
        } else {
            assert(RiverVenusClockRestore(&state, &io, &f));
        }
    }
    state = (struct RiverVenusClockState){0};
    f = baseline;
    f.complete = false;
    assert(!RiverVenusClockConfigure(&state, &io, &f) && f.waits == 500 && f.writes == 5);
    assert(!RiverVenusClockRestore(&state, &io, &f) && f.writes == 5);
    state = (struct RiverVenusClockState){0};
    f = baseline;
    f.owned = false;
    assert(!RiverVenusClockConfigure(&state, &io, &f) && !f.writes);
    puts("River Venus RCG masked writes, bounded update and rollback tests passed.");
}
