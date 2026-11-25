/* Single test of the early domain/clock sequence, with no firmware loaded. */
struct ri_venus_early_port {
    struct ri_venus_gcc_port gcc;
    vm_offset_t pll;
    vm_offset_t votes;
};
static bool ri_venus_early_consumed;

static bool ri_venus_early_pll(const struct ri_venus_early_port *port)
{
    return port->gcc.gcc && port->pll && port->votes &&
        (ri_rd(port->pll, 0) & (1U << 30)) && (ri_rd(port->votes, 0) & 1);
}

static bool ri_venus_early_quiet(void *context)
{
    return ri_venus_floor_ready() && ri_venus_early_pll(context);
}

static bool ri_venus_early_owner(struct ri_venus_gcc_port *gcc, enum RiverVenusDomain domain, bool branchesOff)
{
    if (!ri_venus_early_quiet(gcc)) {
        return false;
    }
    if ((domain == RiverVenusCore0 || branchesOff) && !(ri_rd(gcc->gcc, 0x18) >> 31)) {
        return false;
    }
    return !branchesOff || (ri_rd(gcc->gcc, 0x28) >> 31);
}

static enum RiverVenusWrite ri_venus_early_branch(void *context, enum RiverVenusBranch branch, bool on)
{
    _Static_assert((int)RiverVenusBranchCore == (int)RI_VENUS_CORE &&
        (int)RiverVenusBranchCore0 == (int)RI_VENUS_CORE0 &&
        (int)RiverVenusBranchAHB == (int)RI_VENUS_AHB &&
        (int)RiverVenusBranchAXI == (int)RI_VENUS_AXI, "clock-names order");
    return ri_venus_gcc_branch(context, (enum ri_venus_branch)branch, on);
}

static const struct RiverVenusEarlyPowerIO ri_venus_early_io = {
    .domain = {ri_venus_gcc_owns, ri_venus_gcc_domain_read, ri_venus_gcc_domain_set, ri_venus_gcc_wait},
    .rate = {ri_venus_gcc_clock_ready, ri_venus_gcc_clock_read, ri_venus_gcc_clock_write, ri_venus_gcc_wait},
    .ownedAndQuiescent = ri_venus_early_quiet,
    .branch = ri_venus_early_branch,
};

static const unsigned ri_venus_early_offsets[] = {0, 4, 8, 12, 16, 0x18, 0x28, 0x1c, 0x2c, 0x20, 0x24};

static void ri_venus_early_snapshot(const struct ri_venus_early_port *port, uint32_t *output)
{
    for (unsigned i = 0; i < sizeof(ri_venus_early_offsets) / sizeof(*ri_venus_early_offsets); i++) {
        output[i] = ri_rd(port->gcc.gcc, ri_venus_early_offsets[i]);
    }
}

static bool ri_venus_early_baseline(const uint32_t *values)
{
    if ((values[0] & 1) || values[5] != 0x222001 || values[6] != 0x222001) {
        return false;
    }
    for (unsigned i = 7; i < sizeof(ri_venus_early_offsets) / sizeof(*ri_venus_early_offsets); i++) {
        if ((values[i] & 0xf0000003) != 0x80000000) {
            return false;
        }
    }
    return true;
}

static int ri_venus_early_probe_sysctl SYSCTL_HANDLER_ARGS
{
    if (!kauth_cred_issuser(kauth_cred_get())) {
        return EPERM;
    }
    uint32_t operation;
    if (!req->oldptr || req->oldlen < 256 || !req->newptr || req->newlen != sizeof(operation) ||
        SYSCTL_IN(req, &operation, sizeof(operation)) || (operation != 3 && operation != 4)) {
        return EINVAL;
    }
    if (!ri_venus_domain_probe_opted_in(operation)) {
        return ENOTSUP;
    }
    struct ri_venus_early_port port = {.gcc.verify = ri_venus_early_owner};
    uint32_t original[11], final[11];
    uint32_t parent = 0, core = 0, cfg = 0, pll = 0, votes = 0;
    unsigned branches = 0;
    struct RiverVenusEarlyPower state = {0};
    bool attempted = false, restored = false;
    lck_mtx_lock(&ri_adsp_lock);
    if (!ri_venus_early_consumed) {
        ri_venus_early_consumed = true;
        if (ri_venus_gcc_bind(&port.gcc)) {
            port.pll = ri_map(0x01821000);
            port.votes = ri_map(0x01845000);
            if (port.pll && port.votes) {
                pll = ri_rd(port.pll, 0);
                votes = ri_rd(port.votes, 0);
                ri_venus_early_snapshot(&port, original);
                if (operation == 4 && ri_venus_early_pll(&port) && ri_venus_early_baseline(original) &&
                    !ri_venus_floor_ready()) {
                    ri_venus_floor_acquire();
                    ri_venus_early_snapshot(&port, original);
                }
                if (ri_venus_early_quiet(&port) && ri_venus_early_baseline(original)) {
                    attempted = true;
                    if (RiverVenusEarlyPowerStart(&state, &ri_venus_early_io, &port)) {
                        parent = ri_rd(port.gcc.gcc, 0x18);
                        core = ri_rd(port.gcc.gcc, 0x28);
                        cfg = ri_rd(port.gcc.gcc, 0x04);
                        branches = state.confirmedBranches;
                        (void)RiverVenusEarlyPowerStop(&state, &ri_venus_early_io, &port);
                    }
                    ri_venus_early_snapshot(&port, final);
                    restored = state.phase == RiverVenusDomainIdle && !memcmp(original, final, sizeof(original));
                }
            }
        }
        if (port.votes) {
            ml_io_unmap(port.votes - 0x1000, 0x4000);
        }
        if (port.pll) {
            ml_io_unmap(port.pll - 0x1000, 0x4000);
        }
        if (port.gcc.gcc) {
            ml_io_unmap(port.gcc.gcc, 0x4000);
        }
    }
    char result[256];
    int prefix = 0;
    if (operation == 4) {
        prefix = snprintf(result, sizeof(result), "floor_attempts=%#x floor_acks=%#x floor_reply=%d ",
            ri_venus_floor_attempts, ri_venus_floor_acks, ri_venus_floor_last_reply);
    }
    lck_mtx_unlock(&ri_adsp_lock);
    if (prefix < 0 || (size_t)prefix >= sizeof(result)) {
        return EOVERFLOW;
    }
    int written = snprintf(result + prefix, sizeof(result) - (size_t)prefix,
        "attempted=%u pll_mode=%#x pll_votes=%#x parent_on=%#x "
        "core_on=%#x cfg=%#x branches=%#x restored=%u phase=%u firmware_started=0",
        attempted, pll, votes, parent, core, cfg, branches, restored, (unsigned)state.phase);
    if (written < 0 || (size_t)written >= sizeof(result) - (size_t)prefix) {
        return EOVERFLOW;
    }
    return SYSCTL_OUT(req, result, strlen(result) + 1);
}

SYSCTL_PROC(_debug, OID_AUTO, river_venus_early_power_test, CTLTYPE_STRING | CTLFLAG_RW | CTLFLAG_LOCKED,
    NULL, 0, ri_venus_early_probe_sysctl, "A", "Verify isolated Venus domains and clock branches");
