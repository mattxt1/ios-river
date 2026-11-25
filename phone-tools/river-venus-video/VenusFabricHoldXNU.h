/* Include after the existing shared RPM transport and VenusFabricHold.c.
 * No entry point. The caller must already own ri_rpm_lock and the fixed
 * resources for this same-boot source profile. */
struct ri_venus_fabric_hold_port {
    vm_offset_t smem, aux, ipc;
    bool (*owns)(struct ri_venus_fabric_hold_port *);
};

static bool
ri_venus_fabric_hold_qualified(void *context)
{
    struct ri_venus_fabric_hold_port *port = context;
    lck_mtx_assert(&ri_rpm_lock, LCK_MTX_ASSERT_OWNED);
    return port && port->smem && port->aux && port->ipc && port->owns && port->owns(port) &&
        ri_rpm_channel.ready && ri_rpm_layout(port->smem);
}

static struct RiverFabricRateReply
ri_venus_fabric_hold_request(void *context, enum RiverFabricRateTarget target, enum RiverFabricRateContext set,
    uint32_t khz)
{
    struct ri_venus_fabric_hold_port *port = context;
    const uint32_t type = target == RiverFabricSYSMMNOC ? 0x316b6c63 : 0x326b6c63;
    const uint32_t resource = target == RiverFabricSYSMMNOC ? 2 : 0;
    uint32_t id = 0;
    if ((target != RiverFabricSYSMMNOC && target != RiverFabricBIMC) ||
        (set != RiverFabricActive && set != RiverFabricDual) || khz != RiverFabricStockHandoffKHz ||
        !ri_venus_fabric_hold_qualified(port)) {
        return (struct RiverFabricRateReply){RiverFabricRateNotSent, 0};
    }
    const struct ri_rpm_kv rate = {0x007a484b, khz};
    const int response = ri_rpm_request_locked(port->aux, port->ipc, false, set, type, resource, &rate, 1, &id);
    return (struct RiverFabricRateReply){
        !id ? RiverFabricRateNotSent : response == RI_RPM_REPLY_ACK ? RiverFabricRateAcked : RiverFabricRateUncertain, id};
}

static const struct RiverFabricHoldIO ri_venus_fabric_hold_io = {
    .qualified = ri_venus_fabric_hold_qualified,
    .request = ri_venus_fabric_hold_request,
};
