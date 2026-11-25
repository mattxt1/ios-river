#ifndef RIVER_VENUS_HFI_STARTUP_H
#define RIVER_VENUS_HFI_STARTUP_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { RiverHFIInitBytes = 12, RiverHFIVersionRequestBytes = 16, RiverHFIVersionBytes = 128 };

struct RiverHFIInitResponse {
    uint32_t error;
    uint32_t propertyCount;
};

void RiverHFIEncodeInit(uint8_t command[static RiverHFIInitBytes]);
void RiverHFIEncodeVersionRequest(uint8_t command[static RiverHFIVersionRequestBytes]);
/* A valid response can report a nonzero firmware error. Properties remain
 * opaque here; a successful return cannot authorize a decoder session.
 */
bool RiverHFIReadInit(const uint8_t *packet, size_t length, struct RiverHFIInitResponse *response);
bool RiverHFIReadVersion(const uint8_t *packet, size_t length, char version[static RiverHFIVersionBytes + 1]);

#endif
