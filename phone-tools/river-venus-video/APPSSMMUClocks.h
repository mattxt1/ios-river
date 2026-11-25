#ifndef RIVER_VENUS_APPS_SMMU_CLOCKS_H
#define RIVER_VENUS_APPS_SMMU_CLOCKS_H

#include <stdbool.h>
#include <stdint.h>

enum RiverSMMUClockRegister {
    RiverSMMUTBUStatus = 0x12014,
    RiverSMMUTCUStatus = 0x12018,
    RiverSMMUConfigStatus = 0x12038,
    RiverSMMUAPVote = 0x4500c,
};

enum RiverSMMUClockPhase {
    RiverSMMUClocksFresh, RiverSMMUClocksHeld, RiverSMMUClocksUncertain,
};

struct RiverSMMUClocks {
    enum RiverSMMUClockPhase phase;
    uint32_t initialVote, heldMask;
};

struct RiverSMMUClockIO {
    /* Only the boot's serialized AP GCC owner may access the vote word. */
    bool (*ownsVote)(void *);
    bool (*read)(void *, enum RiverSMMUClockRegister, uint32_t *);
    /* Compare under the same lock, then write only if it still matches. A
     * false result is ambiguous once requested and must not be retried. */
    bool (*replaceVote)(void *, uint32_t expected, uint32_t updated);
    void (*waitUS)(void *, unsigned);
};

/* Keep interface and TCU running. Include the Venus TBU only for a
 * planned decode. Inherited votes are preserved and acquired votes stay
 * held until reboot. Clock readiness does not qualify SMMU MMIO, the
 * global secure restore, context-bank ownership or DMA. */
bool RiverSMMUHoldClocks(struct RiverSMMUClocks *state, const struct RiverSMMUClockIO *io,
    void *context, bool tbu);

#endif
