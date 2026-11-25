/* Opt-in parent power-domain qualification with Venus firmware stopped. */
static int ri_venus_domain_probe_attempted;

static bool ri_venus_domain_probe_opted_in(unsigned operation)
{
    DTEntry root;
    const void *property;
    unsigned size;
    return SecureDTLookupEntry(NULL, "/", &root) == kSuccess &&
        SecureDTGetProperty(root, "river-venus-gdsc-test", &property, &size) == kSuccess &&
        size == sizeof(uint32_t) && *(const uint32_t *)property == operation;
}

static bool ri_venus_domain_probe_isolated(struct ri_venus_gcc_port *port)
{
    lck_mtx_assert(&ri_adsp_lock, LCK_MTX_ASSERT_OWNED);
    /* This experiment touches the parent GDSCR only. Both controller
     * roots and both interface branches must still be gated. */
    static const unsigned clocks[] = {0x1c, 0x2c, 0x20, 0x24};
    for (unsigned i = 0; i < sizeof(clocks) / sizeof(*clocks); i++) {
        uint32_t branch = ri_rd(port->gcc, clocks[i]);
        if ((branch & 0xf0000003) != 0x80000000) {
            return false;
        }
    }
    return ri_rd(port->gcc, 0x28) == 0x00222001;
}

static bool ri_venus_domain_probe_owner(struct ri_venus_gcc_port *port,
    enum RiverVenusDomain domain, bool branchesOff)
{
    return domain == RiverVenusParent && !branchesOff && ri_venus_floor_ready() &&
        ri_venus_domain_probe_isolated(port);
}

static int ri_venus_domain_probe_sysctl SYSCTL_HANDLER_ARGS
{
    if (!kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    uint32_t operation;
    if (!req->oldptr || req->oldlen < 256 || !req->newptr || req->newlen != sizeof(operation) ||
        SYSCTL_IN(req, &operation, sizeof(operation)) || (operation != 1 && operation != 2)) {
        return EINVAL;
    }
    if (!ri_venus_domain_probe_opted_in(operation)) {
        return ENOTSUP;
    }

    struct ri_venus_gcc_port port = {.verify = ri_venus_domain_probe_owner};
    struct RiverVenusDomainLease lease = {0};
    uint32_t before = 0, on_value = 0, after = 0;
    bool attempted = false;
    bool cycle = false;
    lck_mtx_lock(&ri_adsp_lock);
    bool eligible = !ri_venus_domain_probe_attempted && ri_venus_gcc_bind(&port) &&
        ri_venus_domain_probe_isolated(&port);
    if (eligible) {
        before = ri_rd(port.gcc, 0x18);
        eligible = before == 0x00222001;
    }
    if (operation == 2 && eligible) {
        ri_venus_floor_acquire();
    }
    unsigned attempts = ri_venus_floor_attempts, floor = ri_venus_floor_acks;
    if (ri_adsp_start.vote_attempts == 0xf && ri_adsp_start.vote_acks == 0xf) {
        floor = 0xf;
    }
    if (eligible && ri_venus_floor_ready() && ri_venus_domain_probe_isolated(&port) &&
        ri_venus_gcc_domain_read(&port, RiverVenusParent, &before) && before == 0x00222001) {
        ri_venus_domain_probe_attempted = 1;
        attempted = true;
        if (RiverVenusDomainEnable(RiverVenusParent, &lease, &ri_venus_domain_io, &port)) {
            on_value = ri_rd(port.gcc, 0x18);
            cycle = RiverVenusDomainDisable(RiverVenusParent, &lease, &ri_venus_domain_io, &port, true);
        }
        after = ri_rd(port.gcc, 0x18);
    }
    lck_mtx_unlock(&ri_adsp_lock);
    char result[256];
    snprintf(result, sizeof(result), "floor_attempts=%#x floor_ack=%#x attempted=%u before=%#x on=%#x after=%#x "
        "restored=%u phase=%u firmware_started=0", attempts, floor, attempted, before, on_value, after,
        attempted && cycle && after == before, (unsigned)lease.phase);
    return SYSCTL_OUT(req, result, strlen(result) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_venus_parent_gdsc_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 0, ri_venus_domain_probe_sysctl, "A", "Cycle the isolated Venus parent domain once");
