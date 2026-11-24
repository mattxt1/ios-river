#include "thermistor.h"

#include <stddef.h>

struct thermistor_entry {
    int voltage_mv;
    int temperature_decic;
};

/* Motorola 18d8f304: scale 17 with CONFIG_BAT_TEMP_100K_PU_B4250K.
 * The table is stored in descending voltage order.
 */
static const struct thermistor_entry table[] = {
    { 1808, -400 },
    { 1801, -380 },
    { 1794, -360 },
    { 1786, -340 },
    { 1778, -320 },
    { 1762, -300 },
    { 1757, -280 },
    { 1745, -260 },
    { 1731, -240 },
    { 1717, -220 },
    { 1700, -200 },
    { 1682, -180 },
    { 1663, -160 },
    { 1642, -140 },
    { 1619, -120 },
    { 1595, -100 },
    { 1568, -80 },
    { 1540, -60 },
    { 1510, -40 },
    { 1478, -20 },
    { 1444, 0 },
    { 1409, 20 },
    { 1372, 40 },
    { 1333, 60 },
    { 1293, 80 },
    { 1252, 100 },
    { 1210, 120 },
    { 1167, 140 },
    { 1123, 160 },
    { 1080, 180 },
    { 1035, 200 },
    { 991, 220 },
    { 947, 240 },
    { 903, 260 },
    { 860, 280 },
    { 818, 300 },
    { 776, 320 },
    { 736, 340 },
    { 697, 360 },
    { 659, 380 },
    { 622, 400 },
    { 587, 420 },
    { 553, 440 },
    { 521, 460 },
    { 490, 480 },
    { 461, 500 },
    { 433, 520 },
    { 407, 540 },
    { 382, 560 },
    { 359, 580 },
    { 336, 600 },
    { 316, 620 },
    { 296, 640 },
    { 277, 660 },
    { 260, 680 },
    { 244, 700 },
    { 229, 720 },
    { 214, 740 },
    { 201, 760 },
    { 189, 780 },
    { 177, 800 },
    { 166, 820 },
    { 156, 840 },
    { 146, 860 },
    { 137, 880 },
    { 129, 900 },
    { 121, 920 },
    { 114, 940 },
    { 107, 960 },
    { 101, 980 },
};

bool
river_pack_temperature_decic(uint16_t code, int *temperature)
{
    const size_t last = sizeof(table) / sizeof(table[0]) - 1;
    if (!temperature || code > 0x7fff) {
        return false;
    }
    int mv = (int)(code * 1875u / 0x70e4u);
    if (mv > table[0].voltage_mv || mv < table[last].voltage_mv) {
        return false;
    }

    size_t high = 0;
    size_t low = last;
    while (low - high > 1) {
        size_t mid = high + (low - high) / 2;
        if (table[mid].voltage_mv > mv) {
            high = mid;
        } else {
            low = mid;
        }
    }
    int voltage_range = table[high].voltage_mv - table[low].voltage_mv;
    int temperature_range = table[low].temperature_decic - table[high].temperature_decic;
    *temperature = table[high].temperature_decic +
        (table[high].voltage_mv - mv) * temperature_range / voltage_range;
    return true;
}
