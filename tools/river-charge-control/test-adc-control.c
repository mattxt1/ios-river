#include "adc-control.h"
#include "adc-spmi-v2.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

struct adc_fixture {
    uint64_t now;
    uint16_t raw;
    uint8_t configuration[6];
    unsigned reads;
    unsigned fail_read;
    unsigned status_reads;
    unsigned starts;
    unsigned finishes;
    unsigned waits;
    bool busy_on_claim;
    bool deny_claim;
    bool claim_active;
    bool release_unusable;
    bool stale_eoc;
    bool never_complete;
    bool start_ambiguous;
    bool finish_failed;
    bool configuration_changed;
};

static const uint8_t idle_configuration[6] = {0xf7, 0xff, 6, 0xff, 0, 0x02};
static const uint8_t pack_configuration[6] = {0x9b, 0xf8, 0x4a, 0xf0, 0x80, 0x82};

static struct adc_fixture make_fixture(void)
{
    struct adc_fixture fixture = { .raw = 0x1e10 };
    memcpy(fixture.configuration, idle_configuration, sizeof(idle_configuration));
    return fixture;
}

static bool claim(void *context, uint64_t deadline_us)
{
    struct adc_fixture *fixture = context;
    assert(fixture->now < deadline_us && !fixture->claim_active);
    fixture->claim_active = !fixture->deny_claim;
    return fixture->claim_active;
}

static void release(void *context, bool unusable)
{
    struct adc_fixture *fixture = context;
    assert(fixture->claim_active);
    fixture->claim_active = false;
    fixture->release_unusable = unusable;
}

static uint64_t now(void *context)
{
    return ((struct adc_fixture *)context)->now;
}

static bool read_adc(void *context, uint8_t reg, uint8_t *output, uint8_t count, uint64_t deadline)
{
    struct adc_fixture *fixture = context;
    assert(fixture->claim_active && fixture->now < deadline);
    if (++fixture->reads == fixture->fail_read) {
        return false;
    }
    if (reg == RIVER_HC_STATUS) {
        assert(count == 1);
        if (fixture->status_reads++ == 0) {
            *output = fixture->busy_on_claim ? 2 : 0;
        } else if (fixture->stale_eoc) {
            *output = 1;
        } else {
            *output = fixture->waits && !fixture->never_complete ? 1 : 2;
        }
    } else if (reg == RIVER_HC_CONFIG) {
        assert(count == 6);
        memcpy(output, fixture->configuration, count);
        if (fixture->starts && fixture->configuration_changed) {
            output[2] = 6;
        }
    } else {
        assert(count == 1 && fixture->starts == 1 && !fixture->stale_eoc);
        assert(reg == RIVER_HC_DATA || reg == RIVER_HC_DATA + 1);
        *output = reg == RIVER_HC_DATA ? (uint8_t)fixture->raw : (uint8_t)(fixture->raw >> 8);
    }
    return true;
}

static bool start(void *context, const uint8_t configuration[6], uint64_t deadline)
{
    struct adc_fixture *fixture = context;
    assert(fixture->now < deadline && fixture->claim_active && fixture->starts++ == 0);
    assert(memcmp(configuration, pack_configuration, sizeof(pack_configuration)) == 0);
    memcpy(fixture->configuration, configuration, sizeof(fixture->configuration));
    return !fixture->start_ambiguous;
}

static void wait(void *context, uint32_t duration_us)
{
    struct adc_fixture *fixture = context;
    assert(fixture->starts == 1 && duration_us == 213);
    fixture->waits++;
    fixture->now += duration_us;
}

static bool finish(void *context, const uint8_t previous[6])
{
    struct adc_fixture *fixture = context;
    assert(fixture->claim_active && fixture->starts == 1 && fixture->finishes++ == 0);
    assert(memcmp(previous, idle_configuration, sizeof(idle_configuration)) == 0);
    if (fixture->finish_failed) {
        return false;
    }
    memcpy(fixture->configuration, previous, sizeof(fixture->configuration));
    return true;
}

static const struct river_adc_io io = {
    .claim = claim, .release = release, .now_us = now, .read = read_adc,
    .start = start, .wait = wait, .finish = finish,
};

static void expect(struct adc_fixture *fixture, uint64_t deadline, enum river_adc_outcome outcome,
    unsigned starts)
{
    uint16_t code = 0xffff;
    assert(river_adc_read_pack(&io, fixture, deadline, &code) == outcome);
    assert(code == (outcome == RIVER_ADC_COMPLETE ? fixture->raw : 0xffff));
    assert(fixture->starts == starts && fixture->finishes == starts && !fixture->claim_active);
    assert(fixture->release_unusable == (outcome == RIVER_ADC_STATE_UNCONFIRMED));
    if (outcome != RIVER_ADC_STATE_UNCONFIRMED) {
        assert(memcmp(fixture->configuration, idle_configuration, sizeof(idle_configuration)) == 0);
    }
}

static void check_spmi_frames(void)
{
    struct river_adc_spmi_frame frame;
    assert(river_adc_spmi_frame(RIVER_ADC_START, pack_configuration, &frame));
    assert(frame.command == 0x425 && frame.data0 == 0xf04af89b &&
        frame.data1 == 0x8280 && frame.uses_data1);
    assert(river_adc_spmi_frame(RIVER_ADC_RESTORE, idle_configuration, &frame));
    assert(frame.command == 0x423 && frame.data0 == 0xff06fff7 && !frame.uses_data1);
    assert(river_adc_spmi_frame(RIVER_ADC_DISABLE, NULL, &frame));
    assert(frame.command == 0x460 && frame.data0 == 0 && !frame.uses_data1);
    assert(!river_adc_spmi_frame(RIVER_ADC_START, idle_configuration, &frame));
    assert(!river_adc_spmi_frame(RIVER_ADC_RESTORE, pack_configuration, &frame));
    assert(!river_adc_spmi_frame(RIVER_ADC_DISABLE, NULL, NULL));
    assert(!river_adc_spmi_frame(3, NULL, &frame) && frame.command == 0x460);
}

int main(void)
{
    check_spmi_frames();
    struct adc_fixture fixture = make_fixture();
    expect(&fixture, 500000, RIVER_ADC_COMPLETE, 1);
    unsigned full_reads = fixture.reads;
    for (unsigned read = 1; read <= full_reads; read++) {
        fixture = make_fixture();
        fixture.fail_read = read;
        expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, read > 2 ? 1 : 0);
    }
    fixture = make_fixture();
    fixture.deny_claim = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 0);
    fixture = make_fixture();
    fixture.busy_on_claim = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 0);
    fixture = make_fixture();
    fixture.stale_eoc = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 1);
    fixture = make_fixture();
    fixture.never_complete = true;
    expect(&fixture, 1000, RIVER_ADC_UNAVAILABLE, 1);
    assert(fixture.waits == 4);
    fixture = make_fixture();
    fixture.never_complete = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 1);
    assert(fixture.waits == 1601);
    fixture = make_fixture();
    fixture.start_ambiguous = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 1);
    fixture = make_fixture();
    fixture.start_ambiguous = true;
    fixture.finish_failed = true;
    expect(&fixture, 500000, RIVER_ADC_STATE_UNCONFIRMED, 1);
    fixture = make_fixture();
    fixture.configuration_changed = true;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 1);
    fixture = make_fixture();
    fixture.raw = 0x8000;
    expect(&fixture, 500000, RIVER_ADC_UNAVAILABLE, 1);
    puts("River pack ADC sequencing, freshness, bounds and fault tests passed.");
}
