#include "charge-veto.h"

#include <assert.h>
#include <stdio.h>

struct fake {
    uint64_t time;
    uint32_t voltage_uv;
    uint8_t command, state, fcc, fv;
    uint16_t hot;
    bool source, no_current, missing_trip, failed_start, failed_stop;
    bool fail_live_read, fail_live_guard;
    unsigned starts, stops, tightens;
};

static bool read_reg(void *ctx, enum river_chgr_reg reg, uint8_t *value)
{
    struct fake *f = ctx;
    switch (reg) {
    case RIVER_CHGR_ENABLE: *value = f->command; break;
    case RIVER_CHGR_STATUS: *value = f->state; break;
    case RIVER_CHGR_FCC: *value = f->fcc; break;
    case RIVER_CHGR_FV: *value = f->fv; break;
    default: return false;
    }
    return true;
}

static bool write_reg(void *ctx, enum river_chgr_reg reg, uint8_t mask, uint8_t value)
{
    struct fake *f = ctx;
    if (reg == RIVER_CHGR_ENABLE) {
        assert(mask == 1 && !value);
        f->stops++;
        if (f->failed_stop) {
            return false;
        }
        f->command = 0;
        f->state = 7;
    } else {
        assert(mask == 0xff && !f->command);
        if (reg == RIVER_CHGR_FCC) {
            f->fcc = value;
        } else {
            assert(reg == RIVER_CHGR_FV);
            f->fv = value;
        }
    }
    return true;
}

static bool observe(void *ctx, struct river_veto_reading *out)
{
    struct fake *f = ctx;
    if (f->command && f->fail_live_read) {
        return false;
    }
    *out = (struct river_veto_reading){
        .thermal = {.hot = f->hot, .cold = RiverJeitaColdInherited, .charge_state = f->state,
                    .status = f->hot == RiverJeitaHotTest && !f->missing_trip ? RiverJeitaHardHot : 0},
        .current_ua = f->command && f->state == 3 && !f->no_current ? 87000 : -19000,
        .voltage_uv = f->voltage_uv, .command = f->command, .raw_state = f->state | 0x40, .raw_error = 8,
        .source_confirmed = f->source && !(f->command && f->fail_live_guard),
    };
    return true;
}

static bool start(void *ctx, uint64_t limit)
{
    struct fake *f = ctx;
    assert(limit == f->time + 4000 && f->fcc == 2 && f->fv == 50);
    f->starts++;
    f->command = 1;
    f->state = 3;
    return !f->failed_start;
}

static bool tighten(void *ctx, uint64_t limit)
{
    struct fake *f = ctx;
    assert(f->time < limit && f->command && f->state == 3 && f->hot == RiverJeitaHotInherited);
    f->tightens++;
    f->hot = RiverJeitaHotTest;
    if (!f->missing_trip) {
        f->state = 0;
    }
    return true;
}

static bool restore(void *ctx)
{
    struct fake *f = ctx;
    assert(!f->command && f->state == 7);
    f->hot = RiverJeitaHotInherited;
    return true;
}

static bool sample_current(void *ctx, const struct river_charge_permit *permit)
{
    struct fake *f = ctx;
    return f->source && !f->command && permit->limits.current_ua == 100000 &&
        permit->limits.voltage_uv == RiverVetoFloatUV;
}

static uint64_t time_now(void *ctx) { return ((struct fake *)ctx)->time; }
static void wait_ms(void *ctx, unsigned ms) { ((struct fake *)ctx)->time += ms; }

static struct fake reset(void)
{
    return (struct fake){.voltage_uv = 3968000, .hot = RiverJeitaHotInherited,
        .state = 7, .source = true, .fcc = 9, .fv = 73};
}

int main(void)
{
    const struct river_veto_io io = {
        .registers = {.read = read_reg, .write = write_reg, .sample_current = sample_current},
        .read = observe, .start = start, .tighten_hot = tighten, .restore_hot = restore,
        .now_ms = time_now, .wait_ms = wait_ms,
    };
    struct fake f = reset();
    struct river_veto_result r = river_charge_qualify_veto(&io, &f);
    assert(r.attempted && r.enabled && r.positive_current_seen && r.threshold_changed && r.autonomous_veto_seen);
    assert(r.charging_current_ua == 87000 && r.hot_current_ua == -19000);
    assert(r.polls == 1 && r.valid_polls == 1 && r.poll_outcome == RiverVetoCurrentSeen);
    assert(r.last.command == 1 && r.last.raw_state == 0x43 && r.last.raw_error == 8 && r.last.current_ua == 87000);
    assert(r.initial_voltage_uv == 3968000 && r.initial_current_ua == -19000);
    assert(r.stopped && r.thermal_restored && r.limits_restored && f.stops == 1 && f.fcc == 9 && f.fv == 73);
    f = reset();
    f.voltage_uv = RiverVetoMaxPackUV;
    r = river_charge_qualify_veto(&io, &f);
    assert(!r.attempted && !f.starts && !f.stops && r.initial_voltage_uv == RiverVetoMaxPackUV);
    f = reset();
    f.source = false;
    r = river_charge_qualify_veto(&io, &f);
    assert(!r.attempted && !f.starts && !f.stops);
    f = reset();
    f.no_current = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(r.enabled && !r.positive_current_seen && !f.tightens && r.stopped && r.limits_restored);
    assert(r.polls == 22 && r.valid_polls == 22 && r.poll_outcome == RiverVetoNoCurrent && r.last.current_ua < 0);
    f = reset();
    f.fail_live_read = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(r.enabled && r.stopped && !r.threshold_changed);
    assert(r.polls == 1 && !r.valid_polls && r.poll_outcome == RiverVetoReadFailed);
    f = reset();
    f.fail_live_guard = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(r.enabled && r.stopped && !r.threshold_changed);
    assert(r.polls == 1 && r.valid_polls == 1 && r.poll_outcome == RiverVetoGuardFailed);
    f = reset();
    f.missing_trip = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(r.threshold_changed && !r.autonomous_veto_seen && r.stopped && r.thermal_restored);
    f = reset();
    f.failed_start = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(!r.enabled && r.stopped && f.stops == 1 && r.limits_restored);
    f = reset();
    f.failed_stop = true;
    r = river_charge_qualify_veto(&io, &f);
    assert(!r.stopped && !r.thermal_restored && !r.limits_restored && f.stops == 1);
    puts("Supervised charge sequencing, real current gate, autonomous veto check, and stop/restore fixtures passed.");
}
