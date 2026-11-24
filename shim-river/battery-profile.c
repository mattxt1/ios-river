#include "battery-profile.h"

enum {
    FDT_BEGIN_NODE = 1,
    FDT_END_NODE = 2,
    FDT_PROP = 3,
    FDT_NOP = 4,
    FDT_END = 9,
};

static uint32_t
be32(const volatile uint8_t *bytes)
{
    return (uint32_t)bytes[0] << 24 | (uint32_t)bytes[1] << 16 |
        (uint32_t)bytes[2] << 8 | bytes[3];
}

static uint32_t
le32(const volatile uint8_t *bytes)
{
    return (uint32_t)bytes[3] << 24 | (uint32_t)bytes[2] << 16 |
        (uint32_t)bytes[1] << 8 | bytes[0];
}

static size_t
string_end(const volatile uint8_t *bytes, size_t room)
{
    for (size_t i = 0; i < room; i++) {
        if (bytes[i] == 0) {
            return i;
        }
    }
    return room;
}

static int
same_string(const volatile uint8_t *bytes, size_t room, const char *expected)
{
    for (size_t i = 0; i < room; i++) {
        if (bytes[i] != (uint8_t)expected[i]) {
            return 0;
        }
        if (bytes[i] == 0) {
            return 1;
        }
    }
    return 0;
}

static enum river_battery_profile
profile_from_value(const volatile uint8_t *bytes, size_t size)
{
    const char prefix[] = "SB18C3400";
    const size_t prefix_size = sizeof(prefix) - 1;
    size_t length = string_end(bytes, size);
    if (length == size || length + 1 != size) {
        return RIVER_BATTERY_UNKNOWN;
    }
    /* Match only within the window used by Motorola's profile selector. */
    if (length > 32) {
        length = 32;
    }
    enum river_battery_profile result = RIVER_BATTERY_UNKNOWN;
    for (size_t i = 0; i + prefix_size < length; i++) {
        size_t common = 0;
        while (common < prefix_size && bytes[i + common] == (uint8_t)prefix[common]) {
            common++;
        }
        if (common != prefix_size) {
            continue;
        }
        uint8_t last = bytes[i + common];
        enum river_battery_profile found = RIVER_BATTERY_UNKNOWN;
        if (last == '4') {
            found = RIVER_BATTERY_JG30_ATL;
        } else if (last == '5') {
            found = RIVER_BATTERY_JG30_SCUD;
        }
        if (found && result && found != result) {
            return RIVER_BATTERY_UNKNOWN;
        }
        if (found) {
            result = found;
        }
    }
    return result;
}

enum river_battery_profile
river_fdt_battery_profile(const volatile uint8_t *fdt, size_t available)
{
    if (available < 40 || be32(fdt) != 0xd00dfeed || be32(fdt + 20) < 17) {
        return RIVER_BATTERY_UNKNOWN;
    }
    size_t total = be32(fdt + 4);
    size_t cursor = be32(fdt + 8);
    size_t strings = be32(fdt + 12);
    size_t string_size = be32(fdt + 32);
    size_t structure_size = be32(fdt + 36);
    if (total > available || cursor < 40 || strings < 40 || cursor > total || strings > total ||
        cursor % 4 || structure_size > total - cursor || string_size > total - strings) {
        return RIVER_BATTERY_UNKNOWN;
    }
    size_t end = cursor + structure_size;
    if (cursor < strings + string_size && strings < end) {
        return RIVER_BATTERY_UNKNOWN;
    }

    unsigned depth = 0;
    int seen_root = 0;
    int chosen = 0;
    int seen_chosen = 0;
    int seen_id = 0;
    enum river_battery_profile result = RIVER_BATTERY_UNKNOWN;
    while (end - cursor >= 4) {
        uint32_t token = be32(fdt + cursor);
        cursor += 4;
        switch (token) {
        case FDT_BEGIN_NODE: {
            size_t length = string_end(fdt + cursor, end - cursor);
            size_t next = (length + 4) & ~(size_t)3;
            if (length == end - cursor || next > end - cursor ||
                (depth == 0 && (seen_root || length != 0))) {
                return RIVER_BATTERY_UNKNOWN;
            }
            if (depth == 0) {
                seen_root = 1;
            } else if (depth == 1 && same_string(fdt + cursor, length + 1, "chosen")) {
                if (seen_chosen) {
                    return RIVER_BATTERY_UNKNOWN;
                }
                chosen = seen_chosen = 1;
            }
            cursor += next;
            depth++;
            break;
        }
        case FDT_END_NODE:
            if (depth == 0) {
                return RIVER_BATTERY_UNKNOWN;
            }
            if (depth == 2) {
                chosen = 0;
            }
            depth--;
            break;
        case FDT_PROP: {
            if (depth == 0 || end - cursor < 8) {
                return RIVER_BATTERY_UNKNOWN;
            }
            size_t length = be32(fdt + cursor);
            size_t name_offset = be32(fdt + cursor + 4);
            cursor += 8;
            size_t next = (length + 3) & ~(size_t)3;
            if (next > end - cursor || name_offset >= string_size) {
                return RIVER_BATTERY_UNKNOWN;
            }
            if (chosen && depth == 2 && same_string(fdt + strings + name_offset,
                    string_size - name_offset, "mmi,battid")) {
                if (seen_id) {
                    return RIVER_BATTERY_UNKNOWN;
                }
                seen_id = 1;
                result = profile_from_value(fdt + cursor, length);
            }
            cursor += next;
            break;
        }
        case FDT_NOP:
            break;
        case FDT_END:
            return depth == 0 && seen_root && cursor == end ? result : RIVER_BATTERY_UNKNOWN;
        default:
            return RIVER_BATTERY_UNKNOWN;
        }
    }
    return RIVER_BATTERY_UNKNOWN;
}

size_t
river_adt_battery_profile_offset(const volatile uint8_t *adt, size_t available)
{
    if (available < 8) {
        return 0;
    }
    size_t properties = le32(adt);
    size_t cursor = 8;
    size_t found = 0;
    for (size_t i = 0; i < properties; i++) {
        if (available - cursor < 36) {
            return 0;
        }
        int matches = same_string(adt + cursor, 32, "river-battery-profile");
        uint32_t tagged_size = le32(adt + cursor + 32);
        size_t length = tagged_size & 0x7fffffff;
        cursor += 36;
        size_t next = (length + 3) & ~(size_t)3;
        if (next > available - cursor) {
            return 0;
        }
        if (matches) {
            if (found || tagged_size != 4 || le32(adt + cursor) != RIVER_BATTERY_UNKNOWN) {
                return 0;
            }
            found = cursor;
        }
        cursor += next;
    }
    return found;
}
