#include "charger-pmic.h"

#include <assert.h>
#include <stdio.h>

struct fixture {
    uint8_t registers[256];
    bool fresh;
    bool cutoff;
    bool lose_cutoff_after_enable;
    unsigned failed_write;
    unsigned writes;
    unsigned enables;
};

static bool read_reg(void *context, enum river_chgr_reg reg, uint8_t *value)
{
    struct fixture *f = context;
    assert(reg == RIVER_CHGR_STATUS || reg == RIVER_CHGR_ENABLE || reg == RIVER_CHGR_FCC || reg == RIVER_CHGR_FV);
    *value = f->registers[reg];
    return true;
}

static bool write_reg(void *context, enum river_chgr_reg reg, uint8_t mask, uint8_t value)
{
    struct fixture *f = context;
    if (reg == RIVER_CHGR_ENABLE) {
        assert(mask == 1 && value <= 1);
        if (value) {
            assert(f->cutoff && f->fresh);
            f->enables++;
            if (f->lose_cutoff_after_enable) {
                f->cutoff = false;
            }
        }
        f->registers[RIVER_CHGR_STATUS] = value ? 3 : 7;
    } else {
        assert((reg == RIVER_CHGR_FCC || reg == RIVER_CHGR_FV) && mask == 0xff);
        assert(!(f->registers[RIVER_CHGR_ENABLE] & 1) && f->registers[RIVER_CHGR_STATUS] == 7);
    }
    f->registers[reg] = (f->registers[reg] & ~mask) | value;
    return ++f->writes != f->failed_write;
}

static bool fresh(void *context, const struct river_charge_permit *permit)
{ return ((struct fixture *)context)->fresh && permit->sample_id != 0; }

static bool cutoff(void *context, const struct river_charge_permit *permit)
{ return ((struct fixture *)context)->cutoff && permit->expires_ms != 0; }

int main(void)
{
    const struct river_chgr_io io = {read_reg, write_reg, fresh, cutoff};
    const struct river_charge_permit permit = {.sample_id = 1, .expires_ms = 200, .limits = {300000, 4200000}};
    const struct fixture original = {.registers = {[RIVER_CHGR_STATUS] = 7, [RIVER_CHGR_ENABLE] = 0x80,
        [RIVER_CHGR_FCC] = 34, [RIVER_CHGR_FV] = 77}, .fresh = true};
    struct fixture f = original;
    struct river_chgr_limits_state state = {0};
    assert(river_chgr_prepare_limits(&state, &io, &f, &permit));
    assert(f.registers[RIVER_CHGR_FCC] == 6 && f.registers[RIVER_CHGR_FV] == 60 && f.writes == 2);
    assert(!river_chgr_enable(&io, &f, &permit) && f.writes == 2);
    f.cutoff = true;
    assert(river_chgr_enable(&io, &f, &permit) && f.enables == 1);
    assert(f.registers[RIVER_CHGR_ENABLE] == 0x81 && f.registers[RIVER_CHGR_STATUS] == 3);
    assert(!river_chgr_restore_limits(&state, &io, &f) && f.writes == 3);
    assert(river_chgr_disable(&io, &f) && river_chgr_restore_limits(&state, &io, &f));
    assert(f.registers[RIVER_CHGR_ENABLE] == 0x80 && f.registers[RIVER_CHGR_FCC] == 34 &&
           f.registers[RIVER_CHGR_FV] == 77 && f.registers[RIVER_CHGR_STATUS] == 7 && !state.saved);

    for (unsigned failure = 1; failure <= 2; failure++) {
        state = (struct river_chgr_limits_state){0};
        f = original;
        f.failed_write = failure;
        assert(!river_chgr_prepare_limits(&state, &io, &f, &permit));
        assert(!state.saved && f.registers[RIVER_CHGR_FCC] == 34 && f.registers[RIVER_CHGR_FV] == 77);
    }
    f = original;
    assert(river_chgr_prepare_limits(&state, &io, &f, &permit));
    f.cutoff = true;
    f.lose_cutoff_after_enable = true;
    assert(!river_chgr_enable(&io, &f, &permit) && f.enables == 1 && f.registers[RIVER_CHGR_ENABLE] == 0x80);
    assert(river_chgr_restore_limits(&state, &io, &f));

    for (unsigned current = 1; current <= 60; current++) {
        for (unsigned voltage = 0; voltage <= 80; voltage++) {
            struct river_charge_limits limits = {current * 50000, 3600000 + voltage * 10000};
            uint8_t fcc, fv;
            assert(river_chgr_limit_codes(limits, &fcc, &fv) && fcc == current && fv == voltage);
        }
    }
    puts("River PMI632 limit encoding, write readback, cutoff loss and rollback tests passed.");
}
