/* Fixed readback of the PMI632 charger thermal comparator configuration.
 * These codes do not establish that the protection path is active. */
static int ri_jeita_cache_error;
static char ri_jeita_cache[256];
static bool ri_jeita_cached;

static bool
ri_jeita_read(uint32_t values[7])
{
    /* Command, temperature status, JEITA configuration, then the two
     * big-endian threshold words in hardware order (hot, cold). */
    static const unsigned offsets[] = {0x42, 0x0d, 0x90, 0x98, 0x99, 0x9a, 0x9b};
    for (unsigned i = 0; i < sizeof(offsets) / sizeof(*offsets); i++) {
        if (!ri_power_read(ri_charge_chgr, offsets[i], 1, &values[i])) {
            return false;
        }
    }
    return true;
}

static int
ri_jeita_sysctl SYSCTL_HANDLER_ARGS
{
    if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    if (!req->oldptr || req->oldlen < sizeof(ri_jeita_cache)) {
        return EINVAL;
    }
    if (!__atomic_load_n(&ri_jeita_cached, __ATOMIC_ACQUIRE)) {
        if (!__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
            return ENXIO;
        }
        int expected = 0;
        if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false,
            __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
            return EBUSY;
        }
        if (!__atomic_load_n(&ri_jeita_cached, __ATOMIC_RELAXED)) {
            uint32_t first[7], second[7];
            int error = EIO;
            if (ri_charge_chgr && ri_jeita_read(first) && ri_jeita_read(second)) {
                error = EAGAIN;
                if (!memcmp(first, second, sizeof(first))) {
                    int length = snprintf(ri_jeita_cache, sizeof(ri_jeita_cache),
                        "protocol=1 command=%#x thermal_status=%#x jeita_cfg=%#x "
                        "hard_hot_raw=%#x hard_cold_raw=%#x brackets_unchanged=1 "
                        "cutoff_verified=0 read_only=1 result_cached=1",
                        first[0], first[1], first[2], (first[3] << 8) | first[4],
                        (first[5] << 8) | first[6]);
                    error = length < 0 || (size_t)length >= sizeof(ri_jeita_cache) ?
                        EOVERFLOW : 0;
                }
            }
            ri_jeita_cache_error = error;
            __atomic_store_n(&ri_jeita_cached, true, __ATOMIC_RELEASE);
        }
        __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    }
    return ri_jeita_cache_error ? ri_jeita_cache_error :
        SYSCTL_OUT(req, ri_jeita_cache, strlen(ri_jeita_cache) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_charge_jeita_observe, CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, ri_jeita_sysctl, "A", "Cached PMI632 hard thermal threshold readback");
