#include "charge-trial.h"

enum { IntervalMS = 125, SampleCount = 6 };

struct river_charge_trial_report river_charge_run_trial(const struct river_charge_trial_io *io,
    void *context, const struct river_charge_permit *permit)
{
    struct river_charge_trial_report report = {0};
    struct river_chgr_limits_state saved = {0};
    if (!permit || !permit->sample_id || !permit->source_generation ||
        permit->limits.current_ua != 300000 || permit->limits.voltage_uv != 4200000 ||
        !io->registers.cutoff_current(context, permit)) {
        return report;
    }
    uint64_t started = io->now_ms(context);
    if (started >= permit->expires_ms || permit->expires_ms - started < IntervalMS * SampleCount) {
        return report;
    }
    uint8_t command, state;
    if (!io->registers.read(context, RIVER_CHGR_ENABLE, &command) || (command & 1) ||
        !io->registers.read(context, RIVER_CHGR_STATUS, &state) || (state & 7) != 7) {
        return report;
    }
    if (river_chgr_prepare_limits(&saved, &io->registers, context, permit)) {
        report.command_accepted = river_chgr_enable(&io->registers, context, permit);
    }
    uint64_t previous_sample = started;
    for (unsigned i = 0; report.command_accepted && i < SampleCount; i++) {
        uint64_t now = io->now_ms(context);
        if (now < started || now - started > IntervalMS * SampleCount || now >= permit->expires_ms ||
            permit->expires_ms - now <= IntervalMS || !io->registers.cutoff_current(context, permit) ||
            !io->registers.sample_current(context, permit)) {
            break;
        }
        io->wait_ms(context, IntervalMS);
        struct river_charge_trial_reading reading;
        if (!io->sample(context, &reading) || reading.source_generation != permit->source_generation ||
            reading.measured_ms <= previous_sample || reading.measured_ms > io->now_ms(context) ||
            reading.measured_ms >= permit->expires_ms || (reading.temperature_status & 0x3f)) {
            break;
        }
        previous_sample = reading.measured_ms;
        report.completed_samples++;
        if (!(reading.command & 1)) {
            break;
        }
        state = reading.state & 7;
        if (state >= 1 && state <= 4) {
            report.charging_samples++;
            if (reading.pack_current_ua > 0) {
                report.positive_samples++;
                if (reading.pack_current_ua > report.peak_current_ua) {
                    report.peak_current_ua = reading.pack_current_ua;
                }
            }
        }
    }
    report.stop_verified = river_chgr_disable(&io->registers, context);
    report.limits_restored = report.stop_verified && river_chgr_restore_limits(&saved, &io->registers, context);
    return report;
}
