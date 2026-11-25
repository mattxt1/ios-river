#include "HFIBootPort.h"

enum {
    ControlInit = 0x000d2048,
    ControlStatus = 0x000d204c,
    HostToFirmwareSoftInterrupt = 0x000df018,
    Initialized = 1,
    ControlErrors = 0xfe,
    HostToFirmwareEvent = 0x8000,
    PollIterations = 100,
    PollMicroseconds = 750,
};

bool RiverHFIBootStart(struct RiverHFIBoot *boot, const struct RiverHFIBootPort *port,
    uint64_t iova, size_t mappedBytes)
{
    struct RiverHFIRegisterValue plan[RiverHFIRegionRegisterCount];
    uint32_t status;
    if (!boot || boot->state != RiverHFIBootCold || !port || !port->held ||
        !port->read || !port->write || !port->wait ||
        !RiverHFIPlanMemoryMap(iova, mappedBytes, plan) || !port->held(port->context) ||
        !port->read(port->context, ControlStatus, &status) || status) {
        return false;
    }

    boot->port = port;
    boot->state = RiverHFIBootStarting;
    for (unsigned i = 0; i < RiverHFIRegionRegisterCount; i++) {
        if (!port->held(port->context) || !port->write(port->context, plan[i].offset, plan[i].value)) {
            goto quarantine;
        }
    }
    if (!port->held(port->context) || !port->write(port->context, ControlInit, 1)) {
        goto quarantine;
    }
    for (unsigned i = 0; i < PollIterations; i++) {
        if (!port->held(port->context) || !port->read(port->context, ControlStatus, &status)) {
            break;
        }
        boot->lastControlStatus = status;
        if (status & ControlErrors) {
            break;
        }
        if (status & Initialized) {
            boot->state = RiverHFIBootReady;
            return true;
        }
        port->wait(port->context, PollMicroseconds);
    }

quarantine:
    boot->state = RiverHFIBootQuarantined;
    return false;
}

bool RiverHFIBootRing(void *context)
{
    struct RiverHFIBoot *boot = context;
    if (!boot || boot->state != RiverHFIBootReady || !boot->port) {
        return false;
    }
    const struct RiverHFIBootPort *port = boot->port;
    if (!port->held(port->context) ||
        !port->write(port->context, HostToFirmwareSoftInterrupt, HostToFirmwareEvent)) {
        boot->state = RiverHFIBootQuarantined;
        return false;
    }
    return true;
}
