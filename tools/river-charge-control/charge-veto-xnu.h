/* Explicit supervised lab test. No automatic or persistent charge enable. */
struct ri_veto_case {
    struct ri_chgr_port port;
    uint64_t temperature_ms;
    bool qualified_temp;
    unsigned gate;
    uint32_t apsd, kind, configured, settled, maximum, gauge, gauge_repeat;
};
static bool ri_veto_consumed;
static bool ri_veto_observed;

enum {
    VetoGateRoute = 1, VetoGateInput, VetoGateAPSD, VetoGateLimit, VetoGateGauge,
    VetoGateGaugeChanged, VetoGateCharger, VetoGateBracket, VetoGateInvalidGauge,
};

static uint64_t ri_veto_time(void *context)
{
    return ri_pack_adc_now(context) / 1000;
}

static bool ri_veto_read_locked(struct ri_veto_case *test, struct river_veto_reading *reading, bool *timeout)
{
    struct ri_chgr_port *port = &test->port;
    test->gate = VetoGateRoute;
    if (!ri_chgr_port_valid(port) || !ri_power_qg) {
        return false;
    }
    test->gate = VetoGateInput;
    if (!ri_chgr_inputs_locked(port, timeout)) {
        return false;
    }
    const vm_offset_t *banks = port->platform->observer;
    vm_offset_t charger = banks[RI_WDOG_CHGR];
    vm_offset_t usb = banks[RI_WDOG_USBIN];
    vm_offset_t dcdc = banks[RI_WDOG_DCDC];
    test->gate = VetoGateAPSD;
    if (!ri_spmi_read_locked(usb, 0x07, 1, &test->apsd, timeout) ||
        !ri_spmi_read_locked(usb, 0x08, 1, &test->kind, timeout) ||
        (test->apsd & 0x1f) != 0x11 || (test->kind & 0x7f) != 1) {
        return false;
    }
    test->gate = VetoGateLimit;
    if (!ri_spmi_read_locked(usb, 0x70, 1, &test->configured, timeout) ||
        !ri_spmi_read_locked(dcdc, 0x07, 1, &test->settled, timeout) ||
        !ri_spmi_read_locked(dcdc, 0x06, 1, &test->maximum, timeout) ||
        test->configured != 10 || test->settled != 10 || test->maximum != 10) {
        return false;
    }
    test->gate = VetoGateGauge;
    uint32_t present;
    if (!ri_spmi_read_locked(ri_power_qg, 0x08, 1, &present, timeout) || !(present & 1) ||
        !ri_spmi_read_locked(ri_power_qg, 0xc0, 4, &test->gauge, timeout) ||
        !ri_spmi_read_locked(ri_power_qg, 0xc0, 4, &test->gauge_repeat, timeout)) {
        return false;
    }
    test->gate = VetoGateGaugeChanged;
    if (test->gauge != test->gauge_repeat) {
        return false;
    }
    uint32_t data = test->gauge;
    test->gate = VetoGateCharger;
    static const unsigned offsets[] = {0x42, 0x06, 0x07, 0x0d, 0x90, 0x98, 0x99, 0x9a, 0x9b};
    uint32_t v[9], command, state;
    for (unsigned i = 0; i < sizeof(offsets) / sizeof(*offsets); i++) {
        if (!ri_spmi_read_locked(charger, offsets[i], 1, &v[i], timeout)) {
            return false;
        }
    }
    test->gate = VetoGateBracket;
    if (v[0] > 1 || (v[2] & 2) || !ri_spmi_read_locked(charger, 0x42, 1, &command, timeout) ||
        command != v[0] || !ri_spmi_read_locked(charger, 0x06, 1, &state, timeout) || state != v[1] ||
        !ri_chgr_inputs_locked(port, timeout) || !ri_chgr_port_valid(port)) {
        return false;
    }
    uint32_t voltage = data & 0xffff;
    int32_t current = (int32_t)(data >> 16);
    test->gate = VetoGateInvalidGauge;
    if (current == 0x8000 || !voltage || voltage == 0x8000) {
        return false;
    }
    if (current > 0x8000) {
        current -= 65536;
    }
    *reading = (struct river_veto_reading){
        .thermal = {.hot = (v[5] << 8) | v[6], .cold = (v[7] << 8) | v[8],
                    .status = v[3], .cfg = v[4], .charge_state = v[1] & 7},
        .current_ua = -(int32_t)(152588LL * current / 1000),
        .voltage_uv = (uint32_t)(194637ULL * voltage / 1000),
        .command = command, .source_confirmed = true,
    };
    test->gate = 0;
    return true;
}

static bool ri_veto_read(void *context, struct river_veto_reading *reading)
{
    if (!ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    bool ok = ri_veto_read_locked(context, reading, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static bool ri_veto_source(void *context, const struct river_charge_permit *permit)
{
    struct ri_veto_case *test = context;
    struct river_veto_reading state;
    return test->qualified_temp && ri_veto_time(test) - test->temperature_ms < 1000 &&
        permit->limits.current_ua == RiverVetoLimitUA && permit->limits.voltage_uv == RiverVetoFloatUV &&
        ri_veto_read(test, &state) && river_veto_in_range(&state) && state.command == 0 &&
        state.thermal.charge_state == 7 && state.thermal.hot == RiverJeitaHotInherited &&
        !(state.thermal.status & 0x3f) && state.current_ua <= 0;
}

static bool ri_veto_start(void *context, uint64_t deadline)
{
    struct ri_veto_case *test = context;
    struct ri_chgr_port *port = &test->port;
    vm_offset_t charger = port->platform->observer[RI_WDOG_CHGR];
    if (!test->qualified_temp || ri_veto_time(test) - test->temperature_ms >= 1000 ||
        !ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    uint32_t fcc, fv;
    uint8_t expected_fcc, expected_fv;
    const struct river_charge_limits limits = {RiverVetoLimitUA, RiverVetoFloatUV};
    struct river_veto_reading state;
    bool ok = river_chgr_limit_codes(limits, &expected_fcc, &expected_fv) &&
        ri_veto_read_locked(test, &state, &timeout) && river_veto_in_range(&state) &&
        state.command == 0 && state.thermal.charge_state == 7 && state.thermal.hot == RiverJeitaHotInherited &&
        !(state.thermal.status & 0x3f) && state.current_ua <= 0 &&
        ri_spmi_read_locked(charger, 0x61, 1, &fcc, &timeout) && fcc == expected_fcc &&
        ri_spmi_read_locked(charger, 0x70, 1, &fv, &timeout) && fv == expected_fv &&
        ri_veto_time(test) < deadline && ri_chgr_port_valid(port) &&
        ri_spmi_write_locked(port->channel, 0x42, 1, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static bool ri_veto_tighten(void *context, uint64_t deadline)
{
    struct ri_veto_case *test = context;
    if (!ri_spmi_acquire()) {
        return false;
    }
    bool timeout = false;
    struct river_veto_reading state;
    bool ok = ri_veto_read_locked(test, &state, &timeout) && river_veto_in_range(&state) &&
        state.command == 1 && river_veto_charge_active(state.thermal.charge_state) &&
        state.thermal.hot == RiverJeitaHotInherited && !(state.thermal.status & 0x3f) &&
        state.current_ua >= 15000 && state.current_ua <= 150000 && ri_veto_time(test) < deadline &&
        ri_spmi_write_locked(test->port.channel, 0x98, RiverJeitaHotTest >> 8, &timeout);
    ri_spmi_release(timeout);
    return ok;
}

static bool ri_veto_restore(void *context)
{
    struct ri_chgr_port *port = context;
    struct river_jeita_context state;
    if (!ri_jeita_comparator_sample(port, &state) || state.cold != RiverJeitaColdInherited || state.cfg) {
        return false;
    }
    if (state.hot == RiverJeitaHotTest) {
        (void)ri_jeita_comparator_set(port, RiverJeitaHotTest, RiverJeitaHotInherited);
    }
    for (unsigned i = 0; i < 8; i++) {
        if (!ri_jeita_comparator_sample(port, &state) || state.hot != RiverJeitaHotInherited ||
            state.cold != RiverJeitaColdInherited || state.cfg) {
            return false;
        }
        if (!(state.status & 0x3f)) {
            return true;
        }
        delay(100000);
    }
    return false;
}

static void ri_veto_wait(void *context, unsigned ms)
{
    (void)context;
    delay(ms * 1000);
}

static int
ri_veto_sysctl SYSCTL_HANDLER_ARGS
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
    if (!ri_pack_adc_opted_in() || SecureDTLookupEntry(NULL, "/", &root) != kSuccess ||
        SecureDTGetProperty(root, "river-charge-veto-test", &property, &size) != kSuccess ||
        size != sizeof(uint32_t) || *(const uint32_t *)property != 1 ||
        !__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
        return ENOTSUP;
    }
    int expected = 0;
    if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return EBUSY;
    }
    if (ri_veto_consumed) {
        __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
        return EALREADY;
    }
    ri_veto_consumed = true;
    struct ri_wdog_probe platform = {0};
    struct ri_pack_adc adc = {0};
    struct ri_veto_case test = {0};
    struct river_veto_result result = {0};
    int temperature = 0;
    platform.routed = ri_wdog_route(&platform);
    if (platform.routed && ri_chgr_port_bind(&test.port, &platform) && ri_pack_adc_route(&adc)) {
        uint16_t raw;
        uint64_t deadline = ri_pack_adc_now(&adc) + 400000;
        test.qualified_temp = river_adc_read_pack(&ri_pack_adc_io, &adc, deadline, &raw) == RIVER_ADC_COMPLETE &&
            adc.restored && river_pack_temperature_decic(raw, &temperature) && temperature >= 150 && temperature < 350;
        if (test.qualified_temp) {
            test.temperature_ms = ri_veto_time(&test);
            const struct river_veto_io io = {
                .registers = {.read = ri_chgr_port_read, .write = ri_chgr_port_write, .sample_current = ri_veto_source},
                .read = ri_veto_read, .start = ri_veto_start, .tighten_hot = ri_veto_tighten,
                .restore_hot = ri_veto_restore, .now_ms = ri_veto_time, .wait_ms = ri_veto_wait,
            };
            result = river_charge_qualify_veto(&io, &test);
        }
    }
    ri_jeita_comparator_unmap(&platform, &test.port);
    __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    char output[256];
    snprintf(output, sizeof(output), "temperature_ok=%u temp_decic=%d attempted=%u enabled=%u positive=%u "
        "tightened=%u veto=%u stopped=%u thermal_restored=%u limits_restored=%u charge_ua=%d hot_ua=%d "
        "initial_uv=%u initial_ua=%d",
        test.qualified_temp, temperature, result.attempted, result.enabled, result.positive_current_seen,
        result.threshold_changed, result.autonomous_veto_seen, result.stopped, result.thermal_restored,
        result.limits_restored, result.charging_current_ua, result.hot_current_ua,
        result.initial_voltage_uv, result.initial_current_ua);
    return SYSCTL_OUT(req, output, strlen(output) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_charge_veto_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 0, ri_veto_sysctl, "A", "Explicit one-shot supervised charge and thermal veto test");

static int
ri_veto_observe_sysctl SYSCTL_HANDLER_ARGS
{
    if (!kauth_cred_issuser(kauth_cred_get()) || req->newptr) {
        return EPERM;
    }
    if (!req->oldptr || req->oldlen < 256 || !__atomic_load_n(&ri_power_ready, __ATOMIC_ACQUIRE)) {
        return EINVAL;
    }
    int expected = 0;
    if (!__atomic_compare_exchange_n(&ri_power_busy, &expected, 1, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return EBUSY;
    }
    if (ri_veto_observed) {
        __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
        return EALREADY;
    }
    ri_veto_observed = true;
    struct ri_wdog_probe platform = {0};
    struct ri_veto_case test = {.gate = VetoGateRoute};
    struct river_veto_reading record = {0};
    platform.routed = ri_wdog_route(&platform);
    bool observed = platform.routed && ri_chgr_port_bind(&test.port, &platform) && ri_veto_read(&test, &record);
    ri_jeita_comparator_unmap(&platform, &test.port);
    __atomic_store_n(&ri_power_busy, 0, __ATOMIC_RELEASE);
    char output[256];
    snprintf(output, sizeof(output), "observed=%u gate=%u apsd=%#x kind=%#x configured=%#x settled=%#x max=%#x "
        "qg=%#x qg_repeat=%#x uv=%u ua=%d command=%u state=%u writes=0", observed, test.gate,
        test.apsd, test.kind, test.configured, test.settled, test.maximum, test.gauge, test.gauge_repeat,
        record.voltage_uv, record.current_ua, record.command, record.thermal.charge_state);
    return SYSCTL_OUT(req, output, strlen(output) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_charge_veto_observe, CTLTYPE_STRING | CTLFLAG_RD | CTLFLAG_LOCKED,
    NULL, 0, ri_veto_observe_sysctl, "A", "Read-only exact supervised charger input admission");
