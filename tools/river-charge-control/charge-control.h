#ifndef RIVER_CHARGE_CONTROL_H
#define RIVER_CHARGE_CONTROL_H

#include <stdbool.h>
#include <stdint.h>

struct river_charge_limits {
    uint32_t current_ua;
    uint32_t voltage_uv;
};

/* The sensor and policy owner issues a permit for a freshly sampled input. */
struct river_charge_permit {
    uint64_t sample_id;
    uint64_t source_generation;
    uint64_t expires_ms;
    struct river_charge_limits limits;
};

struct river_charge_readback {
    uint64_t source_generation;
    uint64_t cutoff_expires_ms;
    struct river_charge_limits limits;
    bool enabled;
};

struct river_charge_backend {
    uint64_t (*now_ms)(void *context);
    bool (*readback)(void *context, struct river_charge_readback *output);
    bool (*disable)(void *context);
    /* Each operation verifies the permit's source and deadline before effects.
     * Only an independently validated hardware cutoff qualifies.
     */
    bool (*set_limits)(void *context, const struct river_charge_permit *permit);
    bool (*arm_cutoff)(void *context, const struct river_charge_permit *permit);
    bool (*enable)(void *context, const struct river_charge_permit *permit);
};

struct river_charge_control {
    struct river_charge_permit last_permit;
    bool fault_latched;
};

enum river_charge_outcome {
    RIVER_CHARGE_OFF,
    RIVER_CHARGE_ON,
    RIVER_CHARGE_FAULT_OFF,
    RIVER_CHARGE_OFF_UNCONFIRMED,
};

/* Call with exclusive charger ownership, including across all backend calls.
 * Pass NULL on a lost qualification, unplug, sample deadline or shutdown.
 * The backend readback includes a generation changed by every input transition.
 * Reusing a sample never renews the cutoff. Reinitialization requires a new owner.
 */
enum river_charge_outcome river_charge_update(struct river_charge_control *control,
    const struct river_charge_backend *backend, void *context,
    const struct river_charge_permit *permit);

#endif
