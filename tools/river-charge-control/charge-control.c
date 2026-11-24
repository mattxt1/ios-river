#include "charge-control.h"

static bool
same_limits(struct river_charge_limits left, struct river_charge_limits right)
{
    return left.current_ua == right.current_ua && left.voltage_uv == right.voltage_uv;
}

static bool
valid_limits(struct river_charge_limits limits)
{
    /* Stock PMI632 register steps and the River board's outer limits. */
    return limits.current_ua > 0 && limits.current_ua <= 3000000 &&
        limits.current_ua % 50000 == 0 && limits.voltage_uv >= 3600000 &&
        limits.voltage_uv <= 4400000 && limits.voltage_uv % 10000 == 0;
}

static enum river_charge_outcome
stop(struct river_charge_control *control, const struct river_charge_backend *backend,
    void *context, bool fault)
{
    struct river_charge_readback output;

    control->fault_latched |= fault;
    if (backend->readback(context, &output) && !output.enabled) {
        return control->fault_latched ? RIVER_CHARGE_FAULT_OFF : RIVER_CHARGE_OFF;
    }

    bool command_ok = backend->disable(context);
    control->fault_latched |= !command_ok;
    if (!backend->readback(context, &output) || output.enabled) {
        control->fault_latched = true;
        return RIVER_CHARGE_OFF_UNCONFIRMED;
    }
    return control->fault_latched ? RIVER_CHARGE_FAULT_OFF : RIVER_CHARGE_OFF;
}

static bool
current(const struct river_charge_backend *backend, void *context,
    const struct river_charge_permit *permit, const struct river_charge_readback *output)
{
    return output->source_generation == permit->source_generation &&
        backend->now_ms(context) < permit->expires_ms;
}

static bool
cutoff_current(const struct river_charge_backend *backend, void *context,
    const struct river_charge_permit *permit, const struct river_charge_readback *output)
{
    return output->cutoff_expires_ms > backend->now_ms(context) &&
        output->cutoff_expires_ms <= permit->expires_ms;
}

enum river_charge_outcome
river_charge_update(struct river_charge_control *control,
    const struct river_charge_backend *backend, void *context,
    const struct river_charge_permit *permit)
{
    struct river_charge_readback output;

    if (control->fault_latched || !permit || permit->sample_id == 0 ||
        permit->source_generation == 0 || !valid_limits(permit->limits) ||
        permit->sample_id < control->last_permit.sample_id ||
        backend->now_ms(context) >= permit->expires_ms) {
        return stop(control, backend, context, false);
    }

    bool new_sample = permit->sample_id > control->last_permit.sample_id;
    /* Consume the sample even if a read or a write fails. */
    if (new_sample) {
        control->last_permit = *permit;
    } else if (permit->expires_ms != control->last_permit.expires_ms ||
        permit->source_generation != control->last_permit.source_generation ||
        !same_limits(permit->limits, control->last_permit.limits)) {
        return stop(control, backend, context, true);
    }
    if (!backend->readback(context, &output)) {
        return stop(control, backend, context, true);
    }
    if (!current(backend, context, permit, &output)) {
        return stop(control, backend, context, false);
    }

    bool configured = same_limits(output.limits, permit->limits);
    if (!new_sample) {
        if (configured && output.enabled && cutoff_current(backend, context, permit, &output)) {
            return RIVER_CHARGE_ON;
        }
        return stop(control, backend, context, false);
    }

    if (output.enabled && (!configured || !cutoff_current(backend, context, permit, &output))) {
        enum river_charge_outcome stopped = stop(control, backend, context, false);
        if (stopped != RIVER_CHARGE_OFF) {
            return stopped;
        }
        if (!backend->readback(context, &output) || output.enabled) {
            return stop(control, backend, context, true);
        }
    }
    if (!current(backend, context, permit, &output)) {
        return stop(control, backend, context, false);
    }
    bool was_enabled = output.enabled;
    if (!configured && !backend->set_limits(context, permit)) {
        return stop(control, backend, context, true);
    }
    if (!backend->readback(context, &output) || output.enabled != was_enabled ||
        !same_limits(output.limits, permit->limits)) {
        return stop(control, backend, context, true);
    }
    if (!current(backend, context, permit, &output)) {
        return stop(control, backend, context, false);
    }

    if (!backend->arm_cutoff(context, permit) ||
        !backend->readback(context, &output) || !cutoff_current(backend, context, permit, &output) ||
        output.enabled != was_enabled || !same_limits(output.limits, permit->limits)) {
        return stop(control, backend, context, true);
    }
    if (!current(backend, context, permit, &output)) {
        return stop(control, backend, context, false);
    }
    if ((!output.enabled && !backend->enable(context, permit)) ||
        !backend->readback(context, &output) || !output.enabled ||
        !same_limits(output.limits, permit->limits) || !cutoff_current(backend, context, permit, &output)) {
        return stop(control, backend, context, true);
    }
    if (!current(backend, context, permit, &output)) {
        return stop(control, backend, context, false);
    }
    return RIVER_CHARGE_ON;
}
