#ifndef RIVER_CHARGE_JEITA_COMPARE_H
#define RIVER_CHARGE_JEITA_COMPARE_H

#include <stdbool.h>
#include <stdint.h>

enum {
    RiverJeitaHotInherited = 0x15aa,
    RiverJeitaColdInherited = 0x4aff,
    RiverJeitaHotTest = 0x49aa,
    RiverJeitaHardHot = 0x08,
};

struct river_jeita_context {
    uint16_t hot;
    uint16_t cold;
    uint8_t status;
    uint8_t cfg;
    uint8_t charge_state;
};

struct river_jeita_backend {
    /* Checked under the charger owner's lock. A successful sample also
     * verifies the charger is disabled. */
    bool (*sample)(void *context, struct river_jeita_context *result);
    /* Compare the complete live threshold and state before writing only
     * the hard-hot MSB. The low byte is identical in both fixed codes. */
    bool (*set_hot)(void *context, uint16_t expected, uint16_t target);
    void (*wait_20ms)(void *context);
};

struct river_jeita_result {
    bool attempted;
    bool acknowledged;
    bool asserted;
    bool restored;
    bool cleared;
    uint8_t baseline;
    uint8_t asserted_status;
    uint8_t final_status;
};

/* This test never enables charging. It can establish comparator response,
 * but cannot establish that the hardware stops an enabled charger. */
struct river_jeita_result river_jeita_compare(const struct river_jeita_backend *backend, void *context);

#endif
