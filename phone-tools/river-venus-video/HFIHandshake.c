#include "HFIHandshake.h"

enum { HandshakeWindowMS = 1000, FirmwareMaximumPacketBytes = 1024 };

static enum RiverHFIHandshakeState quarantine(struct RiverHFIHandshake *state)
{
    state->state = RiverHFIHandshakeQuarantined;
    return state->state;
}

enum RiverHFIHandshakeState RiverHFIHandshakeStep(struct RiverHFIHandshake *state,
    struct RiverHFITransport *transport, uint64_t monotonicMS)
{
    if (!state) {
        return RiverHFIHandshakeQuarantined;
    }
    if (state->state == RiverHFIHandshakeReady || state->state == RiverHFIHandshakeQuarantined) {
        return state->state;
    }
    if (!transport || (unsigned)state->state > RiverHFIHandshakeQuarantined) {
        return quarantine(state);
    }
    if (state->state == RiverHFIHandshakeFresh) {
        if (monotonicMS > UINT64_MAX - HandshakeWindowMS) {
            return quarantine(state);
        }
        state->deadlineMS = monotonicMS + HandshakeWindowMS;
        state->previousMS = monotonicMS;
        state->state = RiverHFIHandshakeSendInit;
    }
    if (monotonicMS >= state->deadlineMS || monotonicMS < state->previousMS) {
        return quarantine(state);
    }
    state->previousMS = monotonicMS;
    if (state->state == RiverHFIHandshakeSendInit || state->state == RiverHFIHandshakeSendVersion) {
        uint8_t packet[RiverHFIVersionRequestBytes];
        bool initial = state->state == RiverHFIHandshakeSendInit;
        if (initial) {
            RiverHFIEncodeInit(packet);
        } else {
            RiverHFIEncodeVersionRequest(packet);
        }
        enum RiverHFITransportResult status = RiverHFITransportSend(transport, packet,
            initial ? RiverHFIInitBytes : RiverHFIVersionRequestBytes);
        if (status == RiverHFITransportOK) {
            state->state = initial ? RiverHFIHandshakeWaitInit : RiverHFIHandshakeWaitVersion;
        } else if (status != RiverHFITransportFull) {
            return quarantine(state);
        }
        return state->state;
    }

    uint8_t packet[FirmwareMaximumPacketBytes];
    size_t size;
    enum RiverHFITransportResult status = RiverHFITransportReceive(transport, packet, sizeof(packet), &size);
    if (status == RiverHFITransportEmpty) {
        return state->state;
    }
    if (status != RiverHFITransportOK) {
        return quarantine(state);
    }
    /* A stock, argument-free SYS_IDLE notification can interleave. */
    if (size == 8 && packet[4] == 8 && packet[5] == 0 && packet[6] == 2 && packet[7] == 0) {
        return state->state;
    }
    if (state->state == RiverHFIHandshakeWaitInit) {
        if (!RiverHFIReadInit(packet, size, &state->init) || state->init.error) {
            return quarantine(state);
        }
        state->state = RiverHFIHandshakeSendVersion;
    } else if (RiverHFIReadVersion(packet, size, state->version)) {
        state->state = RiverHFIHandshakeReady;
    } else {
        return quarantine(state);
    }
    return state->state;
}
