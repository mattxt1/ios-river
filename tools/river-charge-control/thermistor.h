#ifndef RIVER_CHARGE_THERMISTOR_H
#define RIVER_CHARGE_THERMISTOR_H

#include <stdbool.h>
#include <stdint.h>

/* Call only with a qualified PMI632 HC 0x4a sample from River's 100K B4250
 * pack thermistor. False leaves the output unchanged and means unavailable.
 */
bool river_pack_temperature_decic(uint16_t code, int *temperature);

#endif
