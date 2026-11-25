#ifndef RIVER_VENUS_POWER_DOMAIN_H
#define RIVER_VENUS_POWER_DOMAIN_H

#include <stdbool.h>
#include <stdint.h>

enum RiverVenusDomain { RiverVenusParent, RiverVenusCore0 };
enum RiverVenusWrite { RiverVenusWriteConfirmed, RiverVenusWriteUnchanged, RiverVenusWriteUnknown };
enum RiverVenusDomainState { RiverVenusDomainIdle, RiverVenusDomainOwned, RiverVenusDomainQuarantined };

/* Implemented by the serialized kernel provider, after its clock and bus
 * leases are held. No AP writes are allowed while another owner is active.
 */
struct RiverVenusDomainIO {
    bool (*ownsDependencies)(void *context, enum RiverVenusDomain domain);
    bool (*read)(void *context, enum RiverVenusDomain domain, uint32_t *value);
    enum RiverVenusWrite (*setCollapse)(void *context, enum RiverVenusDomain domain, uint32_t expected, bool collapsed);
    void (*waitUS)(void *context, unsigned delay);
};

bool RiverVenusDomainEnable(enum RiverVenusDomain domain, enum RiverVenusDomainState *state,
    const struct RiverVenusDomainIO *io, void *context);
/* The caller qualifies DMA, firmware and IRQ quiescence before release. */
bool RiverVenusDomainDisable(enum RiverVenusDomain domain, enum RiverVenusDomainState *state,
    const struct RiverVenusDomainIO *io, void *context, bool quiesced);

#endif
