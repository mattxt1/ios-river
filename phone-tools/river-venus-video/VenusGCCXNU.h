/* MSM8953 Venus GCC adapter. Place after the River MMIO primitives.
 * The owner supplies the serialized, scoped dependency proof. */
struct ri_venus_gcc_port {
    vm_offset_t gcc;
    bool (*verify)(struct ri_venus_gcc_port *port, enum RiverVenusDomain domain, bool branches_off);
};

static bool ri_venus_gcc_bind(struct ri_venus_gcc_port *port)
{
    port->gcc = ri_map(0x0184c000);
    return port->gcc != 0;
}

static void ri_venus_gcc_wait(void *context, unsigned us)
{
    (void)context;
    delay(us);
}

static bool ri_venus_gcc_owns(void *context, enum RiverVenusDomain domain)
{
    struct ri_venus_gcc_port *port = context;
    return port->gcc && port->verify && port->verify(port, domain, false);
}

static unsigned ri_venus_gcc_domain_offset(enum RiverVenusDomain domain)
{
    return domain == RiverVenusParent ? 0x18 : domain == RiverVenusCore0 ? 0x28 : 0;
}

static bool ri_venus_gcc_domain_read(void *context, enum RiverVenusDomain domain, uint32_t *value)
{
    struct ri_venus_gcc_port *port = context;
    unsigned offset = ri_venus_gcc_domain_offset(domain);
    if (!offset || !ri_venus_gcc_owns(context, domain)) {
        return false;
    }
    *value = ri_rd(port->gcc, offset);
    return true;
}

static enum RiverVenusWrite ri_venus_gcc_domain_set(void *context, enum RiverVenusDomain domain,
    uint32_t expected, uint32_t mask, uint32_t value)
{
    struct ri_venus_gcc_port *port = context;
    uint32_t actual;
    if ((mask != 1 && mask != 0x00fff000) || (value & ~mask) ||
        !ri_venus_gcc_domain_read(port, domain, &actual) || actual != expected || (actual & 6)) {
        return RiverVenusWriteUnchanged;
    }
    unsigned offset = ri_venus_gcc_domain_offset(domain);
    ri_wr(port->gcc, offset, (actual & ~mask) | value);
    return (ri_rd(port->gcc, offset) & mask) == value ? RiverVenusWriteConfirmed : RiverVenusWriteUnknown;
}

static const struct RiverVenusDomainIO ri_venus_domain_io = {
    .ownsDependencies = ri_venus_gcc_owns,
    .read = ri_venus_gcc_domain_read,
    .writeMasked = ri_venus_gcc_domain_set,
    .waitUS = ri_venus_gcc_wait,
};

static bool ri_venus_gcc_clock_ready(void *context)
{
    struct ri_venus_gcc_port *port = context;
    return port->gcc && port->verify && port->verify(port, RiverVenusParent, true) &&
        !(ri_rd(port->gcc, 0x1c) & 3) && !(ri_rd(port->gcc, 0x2c) & 3);
}

static bool ri_venus_gcc_clock_read(void *context, enum RiverVenusClockRegister reg, uint32_t *value)
{
    struct ri_venus_gcc_port *port = context;
    if ((unsigned)reg < RiverVenusClockCommand || (unsigned)reg > RiverVenusClockD || (reg & 3) ||
        !ri_venus_gcc_clock_ready(port)) {
        return false;
    }
    *value = ri_rd(port->gcc, reg - RiverVenusClockCommand);
    return true;
}

static enum RiverVenusWrite ri_venus_gcc_clock_write(void *context, enum RiverVenusClockRegister reg,
    uint32_t mask, uint32_t value)
{
    struct ri_venus_gcc_port *port = context;
    uint32_t permitted = reg == RiverVenusClockCommand ? 1 :
        reg == RiverVenusClockConfig ? 0x371f : reg == RiverVenusClockD ? RiverVenusClockDMask : UINT32_MAX;
    uint32_t actual;
    if (mask != permitted || (value & ~mask) || !ri_venus_gcc_clock_read(port, reg, &actual)) {
        return RiverVenusWriteUnchanged;
    }
    unsigned offset = reg - RiverVenusClockCommand;
    ri_wr(port->gcc, offset, (actual & ~mask) | value);
    /* The update bit is consumed by hardware. Completion is established by
     * the caller's bounded poll rather than a synchronous bit comparison. */
    return reg == RiverVenusClockCommand || (ri_rd(port->gcc, offset) & mask) == value ?
        RiverVenusWriteConfirmed : RiverVenusWriteUnknown;
}

static const struct RiverVenusClockIO ri_venus_clock_io = {
    .ready = ri_venus_gcc_clock_ready,
    .read = ri_venus_gcc_clock_read,
    .write = ri_venus_gcc_clock_write,
    .waitUS = ri_venus_gcc_wait,
};

enum ri_venus_branch { RI_VENUS_CORE, RI_VENUS_CORE0, RI_VENUS_AHB, RI_VENUS_AXI, RI_VENUS_BRANCHES };

static bool ri_venus_branch_status(uint32_t value, bool running)
{
    unsigned status = value >> 28;
    return running ? status == 0 || status == 2 : status == 8;
}

static enum RiverVenusWrite ri_venus_gcc_branch(struct ri_venus_gcc_port *port,
    enum ri_venus_branch branch, bool enable)
{
    static const unsigned offsets[RI_VENUS_BRANCHES] = {0x1c, 0x2c, 0x20, 0x24};
    if ((unsigned)branch >= RI_VENUS_BRANCHES || !ri_venus_gcc_owns(port,
            branch == RI_VENUS_CORE0 ? RiverVenusCore0 : RiverVenusParent)) {
        return RiverVenusWriteUnchanged;
    }
    unsigned off = offsets[branch];
    uint32_t current = ri_rd(port->gcc, off);
    if ((current & 3) != (enable ? 0 : 1) || !ri_venus_branch_status(current, !enable)) {
        return RiverVenusWriteUnchanged;
    }
    ri_wr(port->gcc, off, (current & ~1U) | enable);
    for (unsigned i = 0; i < 500; i++) {
        current = ri_rd(port->gcc, off);
        if ((current & 3) == (unsigned)enable && ri_venus_branch_status(current, enable)) {
            return RiverVenusWriteConfirmed;
        }
        delay(1);
    }
    return RiverVenusWriteUnknown;
}
