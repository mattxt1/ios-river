/* Optional one-shot ADC diagnostic for River. Included by sweet_keys.c
 * after the common SPMI gate and the portable ADC transaction sources.
 * The actuator and charger registers are never written by this diagnostic.
 */

struct ri_pack_adc {
    vm_offset_t core;
    vm_offset_t configuration;
    vm_offset_t observer;
    vm_offset_t writer;
    vm_offset_t charger;
    unsigned apid;
    uint32_t owner;
    uint32_t arbiter_version;
    bool start_issued;
    bool start_confirmed;
    bool finishing;
    bool restored;
    const char *route_stage;
    uint8_t initial_enable;
    uint8_t initial_request;
    uint8_t initial_status;
    unsigned status_reads;
    unsigned pending_reads;
    unsigned eoc_reads;
    unsigned data_reads;
};

static uint64_t
ri_pack_adc_now(void *context)
{
    (void)context;
    uint64_t ns;
    absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
    return ns / 1000;
}

static bool
ri_pack_adc_route_valid(const struct ri_pack_adc *adc)
{
    return ri_rd(adc->core, 0) == adc->arbiter_version &&
        ((ri_rd(adc->core, 0x800 + adc->apid * 4) >> 8) & 0xfff) == 0x231 &&
        ri_rd(adc->configuration, 0x700 + adc->apid * 4) == adc->owner;
}

static bool
ri_pack_adc_charge_disabled(const struct ri_pack_adc *adc)
{
    uint32_t command;
    uint32_t state;
    return ri_power_read(adc->charger, 0x42, 1, &command) && !(command & 1) &&
        ri_power_read(adc->charger, 0x06, 1, &state) && (state & 7) == 7;
}

static bool
ri_pack_adc_claim(void *context, uint64_t deadline)
{
    struct ri_pack_adc *adc = context;
    /* The sysctl owns the AP ADC lease for its lifetime. The hardware
     * coexistence contract remains part of opt-in image qualification.
     */
    return ri_pack_adc_now(context) < deadline && ri_pack_adc_route_valid(adc) &&
        ri_pack_adc_charge_disabled(adc);
}

static void
ri_pack_adc_release(void *context, bool unusable)
{
    (void)context;
    (void)unusable;
    /* This diagnostic consumes its one attempt even after a clean stop. */
}

static bool
ri_pack_adc_read(void *context, uint8_t address, uint8_t *data, uint8_t count, uint64_t deadline)
{
    struct ri_pack_adc *adc = context;
    bool config = address == RIVER_HC_CONFIG && count == 6;
    bool single = count == 1 && (address == RIVER_HC_STATUS || address == RIVER_HC_DATA ||
        address == RIVER_HC_DATA + 1);
    if ((!config && !single) || ri_pack_adc_now(context) >= deadline || !ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    uint32_t low = 0;
    uint32_t high = 0;
    bool ok = ri_pack_adc_route_valid(adc) &&
        ri_spmi_read_locked(adc->observer, address, count, &low, &timeout);
    if (ok && config) {
        high = ri_rd(adc->observer, 0x1c);
    }
    ri_spmi_release(timeout);
    if (!ok || ri_pack_adc_now(context) >= deadline) {
        return false;
    }
    for (unsigned i = 0; i < count && i < 4; i++) {
        data[i] = (uint8_t)(low >> (8 * i));
    }
    if (config) {
        data[4] = (uint8_t)high;
        data[5] = (uint8_t)(high >> 8);
    }
    if (!adc->start_issued) {
        if (config) {
            adc->initial_enable = data[4];
            adc->initial_request = data[5];
        } else if (address == RIVER_HC_STATUS) {
            adc->initial_status = data[0];
        }
    } else if (!adc->finishing) {
        if (address == RIVER_HC_STATUS) {
            adc->status_reads++;
            adc->pending_reads += (data[0] & 2) != 0;
            adc->eoc_reads += (data[0] & 3) == 1;
        } else if (address == RIVER_HC_DATA || address == RIVER_HC_DATA + 1) {
            adc->data_reads++;
        }
    }
    return true;
}

static bool
ri_pack_adc_write(struct ri_pack_adc *adc, enum river_adc_write action,
    const uint8_t settings[6], uint64_t deadline)
{
    struct river_adc_spmi_frame frame;
    if (!river_adc_spmi_frame(action, settings, &frame) || ri_pack_adc_now(adc) >= deadline ||
        !ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    bool ok = false;
    if (ri_pack_adc_route_valid(adc) && ri_pack_adc_now(adc) < deadline) {
        ri_wr(adc->writer, 0x10, frame.data0);
        if (frame.uses_data1) {
            ri_wr(adc->writer, 0x14, frame.data1);
        }
        if (action == RIVER_ADC_START) {
            adc->start_issued = true;
        }
        ri_wr(adc->writer, 0, frame.command);
        timeout = true;
        for (unsigned i = 0; i < 100; i++) {
            uint32_t status = ri_rd(adc->writer, 8);
            if (status & 1) {
                timeout = false;
                ok = !(status & 14);
                break;
            }
            delay(1);
        }
    }
    ri_spmi_release(timeout);
    return ok && ri_pack_adc_now(adc) < deadline;
}

static bool
ri_pack_adc_start(void *context, const uint8_t settings[6], uint64_t deadline)
{
    struct ri_pack_adc *adc = context;
    adc->start_confirmed = ri_pack_adc_charge_disabled(adc) &&
        ri_pack_adc_write(adc, RIVER_ADC_START, settings, deadline);
    return adc->start_confirmed;
}

static void
ri_pack_adc_wait(void *context, uint32_t duration)
{
    (void)context;
    delay(duration);
}

static bool
ri_pack_adc_finish(void *context, const uint8_t previous[6])
{
    struct ri_pack_adc *adc = context;
    if (!adc->start_issued) {
        return true;
    }
    adc->finishing = true;
    uint64_t deadline = ri_pack_adc_now(context) + 10000;
    uint8_t config[6];
    uint8_t status;
    if (!ri_pack_adc_write(adc, RIVER_ADC_DISABLE, NULL, deadline) ||
        !ri_pack_adc_read(adc, RIVER_HC_STATUS, &status, 1, deadline) || (status & 2) ||
        !ri_pack_adc_read(adc, RIVER_HC_CONFIG, config, sizeof(config), deadline) ||
        config[4] != 0 || config[5] != previous[5]) {
        return false;
    }
    adc->restored = ri_pack_adc_write(adc, RIVER_ADC_RESTORE, previous, deadline) &&
        ri_pack_adc_read(adc, RIVER_HC_CONFIG, config, sizeof(config), deadline) &&
        memcmp(config, previous, sizeof(config)) == 0 &&
        ri_pack_adc_read(adc, RIVER_HC_STATUS, &status, 1, deadline) && !(status & 2);
    return adc->restored;
}

static const struct river_adc_io ri_pack_adc_io = {
    .claim = ri_pack_adc_claim,
    .release = ri_pack_adc_release,
    .now_us = ri_pack_adc_now,
    .read = ri_pack_adc_read,
    .start = ri_pack_adc_start,
    .wait = ri_pack_adc_wait,
    .finish = ri_pack_adc_finish,
};

static bool
ri_pack_adc_route(struct ri_pack_adc *adc)
{
    /* REVID, HC VADC USR, charger command and battery-presence bank. */
    static const unsigned ppid[4] = {0x201, 0x231, 0x210, 0x212};
    unsigned apid[4] = {0};
    unsigned matches[4] = {0};
    vm_offset_t observer[4] = {0};
    adc->route_stage = "arbiter_map";
    adc->core = ri_map(0x0200f000);
    adc->configuration = ri_map(0x0200a000);
    if (!adc->core || !adc->configuration) {
        return false;
    }
    adc->route_stage = "arbiter_version";
    adc->arbiter_version = ri_rd(adc->core, 0);
    if (adc->arbiter_version != 0x20010000) {
        return false;
    }
    adc->route_stage = "peripheral_map";
    for (unsigned entry = 0; entry < 512; entry++) {
        unsigned found = (ri_rd(adc->core, 0x800 + entry * 4) >> 8) & 0xfff;
        for (unsigned bank = 0; bank < 4; bank++) {
            if (found == ppid[bank]) {
                apid[bank] = entry;
                matches[bank]++;
            }
        }
    }
    for (unsigned bank = 0; bank < 4; bank++) {
        if (matches[bank] != 1 || apid[bank] >= 256) {
            return false;
        }
        observer[bank] = ri_map(0x02c00000 + apid[bank] * 0x8000);
        if (!observer[bank]) {
            return false;
        }
    }
    uint32_t chip, subtype, battery;
    adc->route_stage = "pmic_identity";
    if (!ri_power_read(observer[0], 4, 1, &chip) || chip != 0x51 ||
        !ri_power_read(observer[0], 5, 1, &subtype) || subtype != 0x25) {
        return false;
    }
    adc->route_stage = "pack_presence";
    if (!ri_power_read(observer[3], 0x10, 1, &battery) || (battery & 0x30)) {
        return false;
    }
    adc->route_stage = "write_owner";
    adc->apid = apid[1];
    adc->owner = ri_rd(adc->configuration, 0x700 + adc->apid * 4);
    if ((adc->owner & 7) != 0) {
        return false;
    }
    adc->observer = observer[1];
    adc->charger = observer[2];
    adc->writer = ri_map(0x02400000 + adc->apid * 0x8000);
    adc->route_stage = "charger_state";
    if (!adc->writer || !ri_pack_adc_route_valid(adc) || !ri_pack_adc_charge_disabled(adc)) {
        return false;
    }
    adc->route_stage = "ready";
    return true;
}

static bool
ri_pack_adc_opted_in(void)
{
    DTEntry root;
    const void *property;
    unsigned size;
    return SecureDTLookupEntry(NULL, "/", &root) == kSuccess &&
        SecureDTGetProperty(root, "river-battery-profile", &property, &size) == kSuccess &&
        size == sizeof(uint32_t) && *(const uint32_t *)property == 2 &&
        SecureDTGetProperty(root, "river-pack-adc-test", &property, &size) == kSuccess &&
        size == sizeof(uint32_t) && *(const uint32_t *)property == 1;
}

static unsigned ri_pack_adc_cache_state;
static char ri_pack_adc_result[256];

static int
ri_pack_adc_sysctl SYSCTL_HANDLER_ARGS
{
    if (req->newptr || !kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    if (!req->oldptr || req->oldlen < 256) {
        return EINVAL;
    }
    if (!ri_pack_adc_opted_in() || !__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
        return ENOTSUP;
    }
    unsigned state = __atomic_load_n(&ri_pack_adc_cache_state, __ATOMIC_ACQUIRE);
    if (state == 2) {
        return sysctl_handle_string(oidp, ri_pack_adc_result, 0, req);
    }
    if (state == 1) {
        return EBUSY;
    }
    int expected = 0;
    if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false,
        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return EBUSY;
    }
    unsigned empty = 0;
    if (!__atomic_compare_exchange_n(&ri_pack_adc_cache_state, &empty, 1, false,
        __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
        return empty == 2 ? sysctl_handle_string(oidp, ri_pack_adc_result, 0, req) : EBUSY;
    }

    struct ri_pack_adc adc = {0};
    enum river_adc_outcome outcome = RIVER_ADC_UNAVAILABLE;
    uint16_t code = 0;
    int temperature = 0;
    bool valid = false;
    if (ri_pack_adc_route(&adc)) {
        uint64_t deadline = ri_pack_adc_now(&adc) + 400000;
        outcome = river_adc_read_pack(&ri_pack_adc_io, &adc, deadline, &code);
        valid = outcome == RIVER_ADC_COMPLETE && ri_pack_adc_charge_disabled(&adc) &&
            river_pack_temperature_decic(code, &temperature);
    }
    if (valid) {
        snprintf(ri_pack_adc_result, sizeof(ri_pack_adc_result),
            "outcome=completed pack=jg30-scud raw=%#x converted_decic=%d charger_writes=0",
            (unsigned)code, temperature);
    } else {
        snprintf(ri_pack_adc_result, sizeof(ri_pack_adc_result),
            "outcome=unavailable reason=%u route=%s start=%u ack=%u initial_enable=0x%x "
            "initial_request=0x%x initial_status=0x%x reads=%u pending=%u eoc=%u data=%u restored=%u charger_writes=0",
            (unsigned)outcome, adc.route_stage, adc.start_issued, adc.start_confirmed,
            adc.initial_enable, adc.initial_request, adc.initial_status, adc.status_reads,
            adc.pending_reads, adc.eoc_reads, adc.data_reads, adc.restored);
    }
    __atomic_store_n(&ri_pack_adc_cache_state, 2, __ATOMIC_RELEASE);
    __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    return sysctl_handle_string(oidp, ri_pack_adc_result, 0, req);
}
SYSCTL_PROC(_debug, OID_AUTO, river_pack_adc_test, CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, ri_pack_adc_sysctl, "A", "Optional one-shot River battery thermistor test");
