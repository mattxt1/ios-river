/* One opt-in watchdog qualification while the charger remains disabled. */
enum ri_wdog_bank { RI_WDOG_REVID, RI_WDOG_CHGR, RI_WDOG_DCDC, RI_WDOG_USBIN,
    RI_WDOG_TYPEC, RI_WDOG_MISC, RI_WDOG_BANKS };
static const unsigned ri_wdog_ppid[RI_WDOG_BANKS] = {0x201, 0x210, 0x211, 0x213, 0x215, 0x216};

struct ri_wdog_probe {
    vm_offset_t core;
    vm_offset_t cnfg;
    vm_offset_t writer;
    vm_offset_t observer[RI_WDOG_BANKS];
    unsigned apid[RI_WDOG_BANKS];
    uint32_t owner;
    struct river_wdog state;
    bool routed;
    bool route_attempted;
    bool attempted;
    bool pet_attempted;
    unsigned preparing;
};

static struct ri_wdog_probe ri_wdog_probe;

static bool
ri_wdog_route_valid(struct ri_wdog_probe *probe)
{
    if (!probe->writer || ri_rd(probe->core, 0) != 0x20010000 ||
        ri_rd(probe->cnfg, 0x700 + 4 * probe->apid[RI_WDOG_MISC]) != probe->owner) {
        return false;
    }
    for (unsigned i = 0; i < RI_WDOG_BANKS; i++) {
        if (((ri_rd(probe->core, 0x800 + 4 * probe->apid[i]) >> 8) & 0xfff) != ri_wdog_ppid[i]) {
            return false;
        }
    }
    return true;
}

static bool
ri_wdog_route(struct ri_wdog_probe *probe)
{
    probe->core = ri_map(0x0200f000);
    probe->cnfg = ri_map(0x0200a000);
    if (!probe->core || !probe->cnfg || ri_rd(probe->core, 0) != 0x20010000) {
        return false;
    }
    unsigned matches[RI_WDOG_BANKS] = {0};
    for (unsigned entry = 0; entry < 512; entry++) {
        unsigned ppid = (ri_rd(probe->core, 0x800 + 4 * entry) >> 8) & 0xfff;
        for (unsigned i = 0; i < RI_WDOG_BANKS; i++) {
            if (ppid == ri_wdog_ppid[i]) {
                matches[i]++;
                probe->apid[i] = entry;
            }
        }
    }
    for (unsigned i = 0; i < RI_WDOG_BANKS; i++) {
        if (matches[i] != 1 || probe->apid[i] >= 256) {
            return false;
        }
        probe->observer[i] = ri_map(0x02c00000 + 0x8000 * probe->apid[i]);
        if (!probe->observer[i]) {
            return false;
        }
    }
    uint32_t type, subtype;
    if (!ri_power_read(probe->observer[RI_WDOG_REVID], 0x04, 1, &type) || type != 0x51 ||
        !ri_power_read(probe->observer[RI_WDOG_REVID], 0x05, 1, &subtype) || subtype != 0x25) {
        return false;
    }
    unsigned apid = probe->apid[RI_WDOG_MISC];
    probe->owner = ri_rd(probe->cnfg, 0x700 + 4 * apid);
    if (probe->owner & 7) {
        return false;
    }
    probe->writer = ri_map(0x02400000 + 0x8000 * apid);
    return ri_wdog_route_valid(probe);
}

static bool
ri_wdog_sample(struct ri_wdog_probe *probe, unsigned bank, unsigned reg, uint32_t *value)
{
    return ri_wdog_route_valid(probe) && ri_power_read(probe->observer[bank], reg, 1, value);
}

static bool
ri_wdog_disabled(void *context)
{
    struct ri_wdog_probe *probe = context;
    uint32_t cmd, state;
    return ri_wdog_sample(probe, RI_WDOG_CHGR, 0x42, &cmd) && !(cmd & 1) &&
        ri_wdog_sample(probe, RI_WDOG_CHGR, 0x06, &state) && (state & 7) == 7;
}

static bool
ri_wdog_source(void *context)
{
    struct ri_wdog_probe *probe = context;
    uint32_t path, typec, usb;
    if (!ri_wdog_sample(probe, RI_WDOG_DCDC, 0x0b, &path) ||
        !ri_wdog_sample(probe, RI_WDOG_USBIN, 0x10, &usb) ||
        !ri_wdog_sample(probe, RI_WDOG_TYPEC, 0x0b, &typec) || !ri_wdog_disabled(probe)) {
        return false;
    }
    if (probe->preparing == 3) {
        return (path & 0x59) == 0x11 && (usb & 0x1c) == 0x10 && (typec & 0xd1) == 1;
    }
    /* The input selector can retain USBIN after its source stops being valid. */
    return probe->preparing == 1 && !(path & 1) && !(usb & 0x10) && !(typec & 1);
}

static bool
ri_wdog_read(void *context, enum river_wdog_register reg, uint8_t *value)
{
    uint32_t raw;
    if ((reg != RIVER_WDOG_ENABLE && reg != RIVER_WDOG_TIMING) ||
        !ri_wdog_sample(context, RI_WDOG_MISC, reg, &raw)) {
        return false;
    }
    *value = raw;
    return true;
}

static bool
ri_wdog_write(void *context, enum river_wdog_register reg, uint8_t mask, uint8_t value)
{
    struct ri_wdog_probe *probe = context;
    if ((reg != RIVER_WDOG_ENABLE || mask != 0xc2) && (reg != RIVER_WDOG_TIMING || mask != 0x8f)) {
        return false;
    }
    if ((value & ~mask) || !(probe->preparing ? ri_wdog_source(probe) : ri_wdog_disabled(probe)) ||
        !ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    uint32_t old = 0;
    bool ok = ri_wdog_route_valid(probe) &&
        ri_spmi_read_locked(probe->observer[RI_WDOG_MISC], reg, 1, &old, &timeout) &&
        ri_spmi_write_locked(probe->writer, reg, (old & ~mask) | value, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static const struct river_wdog_backend ri_wdog_io = {
    .read = ri_wdog_read,
    .write_masked = ri_wdog_write,
    .verified_source_and_disabled = ri_wdog_source,
    .verified_disabled = ri_wdog_disabled,
};

static bool
ri_wdog_pet_configured(struct ri_wdog_probe *probe)
{
    uint8_t enable, timing;
    uint32_t latch, realtime;
    if (!probe->state.configured || probe->state.fault || !ri_wdog_source(probe) ||
        !ri_wdog_read(probe, RIVER_WDOG_ENABLE, &enable) || (enable & 0xc2) != 0x42 ||
        !ri_wdog_read(probe, RIVER_WDOG_TIMING, &timing) || (timing & 0x8f) != 0x83 ||
        !ri_wdog_sample(probe, RI_WDOG_MISC, 0x18, &latch) || (latch & 2) ||
        !ri_wdog_sample(probe, RI_WDOG_MISC, 0x10, &realtime) || (realtime & 2) || !ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    /* Motorola smblib_handle_wdog_bark writes this command directly. */
    bool observed = ri_wdog_route_valid(probe) && ri_spmi_write_locked(probe->writer, 0x43, 1, &timeout);
    ri_spmi_release(timeout);
    return observed;
}

static bool
ri_wdog_opted_in(void)
{
    DTEntry root;
    const void *property;
    unsigned size;
    return SecureDTLookupEntry(NULL, "/", &root) == kSuccess &&
        SecureDTGetProperty(root, "river-wdog-test", &property, &size) == kSuccess &&
        size == sizeof(uint32_t) && *(const uint32_t *)property == 1;
}

static int
ri_wdog_probe_sysctl SYSCTL_HANDLER_ARGS
{
    if (!kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    if (!req->oldptr || req->oldlen < 256) {
        return EINVAL;
    }
    if (!ri_wdog_opted_in() || !__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
        return ENOTSUP;
    }
    /* A bulk sysctl reader must never arm or restore the watchdog. */
    if (arg2 != 0) {
        uint32_t command;
        if (!req->newptr || req->newlen != sizeof(command) ||
            SYSCTL_IN(req, &command, sizeof(command)) || command != (uint32_t)arg2) {
            return EINVAL;
        }
    } else if (req->newptr) {
        return EPERM;
    }
    int expected = 0;
    if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false,
        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return EBUSY;
    }
    struct ri_wdog_probe *probe = &ri_wdog_probe;
    int error = ENOTSUP;
    if (!probe->route_attempted) {
        probe->route_attempted = true;
        probe->routed = ri_wdog_route(probe);
    }
    if ((arg2 == 1 || arg2 == 3) && !probe->attempted) {
        probe->attempted = true;
        uint32_t latch, realtime;
        if (probe->routed && ri_wdog_sample(probe, RI_WDOG_MISC, 0x18, &latch) && !(latch & 2) &&
            ri_wdog_sample(probe, RI_WDOG_MISC, 0x10, &realtime) && !(realtime & 2)) {
            probe->preparing = (unsigned)arg2;
            bool prepared = river_wdog_prepare(&probe->state, &ri_wdog_io, probe);
            probe->preparing = 0;
            error = prepared ? 0 : EIO;
        }
    } else if (arg2 == 2 && probe->state.saved) {
        error = river_wdog_restore(&probe->state, &ri_wdog_io, probe) ? 0 : EIO;
    } else if (arg2 == 4 && !probe->pet_attempted && probe->state.configured) {
        probe->pet_attempted = true;
        probe->preparing = 3;
        error = ri_wdog_pet_configured(probe) ? 0 : EIO;
        probe->preparing = 0;
    } else if (arg2 == 0 && probe->routed) {
        error = 0;
    }
    char result[256];
    if (!error) {
        uint32_t latch, realtime, path, usb, typec;
        uint8_t enable, timing;
        if (!ri_wdog_disabled(probe) || !ri_wdog_read(probe, RIVER_WDOG_ENABLE, &enable) ||
            !ri_wdog_read(probe, RIVER_WDOG_TIMING, &timing) ||
            !ri_wdog_sample(probe, RI_WDOG_MISC, 0x18, &latch) ||
            !ri_wdog_sample(probe, RI_WDOG_MISC, 0x10, &realtime) ||
            !ri_wdog_sample(probe, RI_WDOG_DCDC, 0x0b, &path) ||
            !ri_wdog_sample(probe, RI_WDOG_USBIN, 0x10, &usb) ||
            !ri_wdog_sample(probe, RI_WDOG_TYPEC, 0x0b, &typec)) {
            error = EIO;
        } else {
            snprintf(result, sizeof(result), "configured=%u enable=%#x timing=%#x latch=%#x bark=%u "
                "path=%#x usb=%#x typec=%#x realtime=%#x charger_disabled=1 cutoff_verified=0 saved=%u fault=%u",
                probe->state.configured, enable, timing, latch, ((latch | realtime) >> 1) & 1, path, usb, typec, realtime,
                probe->state.saved, probe->state.fault);
        }
    }
    __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    return error ? error : SYSCTL_OUT(req, result, strlen(result) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_wdog_state, CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, ri_wdog_probe_sysctl, "A", "Read the optional River charger watchdog configuration");
SYSCTL_PROC(_debug, OID_AUTO, river_wdog_arm_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 1, ri_wdog_probe_sysctl, "A", "Prepare a River watchdog test while unplugged");
SYSCTL_PROC(_debug, OID_AUTO, river_wdog_restore_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 2, ri_wdog_probe_sysctl, "A", "Restore River watchdog configuration while charging is disabled");
SYSCTL_PROC(_debug, OID_AUTO, river_wdog_arm_present_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 3, ri_wdog_probe_sysctl, "A", "Prepare a River watchdog test with qualified USB input present");
SYSCTL_PROC(_debug, OID_AUTO, river_wdog_pet_present_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 4, ri_wdog_probe_sysctl, "A", "Send one watchdog pet while charging remains disabled");
