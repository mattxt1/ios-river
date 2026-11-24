#include "adc-control.h"

enum {
    HC_REQUEST_PENDING = 2,
    HC_EOC = 1,
    HC_STATUS_MASK = 3,
    HC_ENABLE = 0x80,
    HC_REQUEST = 0x80,
    HC_POLL_US = 213,
    HC_MAX_POLLS = 1601,
};

static void
pack_configuration(const uint8_t previous[6], uint8_t output[6])
{
    output[0] = (previous[0] & ~0x7c) | 0x18;
    output[1] = previous[1] & ~7;
    output[2] = 0x4a;
    output[3] = previous[3] & ~0x0f;
    output[4] = previous[4] | HC_ENABLE;
    output[5] = previous[5] | HC_REQUEST;
}

static bool
observe_completion(const struct river_adc_io *io, void *context, uint64_t deadline_us)
{
    bool pending_seen = false;
    for (unsigned i = 0; i < HC_MAX_POLLS; i++) {
        uint8_t status;
        if (io->now_us(context) >= deadline_us ||
            !io->read(context, RIVER_HC_STATUS, &status, 1, deadline_us)) {
            return false;
        }
        status &= HC_STATUS_MASK;
        if (status == HC_EOC) {
            return pending_seen;
        }
        pending_seen |= (status & HC_REQUEST_PENDING) != 0;
        uint64_t now = io->now_us(context);
        if (now >= deadline_us || deadline_us - now <= HC_POLL_US) {
            return false;
        }
        io->wait(context, HC_POLL_US);
    }
    return false;
}

static bool
read_result(const struct river_adc_io *io, void *context, const uint8_t configuration[6],
    uint64_t deadline_us, uint16_t *code)
{
    uint8_t result[2];
    uint8_t observed[6];
    uint8_t status;
    if (!observe_completion(io, context, deadline_us) ||
        !io->read(context, RIVER_HC_DATA, &result[0], 1, deadline_us) ||
        !io->read(context, RIVER_HC_DATA + 1, &result[1], 1, deadline_us) ||
        !io->read(context, RIVER_HC_CONFIG, observed, 6, deadline_us) ||
        !io->read(context, RIVER_HC_STATUS, &status, 1, deadline_us) ||
        (status & HC_STATUS_MASK) != HC_EOC || io->now_us(context) >= deadline_us) {
        return false;
    }
    /* The request bit may clear; the channel, timing and enable must match. */
    for (unsigned i = 0; i < 5; i++) {
        if (observed[i] != configuration[i]) {
            return false;
        }
    }
    uint16_t raw = (uint16_t)result[1] << 8 | result[0];
    if (raw > 0x7fff) {
        return false;
    }
    *code = raw;
    return true;
}

enum river_adc_outcome
river_adc_read_pack(const struct river_adc_io *io, void *context, uint64_t deadline_us, uint16_t *code)
{
    uint8_t previous[6];
    uint8_t status;
    if (!code || io->now_us(context) >= deadline_us || !io->claim(context, deadline_us)) {
        return RIVER_ADC_UNAVAILABLE;
    }
    if (!io->read(context, RIVER_HC_CONFIG, previous, 6, deadline_us) ||
        !io->read(context, RIVER_HC_STATUS, &status, 1, deadline_us) ||
        (status & HC_REQUEST_PENDING) || (previous[4] & HC_ENABLE) || (previous[5] & HC_REQUEST) ||
        io->now_us(context) >= deadline_us) {
        io->release(context, false);
        return RIVER_ADC_UNAVAILABLE;
    }

    uint8_t configuration[6];
    uint16_t raw;
    pack_configuration(previous, configuration);
    bool fresh = io->start(context, configuration, deadline_us) &&
        read_result(io, context, configuration, deadline_us, &raw);
    bool finished = io->finish(context, previous);
    io->release(context, !finished);
    if (!finished) {
        return RIVER_ADC_STATE_UNCONFIRMED;
    }
    if (!fresh || io->now_us(context) >= deadline_us) {
        return RIVER_ADC_UNAVAILABLE;
    }
    *code = raw;
    return RIVER_ADC_COMPLETE;
}
