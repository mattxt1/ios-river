#ifndef RIVER_VENUS_CLOCK_H
#define RIVER_VENUS_CLOCK_H

#include "VenusPowerDomain.h"

enum RiverVenusClockRegister {
    RiverVenusClockCommand = 0x4c000,
    RiverVenusClockConfig = 0x4c004,
    RiverVenusClockM = 0x4c008,
    RiverVenusClockN = 0x4c00c,
    RiverVenusClockD = 0x4c010,
};
enum { RiverVenusClockDMask = 0xffff };

struct RiverVenusClockIO {
    /* Require exclusive RCG, both child clocks disabled, stock GPLL0 at
     * 800 MHz and the verified low-SVS voltage floor under a shared lease. */
    bool (*ready)(void *context);
    bool (*read)(void *context, enum RiverVenusClockRegister reg, uint32_t *value);
    enum RiverVenusWrite (*write)(void *context, enum RiverVenusClockRegister reg, uint32_t mask, uint32_t value);
    void (*waitUS)(void *context, unsigned delay);
};

struct RiverVenusClockState {
    uint32_t original[4];
    enum RiverVenusDomainState phase;
};

bool RiverVenusClockConfigure(struct RiverVenusClockState *state, const struct RiverVenusClockIO *io, void *context);
bool RiverVenusClockRestore(struct RiverVenusClockState *state, const struct RiverVenusClockIO *io, void *context);

#endif
