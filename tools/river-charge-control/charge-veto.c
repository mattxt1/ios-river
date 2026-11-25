#include "charge-veto.h"

enum {
    ChargeWindowMS = 4000,
    PollIntervalMS = 100,
    StartPolls = 22,
    VetoPolls = 15,
    StopPolls = 8,
};

static bool river_veto_in_range(const struct river_veto_reading *sample)
{
    return sample->source_confirmed && sample->voltage_uv >= 3500000 && sample->voltage_uv < RiverVetoMaxPackUV &&
        sample->thermal.cfg == 0 && sample->thermal.cold == RiverJeitaColdInherited;
}

static bool river_veto_charge_active(uint8_t state)
{
    return state >= 1 && state <= 4;
}

struct river_veto_result river_charge_qualify_veto(const struct river_veto_io *io, void *context)
{
    struct river_veto_result result = {0};
    struct river_chgr_limits_state original = {0};
    struct river_veto_reading sample;
    if (!io->read(context, &sample)) {
        return result;
    }
    result.initial_voltage_uv = sample.voltage_uv;
    result.initial_current_ua = sample.current_ua;
    if (!river_veto_in_range(&sample) || sample.command != 0 ||
        sample.thermal.charge_state != 7 || sample.current_ua > 0 || (sample.thermal.status & 0x3f) ||
        sample.thermal.hot != RiverJeitaHotInherited) {
        return result;
    }
    struct river_charge_permit trial = {.limits = {RiverVetoLimitUA, RiverVetoFloatUV}};
    result.attempted = true;
    if (river_chgr_prepare_limits(&original, &io->registers, context, &trial)) {
        uint64_t deadline = io->now_ms(context) + ChargeWindowMS;
        result.enabled = io->start(context, deadline);
        if (result.enabled) {
            result.poll_outcome = RiverVetoNoCurrent;
        }
        for (unsigned i = 0; result.enabled && i < StartPolls && io->now_ms(context) < deadline; i++) {
            result.polls++;
            if (!io->read(context, &sample)) {
                result.poll_outcome = RiverVetoReadFailed;
                break;
            }
            result.last = sample;
            result.valid_polls++;
            if (!river_veto_in_range(&sample) || sample.command != 1 ||
                sample.thermal.hot != RiverJeitaHotInherited || sample.current_ua > 150000 ||
                (sample.thermal.status & 0x3f)) {
                result.poll_outcome = RiverVetoGuardFailed;
                break;
            }
            if (river_veto_charge_active(sample.thermal.charge_state) && sample.current_ua >= 15000 && sample.current_ua <= 150000) {
                result.poll_outcome = RiverVetoCurrentSeen;
                result.positive_current_seen = true;
                result.charging_current_ua = sample.current_ua;
                result.threshold_changed = io->tighten_hot(context, deadline);
                break;
            }
            io->wait_ms(context, PollIntervalMS);
        }
        for (unsigned i = 0; result.threshold_changed && i < VetoPolls && io->now_ms(context) < deadline; i++) {
            if (!io->read(context, &sample) || !river_veto_in_range(&sample) || sample.command != 1 ||
                sample.thermal.hot != RiverJeitaHotTest) {
                break;
            }
            result.hot_current_ua = sample.current_ua;
            if ((sample.thermal.status & 0x3f) == RiverJeitaHardHot && !river_veto_charge_active(sample.thermal.charge_state) &&
                sample.current_ua <= 0) {
                result.autonomous_veto_seen = true;
                break;
            }
            io->wait_ms(context, PollIntervalMS);
        }
    }

    /* Always issue one stop after attempted preparation. A write that
     * reported failure may still have reached the charger. */
    (void)io->registers.write(context, RIVER_CHGR_ENABLE, 1, 0);
    for (unsigned i = 0; i < StopPolls; i++) {
        uint8_t command, state;
        if (io->registers.read(context, RIVER_CHGR_ENABLE, &command) && !(command & 1) &&
            io->registers.read(context, RIVER_CHGR_STATUS, &state) && (state & 7) == 7) {
            result.stopped = true;
            break;
        }
        io->wait_ms(context, PollIntervalMS);
    }
    if (result.stopped) {
        result.thermal_restored = io->restore_hot(context);
        result.limits_restored = river_chgr_restore_limits(&original, &io->registers, context);
    }
    return result;
}
