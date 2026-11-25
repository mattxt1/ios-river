#include "HFIStartup.h"

#include <string.h>

/* MSM8953 Motorola vidc_3x, vidc_hfi_helper.h and vidc_hfi.h. */
enum {
    CommandSystemInit = 0x00010001,
    CommandSystemGetProperty = 0x00010006,
    MessageSystemInitDone = 0x00020001,
    MessageSystemPropertyInfo = 0x0002000a,
    ArchitectureOX = 1,
    PropertySystemImageVersion = 6,
};

static uint32_t read_word(const uint8_t *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void write_word(uint8_t *p, uint32_t word)
{
    for (unsigned i = 0; i < 4; i++) {
        p[i] = (uint8_t)(word >> (8 * i));
    }
}

static bool header_is(const uint8_t *p, size_t length, size_t minimum, uint32_t type)
{
    return p && length >= minimum && length <= UINT32_MAX && length % 4 == 0 &&
        read_word(p) == length && read_word(p + 4) == type;
}

void RiverHFIEncodeInit(uint8_t command[static RiverHFIInitBytes])
{
    write_word(command, RiverHFIInitBytes);
    write_word(command + 4, CommandSystemInit);
    write_word(command + 8, ArchitectureOX);
}

void RiverHFIEncodeVersionRequest(uint8_t command[static RiverHFIVersionRequestBytes])
{
    write_word(command, RiverHFIVersionRequestBytes);
    write_word(command + 4, CommandSystemGetProperty);
    write_word(command + 8, 1);
    write_word(command + 12, PropertySystemImageVersion);
}

bool RiverHFIReadInit(const uint8_t *packet, size_t length, struct RiverHFIInitResponse *response)
{
    if (!response || !header_is(packet, length, 20, MessageSystemInitDone)) {
        return false;
    }
    uint32_t error = read_word(packet + 8);
    uint32_t count = read_word(packet + 12);
    if ((!error && !count) || count > (length - 16) / 4) {
        return false;
    }
    *response = (struct RiverHFIInitResponse){error, count};
    return true;
}

bool RiverHFIReadVersion(const uint8_t *packet, size_t length, char version[static RiverHFIVersionBytes + 1])
{
    if (!header_is(packet, length, 16 + RiverHFIVersionBytes, MessageSystemPropertyInfo) ||
        read_word(packet + 8) != 1 || read_word(packet + 12) != PropertySystemImageVersion) {
        return false;
    }
    char printable[RiverHFIVersionBytes + 1];
    bool hasText = false;
    for (size_t i = 0; i < RiverHFIVersionBytes; i++) {
        uint8_t c = packet[16 + i];
        if (c && (c < 0x20 || c > 0x7e)) {
            return false;
        }
        hasText |= c > 0x20;
        printable[i] = c ? (char)c : ' ';
    }
    if (!hasText) {
        return false;
    }
    printable[RiverHFIVersionBytes] = '\0';
    memcpy(version, printable, sizeof(printable));
    return true;
}
