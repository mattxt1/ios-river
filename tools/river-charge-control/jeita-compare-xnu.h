/* One fixed hard-hot comparator experiment with the charger disabled. */
static bool ri_jeita_compare_consumed;

static bool
ri_jeita_comparator_read_locked(struct ri_chgr_port *port, struct river_jeita_context *result, bool *timeout)
{
    if (!ri_chgr_port_valid(port)) {
        return false;
    }
    vm_offset_t bank = port->platform->observer[RI_WDOG_CHGR];
    static const unsigned offsets[] = {0x42, 0x06, 0x0d, 0x90, 0x98, 0x99, 0x9a, 0x9b};
    uint32_t values[8];
    for (unsigned i = 0; i < sizeof(offsets) / sizeof(*offsets); i++) {
        if (!ri_spmi_read_locked(bank, offsets[i], 1, &values[i], timeout) ||
            (i == 0 && values[i] != 0)) {
            return false;
        }
    }
    uint8_t charge_state = values[1] & 7;
    if (charge_state != 0 && charge_state != 6 && charge_state != 7) {
        return false;
    }
    uint32_t command;
    if (!ri_spmi_read_locked(bank, 0x42, 1, &command, timeout) || command != 0 ||
        !ri_chgr_port_valid(port)) {
        return false;
    }
    *result = (struct river_jeita_context){
        .hot = (values[4] << 8) | values[5], .cold = (values[6] << 8) | values[7],
        .status = values[2], .cfg = values[3], .charge_state = charge_state,
    };
    return true;
}

static bool
ri_jeita_comparator_sample(void *context, struct river_jeita_context *result)
{
    if (!ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    bool ok = ri_jeita_comparator_read_locked(context, result, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static bool
ri_jeita_comparator_set(void *context, uint16_t expected, uint16_t target)
{
    bool tighten = expected == RiverJeitaHotInherited && target == RiverJeitaHotTest;
    bool restore = expected == RiverJeitaHotTest && target == RiverJeitaHotInherited;
    if ((!tighten && !restore) || !ri_spmi_acquire()) {
        return false;
    }
    struct ri_chgr_port *port = context;
    bool timeout = false;
    struct river_jeita_context state;
    bool ok = ri_jeita_comparator_read_locked(port, &state, &timeout) &&
        state.hot == expected && state.cold == RiverJeitaColdInherited && state.cfg == 0 &&
        (!tighten || (state.charge_state == 7 && !(state.status & 0x3f))) &&
        ri_spmi_write_locked(port->channel, 0x98, target >> 8, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static void
ri_jeita_comparator_wait(void *context)
{
    (void)context;
    delay(20000);
}

static void
ri_jeita_comparator_unmap(struct ri_wdog_probe *platform, const struct ri_chgr_port *port)
{
    if (port->channel) {
        ml_io_unmap(port->channel, 0x4000);
    }
    if (platform->writer) {
        ml_io_unmap(platform->writer, 0x4000);
    }
    for (unsigned i = 0; i < RI_WDOG_BANKS; i++) {
        if (platform->observer[i]) {
            ml_io_unmap(platform->observer[i], 0x4000);
        }
    }
    if (platform->cnfg) {
        ml_io_unmap(platform->cnfg - 0x2000, 0x4000);
    }
    if (platform->core) {
        ml_io_unmap(platform->core - 0x3000, 0x4000);
    }
}

static int
ri_jeita_compare_sysctl SYSCTL_HANDLER_ARGS
{
    if (!kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    uint32_t operation;
    if (!req->oldptr || req->oldlen < 256 || !req->newptr || req->newlen != sizeof(operation) ||
        SYSCTL_IN(req, &operation, sizeof(operation)) || operation != 1) {
        return EINVAL;
    }
    DTEntry root;
    const void *property;
    unsigned size;
    if (SecureDTLookupEntry(NULL, "/", &root) != kSuccess ||
        SecureDTGetProperty(root, "river-jeita-compare", &property, &size) != kSuccess ||
        size != sizeof(uint32_t) || *(const uint32_t *)property != 1 ||
        !__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
        return ENOTSUP;
    }
    int expected = 0;
    if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return EBUSY;
    }
    struct river_jeita_result result = {0};
    bool consumed = ri_jeita_compare_consumed;
    if (!consumed) {
        ri_jeita_compare_consumed = true;
        struct ri_wdog_probe platform = {0};
        struct ri_chgr_port port = {0};
        platform.routed = ri_wdog_route(&platform);
        if (platform.routed && ri_chgr_port_bind(&port, &platform)) {
            const struct river_jeita_backend backend = {
                ri_jeita_comparator_sample, ri_jeita_comparator_set, ri_jeita_comparator_wait,
            };
            result = river_jeita_compare(&backend, &port);
        }
        ri_jeita_comparator_unmap(&platform, &port);
    }
    __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    char output[256];
    snprintf(output, sizeof(output), "consumed=%u attempted=%u acknowledged=%u asserted=%u "
        "restored=%u cleared=%u baseline=%#x asserted_status=%#x final_status=%#x "
        "charge_enable_writes=0 cutoff_verified=0", consumed, result.attempted, result.acknowledged,
        result.asserted, result.restored, result.cleared, result.baseline, result.asserted_status, result.final_status);
    return SYSCTL_OUT(req, output, strlen(output) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_charge_jeita_compare, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 0, ri_jeita_compare_sysctl, "A", "Qualify one PMI632 comparator response with charging disabled");
