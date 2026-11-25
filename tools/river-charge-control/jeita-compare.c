#include "jeita-compare.h"

enum { ThermalStatusMask = 0x3f, MaxPolls = 50 };

static bool matches(const struct river_jeita_context *sample, uint16_t hot)
{
    return sample->hot == hot && sample->cold == RiverJeitaColdInherited && sample->cfg == 0;
}

struct river_jeita_result river_jeita_compare(const struct river_jeita_backend *backend, void *context)
{
    struct river_jeita_result result = {0};
    struct river_jeita_context sample;
    if (!backend->sample(context, &sample) || !matches(&sample, RiverJeitaHotInherited) || sample.charge_state != 7 ||
        (sample.status & ThermalStatusMask)) {
        return result;
    }
    result.baseline = sample.status;
    result.attempted = true;
    result.acknowledged = backend->set_hot(context, RiverJeitaHotInherited, RiverJeitaHotTest);
    if (result.acknowledged) {
        for (unsigned poll = 0; poll < MaxPolls; poll++) {
            if (!backend->sample(context, &sample) || !matches(&sample, RiverJeitaHotTest)) {
                break;
            }
            result.asserted_status = sample.status;
            if (sample.status & RiverJeitaHardHot) {
                result.asserted = true;
                break;
            }
            backend->wait_20ms(context);
        }
    }

    /* After ambiguous submission, only a successful read may establish
     * which of the two exact thresholds is present. Never repeat a write. */
    if (!backend->sample(context, &sample)) {
        return result;
    }
    if (matches(&sample, RiverJeitaHotTest)) {
        (void)backend->set_hot(context, RiverJeitaHotTest, RiverJeitaHotInherited);
    } else if (!matches(&sample, RiverJeitaHotInherited)) {
        return result;
    }
    if (!backend->sample(context, &sample) || !matches(&sample, RiverJeitaHotInherited)) {
        return result;
    }
    result.restored = true;
    result.final_status = sample.status;
    if (result.asserted) {
        for (unsigned poll = 0; poll < MaxPolls; poll++) {
            if (!backend->sample(context, &sample) || !matches(&sample, RiverJeitaHotInherited)) {
                result.restored = false;
                break;
            }
            result.final_status = sample.status;
            if (!(sample.status & ThermalStatusMask)) {
                result.cleared = true;
                break;
            }
            backend->wait_20ms(context);
        }
    }
    return result;
}
