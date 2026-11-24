#ifndef RIVER_BATTERY_PROFILE_H
#define RIVER_BATTERY_PROFILE_H

#include <stddef.h>
#include <stdint.h>

enum river_battery_profile {
    RIVER_BATTERY_UNKNOWN = 0,
    RIVER_BATTERY_JG30_ATL = 1,
    RIVER_BATTERY_JG30_SCUD = 2,
};

/* Report only the pack class named by the ABL handoff, never the serial. */
enum river_battery_profile river_fdt_battery_profile(const volatile uint8_t *fdt, size_t available);

/* Return the byte offset of a single, optional, zero-initialized root property. */
size_t river_adt_battery_profile_offset(const volatile uint8_t *adt, size_t available);

#endif
