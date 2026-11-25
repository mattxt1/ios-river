/* Include after the River MMIO primitives and APPSSMMUClocks.c. The
 * controller owns the permanent GCC mappings and holds its vote lock
 * across the full lease acquisition. This adapter never maps the SMMU. */
struct ri_venus_apps_clock_port {
    vm_offset_t branches;
    vm_offset_t vote;
    bool (*owns)(struct ri_venus_apps_clock_port *);
};

static bool
ri_venus_apps_clock_owns(void *context)
{
    struct ri_venus_apps_clock_port *port = context;
    return port && port->branches && port->vote && port->owns && port->owns(port);
}

static bool
ri_venus_apps_clock_read(void *context, enum RiverSMMUClockRegister reg, uint32_t *value)
{
    struct ri_venus_apps_clock_port *port = context;
    if (!value || !ri_venus_apps_clock_owns(port)) {
        return false;
    }
    switch (reg) {
    case RiverSMMUAPVote:
        /* 16 KiB Device mappings based at 0x01844000 and 0x01810000. */
        *value = ri_rd(port->vote, RiverSMMUAPVote - 0x44000);
        return true;
    case RiverSMMUTBUStatus:
    case RiverSMMUTCUStatus:
    case RiverSMMUConfigStatus:
        *value = ri_rd(port->branches, reg - 0x10000);
        return true;
    default:
        return false;
    }
}

static bool
ri_venus_apps_clock_replace(void *context, uint32_t original, uint32_t updated)
{
    struct ri_venus_apps_clock_port *port = context;
    const uint32_t difference = original ^ updated;
    uint32_t before, after;
    if (!difference || (difference & ~0x1022u) || (updated & original) != original ||
        !ri_venus_apps_clock_read(port, RiverSMMUAPVote, &before) || before != original) {
        return false;
    }
    ri_wr(port->vote, RiverSMMUAPVote - 0x44000, updated);
    return ri_venus_apps_clock_read(port, RiverSMMUAPVote, &after) && after == updated;
}

static void
ri_venus_apps_clock_wait(void *context, unsigned us)
{
    (void)context;
    delay(us);
}

static const struct RiverSMMUClockIO ri_venus_apps_clock_io = {
    .ownsVote = ri_venus_apps_clock_owns,
    .read = ri_venus_apps_clock_read,
    .replaceVote = ri_venus_apps_clock_replace,
    .waitUS = ri_venus_apps_clock_wait,
};
