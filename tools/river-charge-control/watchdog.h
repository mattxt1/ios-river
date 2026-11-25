#ifndef RIVER_CHARGE_WATCHDOG_H
#define RIVER_CHARGE_WATCHDOG_H

#include <stdbool.h>
#include <stdint.h>

enum river_wdog_register {
    RIVER_WDOG_ENABLE = 0x51,
    RIVER_WDOG_TIMING = 0x53,
};

/* A backend owns the verified PMI632 MISC bank under the charger lock.
 * write_masked is a checked RMW. The backend rechecks charger/source state
 * before writes.
 */
struct river_wdog_backend {
    bool (*read)(void *context, enum river_wdog_register reg, uint8_t *value);
    bool (*write_masked)(void *context, enum river_wdog_register reg, uint8_t mask, uint8_t value);
    bool (*verified_unplugged_and_disabled)(void *context);
    bool (*verified_disabled)(void *context);
};

struct river_wdog {
    uint8_t original_enable;
    uint8_t original_timing;
    bool saved;
    bool configured;
    bool fault;
};

/* Prepare timer-on-plugin while the source is absent. A successful readback
 * only proves configuration. A later physical test must prove the bite stops
 * charging before this can be registered as an independent cutoff.
 */
bool river_wdog_prepare(struct river_wdog *state, const struct river_wdog_backend *io, void *context);
bool river_wdog_restore(struct river_wdog *state, const struct river_wdog_backend *io, void *context);

#endif
