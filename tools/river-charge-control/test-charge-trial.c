#include "charge-trial.h"

#include <assert.h>
#include <stdio.h>

struct fixture {
    uint8_t registers[256];
    uint64_t time;
    bool cutoff, sourceLost, temperatureFault, stale, stopFails, discharging;
    unsigned writes;
};

static bool readRegister(void *context, enum river_chgr_reg reg, uint8_t *value)
{
    *value = ((struct fixture *)context)->registers[reg];
    return true;
}

static bool writeRegister(void *context, enum river_chgr_reg reg, uint8_t mask, uint8_t value)
{
    struct fixture *f = context;
    f->writes++;
    if (reg == RIVER_CHGR_ENABLE) {
        if (!value && f->stopFails) {
            return false;
        }
        f->registers[RIVER_CHGR_STATUS] = value ? 3 : 7;
    }
    f->registers[reg] = (f->registers[reg] & ~mask) | value;
    return true;
}

static bool current(void *context, const struct river_charge_permit *permit)
{ return ((struct fixture *)context)->time < permit->expires_ms; }

static bool cutoff(void *context, const struct river_charge_permit *permit)
{ return ((struct fixture *)context)->cutoff && current(context, permit); }

static uint64_t now(void *context) { return ((struct fixture *)context)->time; }

static void wait(void *context, unsigned duration) { ((struct fixture *)context)->time += duration; }

static bool sample(void *context, struct river_charge_trial_reading *r)
{
    struct fixture *f = context;
    *r = (struct river_charge_trial_reading){.source_generation = f->sourceLost ? 2 : 1,
        .measured_ms = f->stale ? 0 : f->time, .pack_current_ua = f->discharging ? -15000 : 70000,
        .command = f->registers[RIVER_CHGR_ENABLE], .state = f->registers[RIVER_CHGR_STATUS],
        .temperature_status = f->temperatureFault ? 8 : 0};
    return true;
}

int main(void)
{
    const struct river_charge_trial_io io = {{readRegister, writeRegister, current, cutoff}, now, sample, wait};
    const struct fixture baseline = {.registers = {[RIVER_CHGR_STATUS] = 7, [RIVER_CHGR_FCC] = 33,
        [RIVER_CHGR_FV] = 75}, .time = 1050, .cutoff = true};
    const struct river_charge_permit permit = {1, 1, 2000, {300000, 4200000}};
    struct fixture f = baseline;
    struct river_charge_trial_report result = river_charge_run_trial(&io, &f, &permit);
    assert(result.command_accepted && result.stop_verified && result.limits_restored);
    assert(result.completed_samples == 6 && result.charging_samples == 6 && result.positive_samples == 6);
    assert(result.peak_current_ua == 70000 && f.time == 1800 && f.writes == 6);

    f = baseline;
    f.cutoff = false;
    result = river_charge_run_trial(&io, &f, &permit);
    assert(!result.command_accepted && !f.writes);
    f = baseline;
    f.registers[RIVER_CHGR_ENABLE] = 1;
    result = river_charge_run_trial(&io, &f, &permit);
    assert(!result.command_accepted && !f.writes);

    for (unsigned invalid = 0; invalid < 3; invalid++) {
        f = baseline;
        f.sourceLost = invalid == 0;
        f.temperatureFault = invalid == 1;
        f.stale = invalid == 2;
        result = river_charge_run_trial(&io, &f, &permit);
        assert(result.command_accepted && !result.positive_samples && result.stop_verified && result.limits_restored);
        assert(f.time == 1175);
    }
    f = baseline;
    f.discharging = true;
    result = river_charge_run_trial(&io, &f, &permit);
    assert(result.charging_samples == 6 && !result.positive_samples && result.stop_verified);
    f = baseline;
    f.stopFails = true;
    result = river_charge_run_trial(&io, &f, &permit);
    assert(result.command_accepted && !result.stop_verified && !result.limits_restored);
    puts("River supervised charge trial measures current and handles expiry, unplug, thermal and stop failures.");
}
