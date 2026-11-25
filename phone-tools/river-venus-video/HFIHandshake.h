#ifndef RIVER_VENUS_HFI_HANDSHAKE_H
#define RIVER_VENUS_HFI_HANDSHAKE_H

#include "HFIStartup.h"
#include "HFITransport.h"

enum RiverHFIHandshakeState {
    RiverHFIHandshakeFresh, RiverHFIHandshakeSendInit, RiverHFIHandshakeWaitInit,
    RiverHFIHandshakeSendVersion, RiverHFIHandshakeWaitVersion,
    RiverHFIHandshakeReady, RiverHFIHandshakeQuarantined,
};

struct RiverHFIHandshake {
    enum RiverHFIHandshakeState state;
    uint64_t deadlineMS, previousMS;
    struct RiverHFIInitResponse init;
    char version[RiverHFIVersionBytes + 1];
};

/* Advance one bounded synchronous send or receive on a ready firmware port.
 * A full queue can be retried because the transport has not published the
 * command. Once published, a command is never resent. Timeout, malformed
 * reply and ownership loss retain the mapping for separately proved shutdown.
 * A completed handshake does not qualify decode capabilities or DMA use. */
enum RiverHFIHandshakeState RiverHFIHandshakeStep(struct RiverHFIHandshake *state,
    struct RiverHFITransport *transport, uint64_t monotonicMS);

#endif
