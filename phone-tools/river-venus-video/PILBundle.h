#ifndef RIVER_VENUS_PIL_BUNDLE_H
#define RIVER_VENUS_PIL_BUNDLE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { RiverVenusPILImageBytes = 0x500000, RiverVenusPILBundleFiles = 4 };

struct RiverVenusPILInput {
    const uint8_t *bytes;
    size_t length;
};

/* Exact stock retail MDT followed by b02, b03, and b04. Preserve the MDT
 * separate from relocated splits. The output is a private CPU-side buffer
 * and has no device mapping, PAS authentication, or execution effect. */
bool RiverVenusPackPILImage(const struct RiverVenusPILInput inputs[RiverVenusPILBundleFiles],
    uint8_t *output, size_t outputBytes);

#endif
