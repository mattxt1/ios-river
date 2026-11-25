/* Fixed XNU PMI632 CHGR backend. The policy owner must hold ri_power_busy
 * while constructing and using this port. This header adds no user entry. */
struct ri_chgr_port {
    struct ri_wdog_probe *platform;
    vm_offset_t channel;
    uint32_t owner;
    const struct river_charge_permit *permit;
    bool (*verify_source)(struct ri_chgr_port *port, const struct river_charge_permit *permit);
    bool (*verify_cutoff)(struct ri_chgr_port *port, const struct river_charge_permit *permit);
};

static bool
ri_chgr_port_valid(const struct ri_chgr_port *port)
{
    if (!port->channel || !port->platform || !port->platform->routed ||
        !__atomic_load_n(&ri_power_busy, __ATOMIC_ACQUIRE) || !ri_wdog_route_valid(port->platform)) {
        return false;
    }
    unsigned apid = port->platform->apid[RI_WDOG_CHGR];
    return ri_rd(port->platform->cnfg, 0x700 + 4 * apid) == port->owner;
}

static bool
ri_chgr_port_bind(struct ri_chgr_port *port, struct ri_wdog_probe *platform)
{
    if (!__atomic_load_n(&ri_power_busy, __ATOMIC_ACQUIRE) || !platform->routed ||
        !ri_wdog_route_valid(platform) || !ri_wdog_disabled(platform)) {
        return false;
    }
    unsigned apid = platform->apid[RI_WDOG_CHGR];
    uint32_t owner = ri_rd(platform->cnfg, 0x700 + 4 * apid);
    if (owner & 7) {
        return false;
    }
    port->platform = platform;
    port->owner = owner;
    port->channel = ri_map(0x02400000 + apid * 0x8000);
    return ri_chgr_port_valid(port);
}

static bool
ri_chgr_port_read(void *context, enum river_chgr_reg reg, uint8_t *value)
{
    struct ri_chgr_port *port = context;
    uint32_t data;
    if ((reg != RIVER_CHGR_STATUS && reg != RIVER_CHGR_ENABLE && reg != RIVER_CHGR_FCC && reg != RIVER_CHGR_FV) ||
        !ri_chgr_port_valid(port) || !ri_wdog_sample(port->platform, RI_WDOG_CHGR, reg, &data)) {
        return false;
    }
    *value = data;
    return true;
}

static bool
ri_chgr_source_current(void *context, const struct river_charge_permit *permit)
{
    struct ri_chgr_port *port = context;
    return permit && port->permit == permit && port->verify_source && ri_chgr_port_valid(port) &&
        port->verify_source(port, permit);
}

static bool
ri_chgr_cutoff_current(void *context, const struct river_charge_permit *permit)
{
    struct ri_chgr_port *port = context;
    return permit && port->permit == permit && port->verify_cutoff && ri_chgr_port_valid(port) &&
        port->verify_cutoff(port, permit);
}

static bool
ri_chgr_inputs_locked(struct ri_chgr_port *port, bool *timeout)
{
    const vm_offset_t *offsets = port->platform->observer;
    uint32_t path, typec, usb;
    return ri_spmi_read_locked(offsets[RI_WDOG_DCDC], 0x0b, 1, &path, timeout) && (path & 0x59) == 0x11 &&
        ri_spmi_read_locked(offsets[RI_WDOG_TYPEC], 0x0b, 1, &typec, timeout) && (typec & 0xd1) == 1 &&
        ri_spmi_read_locked(offsets[RI_WDOG_USBIN], 0x10, 1, &usb, timeout) && (usb & 0x1c) == 0x10;
}

static bool
ri_chgr_port_write(void *context, enum river_chgr_reg reg, uint8_t mask, uint8_t value)
{
    struct ri_chgr_port *port = context;
    bool command = reg == RIVER_CHGR_ENABLE && mask == 1 && value <= 1;
    bool limits = (reg == RIVER_CHGR_FCC || reg == RIVER_CHGR_FV) && mask == 0xff;
    if ((!command && !limits) || !ri_chgr_port_valid(port)) {
        return false;
    }
    if (limits && !ri_wdog_disabled(port->platform)) {
        return false;
    }
    if (command && value && (!ri_wdog_disabled(port->platform) ||
        !ri_chgr_source_current(port, port->permit) || !ri_chgr_cutoff_current(port, port->permit))) {
        return false;
    }
    if (!ri_spmi_acquire()) {
        return false;
    }
    uint32_t original = 0;
    bool timeout = false;
    bool result = ri_chgr_port_valid(port) &&
        (!(command && value) || ri_chgr_inputs_locked(port, &timeout)) &&
        ri_spmi_read_locked(port->platform->observer[RI_WDOG_CHGR], reg, 1, &original, &timeout) &&
        (!(command && value) || !(original & 1)) &&
        ri_spmi_write_locked(port->channel, reg, (original & ~mask) | value, &timeout);
    ri_spmi_release(timeout);
    return result;
}

static const struct river_chgr_io ri_chgr_port_io = {
    .read = ri_chgr_port_read,
    .write = ri_chgr_port_write,
    .sample_current = ri_chgr_source_current,
    .cutoff_current = ri_chgr_cutoff_current,
};
