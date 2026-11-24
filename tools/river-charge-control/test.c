#include "charge-control.h"
#include "thermistor.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

struct mock {
    struct river_charge_readback output;
    uint64_t now;
    unsigned reads;
    unsigned fail_read;
    unsigned change_source_at_read;
    bool reject_limit;
    bool reject_arm;
    bool enable_outcome_unknown;
    bool reject_disable;
    char effects[16];
};

static void record(struct mock *mock, char effect)
{
    size_t offset = strlen(mock->effects);
    assert(offset + 1 < sizeof(mock->effects));
    mock->effects[offset] = effect;
}

static uint64_t now(void *context)
{
    return ((struct mock *)context)->now;
}

static bool readback(void *context, struct river_charge_readback *output)
{
    struct mock *mock = context;
    ++mock->reads;
    if (mock->reads == mock->change_source_at_read) {
        ++mock->output.source_generation;
    }
    *output = mock->output;
    return mock->reads != mock->fail_read;
}

static bool disable(void *context)
{
    struct mock *mock = context;
    record(mock, 'D');
    if (mock->reject_disable) {
        return false;
    }
    mock->output.enabled = false;
    return true;
}

static bool matches(struct mock *mock, const struct river_charge_permit *permit)
{
    return mock->output.source_generation == permit->source_generation &&
        mock->now < permit->expires_ms;
}

static bool set_limits(void *context, const struct river_charge_permit *permit)
{
    struct mock *mock = context;
    assert(matches(mock, permit) && !mock->output.enabled);
    record(mock, 'L');
    if (mock->reject_limit) {
        return false;
    }
    mock->output.limits = permit->limits;
    return true;
}

static bool arm(void *context, const struct river_charge_permit *permit)
{
    struct mock *mock = context;
    assert(matches(mock, permit));
    record(mock, 'A');
    if (mock->reject_arm) {
        return false;
    }
    mock->output.cutoff_expires_ms = permit->expires_ms;
    return true;
}

static bool enable(void *context, const struct river_charge_permit *permit)
{
    struct mock *mock = context;
    assert(matches(mock, permit) && mock->output.cutoff_expires_ms > mock->now);
    assert(mock->output.limits.current_ua == permit->limits.current_ua);
    assert(mock->output.limits.voltage_uv == permit->limits.voltage_uv);
    record(mock, 'E');
    mock->output.enabled = true;
    return !mock->enable_outcome_unknown;
}

static const struct river_charge_backend backend = {
    .now_ms = now, .readback = readback, .disable = disable,
    .set_limits = set_limits, .arm_cutoff = arm, .enable = enable,
};

static const struct river_charge_permit first = {
    .sample_id = 1, .source_generation = 7, .expires_ms = 1000,
    .limits = { .current_ua = 500000, .voltage_uv = 4150000 },
};

static void expect(struct mock *mock, struct river_charge_control *control,
    const struct river_charge_permit *permit, enum river_charge_outcome outcome, const char *effects)
{
    memset(mock->effects, 0, sizeof(mock->effects));
    assert(river_charge_update(control, &backend, mock, permit) == outcome);
    assert(strcmp(mock->effects, effects) == 0);
    if (outcome != RIVER_CHARGE_OFF_UNCONFIRMED) {
        assert(mock->output.enabled == (outcome == RIVER_CHARGE_ON));
    }
}

static void check_thermistor(void)
{
    unsigned converted = 0;
    int previous = 10000;
    for (unsigned code = 0; code <= UINT16_MAX; code++) {
        int value = 10001;
        if (river_pack_temperature_decic((uint16_t)code, &value)) {
            assert(value <= previous);
            previous = value;
            converted++;
        } else {
            assert(value == 10001);
        }
    }
    assert(converted == 26326 && previous == -400);
    assert(!river_pack_temperature_decic(0, NULL));
}

int main(void)
{
    check_thermistor();
    struct river_charge_control control = {0};
    struct mock mock = { .output.source_generation = 7 };
    struct river_charge_permit next = first;
    expect(&mock, &control, NULL, RIVER_CHARGE_OFF, "");
    expect(&mock, &control, &first, RIVER_CHARGE_ON, "LAE");
    expect(&mock, &control, &first, RIVER_CHARGE_ON, "");
    next.sample_id++;
    next.expires_ms += 100;
    expect(&mock, &control, &next, RIVER_CHARGE_ON, "A");
    next.sample_id++;
    next.limits.current_ua -= 50000;
    expect(&mock, &control, &next, RIVER_CHARGE_ON, "DLAE");
    expect(&mock, &control, NULL, RIVER_CHARGE_OFF, "D");
    expect(&mock, &control, &next, RIVER_CHARGE_OFF, "");
    next.sample_id++;
    expect(&mock, &control, &next, RIVER_CHARGE_ON, "AE");
    mock.now = next.expires_ms;
    expect(&mock, &control, &next, RIVER_CHARGE_OFF, "D");

    for (unsigned read = 1; read <= 4; read++) {
        control = (struct river_charge_control){0};
        mock = (struct mock){ .output.source_generation = 7, .fail_read = read };
        const char *prefix[] = { "", "L", "LA", "LAED" };
        expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, prefix[read - 1]);
        expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, "");

        control = (struct river_charge_control){0};
        mock = (struct mock){ .output.source_generation = 7, .change_source_at_read = read };
        expect(&mock, &control, &first, RIVER_CHARGE_OFF, prefix[read - 1]);
    }

    control = (struct river_charge_control){0};
    mock = (struct mock){ .output.source_generation = 7, .reject_limit = true };
    expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, "L");
    control = (struct river_charge_control){0};
    mock = (struct mock){ .output.source_generation = 7, .reject_arm = true };
    expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, "LA");
    control = (struct river_charge_control){0};
    mock = (struct mock){ .output.source_generation = 7, .enable_outcome_unknown = true };
    expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, "LAED");
    control = (struct river_charge_control){0};
    mock = (struct mock){ .output.source_generation = 7, .enable_outcome_unknown = true, .reject_disable = true };
    expect(&mock, &control, &first, RIVER_CHARGE_OFF_UNCONFIRMED, "LAED");
    mock.reject_disable = false;
    expect(&mock, &control, &first, RIVER_CHARGE_FAULT_OFF, "D");

    control = (struct river_charge_control){0};
    mock = (struct mock){ .output.source_generation = 7 };
    expect(&mock, &control, &first, RIVER_CHARGE_ON, "LAE");
    next = first;
    next.expires_ms++;
    expect(&mock, &control, &next, RIVER_CHARGE_FAULT_OFF, "D");
    puts("River charger control and pack thermistor tests passed.");
}
