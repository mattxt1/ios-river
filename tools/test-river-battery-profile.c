#include "../shim-river/battery-profile.h"

#include <assert.h>
#include <stdio.h>
#include <string.h>

static void be32(uint8_t *out, uint32_t value)
{
    out[0] = (uint8_t)(value >> 24);
    out[1] = (uint8_t)(value >> 16);
    out[2] = (uint8_t)(value >> 8);
    out[3] = (uint8_t)value;
}

static void word(uint8_t *out, size_t *cursor, uint32_t value)
{
    be32(out + *cursor, value);
    *cursor += 4;
}

static void value(uint8_t *out, size_t *cursor, const char *bytes, size_t length)
{
    memcpy(out + *cursor, bytes, length);
    *cursor += (length + 3) & ~(size_t)3;
}

static size_t fdt(uint8_t *out, const char *model, size_t length, int duplicate, int nested)
{
    const size_t structure = 56;
    size_t cursor = structure;
    word(out, &cursor, 1);
    word(out, &cursor, 0);
    word(out, &cursor, 1);
    value(out, &cursor, "chosen", sizeof("chosen"));
    if (nested) {
        word(out, &cursor, 1);
        value(out, &cursor, "child", sizeof("child"));
    }
    for (int i = 0; i < 1 + duplicate; i++) {
        word(out, &cursor, 3);
        word(out, &cursor, (uint32_t)length);
        word(out, &cursor, 0);
        value(out, &cursor, model, length);
    }
    if (nested) {
        word(out, &cursor, 2);
    }
    word(out, &cursor, 2);
    word(out, &cursor, 2);
    word(out, &cursor, 9);
    memcpy(out + cursor, "mmi,battid", sizeof("mmi,battid"));
    size_t total = cursor + sizeof("mmi,battid");
    be32(out, 0xd00dfeed);
    be32(out + 4, (uint32_t)total);
    be32(out + 8, (uint32_t)structure);
    be32(out + 12, (uint32_t)cursor);
    be32(out + 16, 40);
    be32(out + 20, 17);
    be32(out + 24, 16);
    be32(out + 32, sizeof("mmi,battid"));
    be32(out + 36, (uint32_t)(cursor - structure));
    return total;
}

int main(void)
{
    static const struct {
        const char *serial;
        enum river_battery_profile expected;
    } examples[] = {
        {"SB18C34004", RIVER_BATTERY_JG30_ATL},
        {"test-SB18C34005-rest", RIVER_BATTERY_JG30_SCUD},
        {"SB18C34004-SB18C34005", RIVER_BATTERY_UNKNOWN},
        {"12345678901234567890123SB18C34004", RIVER_BATTERY_UNKNOWN},
        {"SB18C34006", RIVER_BATTERY_UNKNOWN},
        {"", RIVER_BATTERY_UNKNOWN},
    };
    for (size_t i = 0; i < sizeof(examples) / sizeof(examples[0]); i++) {
        uint8_t bytes[1024] = {0};
        size_t length = strlen(examples[i].serial);
        size_t size = fdt(bytes, examples[i].serial, length + 1, 0, 0);
        assert(river_fdt_battery_profile(bytes, size) == examples[i].expected);
        for (size_t prefix = 0; prefix < size; prefix++) {
            assert(river_fdt_battery_profile(bytes, prefix) == RIVER_BATTERY_UNKNOWN);
        }
        size = fdt(bytes, examples[i].serial, length, 0, 0);
        assert(river_fdt_battery_profile(bytes, size) == RIVER_BATTERY_UNKNOWN);
        size = fdt(bytes, examples[i].serial, length + 1, 1, 0);
        assert(river_fdt_battery_profile(bytes, size) == RIVER_BATTERY_UNKNOWN);
        size = fdt(bytes, examples[i].serial, length + 1, 0, 1);
        assert(river_fdt_battery_profile(bytes, size) == RIVER_BATTERY_UNKNOWN);
    }

    uint8_t bytes[1024] = {0};
    size_t size = fdt(bytes, "SB18C34004", sizeof("SB18C34004"), 0, 0);
    for (size_t i = 0; i < size; i++) {
        uint8_t saved = bytes[i];
        for (unsigned changed = 0; changed <= 255; changed++) {
            bytes[i] = (uint8_t)changed;
            enum river_battery_profile profile = river_fdt_battery_profile(bytes, size);
            assert(profile <= RIVER_BATTERY_JG30_SCUD);
        }
        bytes[i] = saved;
    }

    uint8_t adt[88] = {0};
    adt[0] = 1;
    memcpy(adt + 8, "river-battery-profile", sizeof("river-battery-profile"));
    adt[40] = 4;
    assert(river_adt_battery_profile_offset(adt, sizeof(adt)) == 44);
    for (size_t length = 0; length < 48; length++) {
        assert(river_adt_battery_profile_offset(adt, length) == 0);
    }
    adt[44] = RIVER_BATTERY_JG30_ATL;
    assert(river_adt_battery_profile_offset(adt, sizeof(adt)) == 0);
    adt[44] = 0;
    memcpy(adt + 48, adt + 8, 40);
    adt[0] = 2;
    assert(river_adt_battery_profile_offset(adt, sizeof(adt)) == 0);
    puts("River battery-profile handoff tests passed.");
}
