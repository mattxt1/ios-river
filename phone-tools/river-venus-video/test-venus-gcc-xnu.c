#include "VenusClock.h"
#include "VenusEarlyPower.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

typedef uintptr_t vm_offset_t;
static uint32_t registers[12];
static unsigned writes, waits;
static bool admitted, stalled;
static uint32_t pll_mode = 1U << 30, pll_vote = 1;

static vm_offset_t ri_map(uintptr_t address)
{
    assert(address == 0x0184c000 || address == 0x01821000 || address == 0x01845000);
    return address;
}

static uint32_t ri_rd(vm_offset_t base, unsigned offset)
{
    if (base == 0x01821000 || base == 0x01845000) {
        assert(!offset);
        return base == 0x01821000 ? pll_mode : pll_vote;
    }
    assert(base == 0x0184c000 && !(offset & 3) && offset < sizeof(registers));
    return registers[offset / 4];
}

static void ri_wr(vm_offset_t base, unsigned offset, uint32_t value)
{
    assert(base == 0x0184c000 && !(offset & 3) && offset < sizeof(registers));
    unsigned index = offset / 4;
    if (offset == 0x10) {
        value &= RiverVenusClockDMask;
    }
    if (!stalled && !offset) {
        value &= ~1U;
    } else if (!stalled && (offset == 0x18 || offset == 0x28)) {
        value = (value & ~UINT32_C(0x80000000)) | ((value & 1) ? 0 : UINT32_C(0x80000000));
    } else if (!stalled && (offset == 0x1c || offset == 0x2c || offset == 0x20 || offset == 0x24)) {
        value = (value & ~UINT32_C(0xf0000000)) | ((value & 1) ? 0 : UINT32_C(0x80000000));
    }
    registers[index] = value;
    writes++;
}

static void delay(unsigned duration) { waits += duration; }

#include "VenusGCCXNU.h"

typedef int DTEntry;
static uint32_t opt_in;
static int ri_adsp_lock;
static struct { unsigned vote_attempts, vote_acks; } ri_adsp_start;
struct sysctl_req { const void *newptr; size_t newlen; char *oldptr; size_t oldlen; };
#define SYSCTL_HANDLER_ARGS (void *oidp __attribute__((unused)), struct sysctl_req *req)
#define SYSCTL_IN(req, value, size) (memcpy((value), (req)->newptr, (size)), 0)
#define SYSCTL_OUT(req, value, size) mock_copyout((req), (value), (size))
#define SYSCTL_PROC(...)
#define LCK_MTX_ASSERT_OWNED 1
#define kSuccess 0
static int SecureDTLookupEntry(void *start, const char *name, DTEntry *entry)
{
    assert(!start && !strcmp(name, "/"));
    *entry = 1;
    return 0;
}
static int SecureDTGetProperty(DTEntry entry, const char *name, const void **property, unsigned *size)
{
    assert(entry == 1 && !strcmp(name, "river-venus-gdsc-test"));
    *property = &opt_in;
    *size = sizeof(opt_in);
    return 0;
}
static bool kauth_cred_issuser(int uid) { return uid == 0; }
static int kauth_cred_get(void) { return 0; }
static void lck_mtx_assert(int *lock, int state) { assert(*lock == 1 && state == 1); }
static void lck_mtx_lock(int *lock) { assert(!*lock); *lock = 1; }
static void lck_mtx_unlock(int *lock) { assert(*lock == 1); *lock = 0; }
static int mock_copyout(struct sysctl_req *req, const char *line, size_t length)
{
    assert(length == strlen(line) + 1 && length <= req->oldlen);
    memcpy(req->oldptr, line, length);
    return 0;
}

static int ri_rpm_lock;
static uintptr_t river_smd_smem = 0x1000;
static struct { bool ready; } ri_rpm_channel = {true};
static unsigned rpm_calls, rpm_fail_at = 4, outstanding_maps;
struct ri_rpm_kv { uint32_t key, value; };
enum { RI_RPM_REPLY_ACK = 1 };
#define VM_WIMG_IO 1

static vm_offset_t ml_io_map_unmappable(uintptr_t address, size_t size, unsigned flags)
{
    assert(flags == VM_WIMG_IO &&
        ((address == 0x60000 && size == 0x8000) || (address == 0x0b010000 && size == 0x4000)));
    outstanding_maps++;
    return address;
}

static void ml_io_unmap(vm_offset_t address, size_t size)
{
    if (address == 0x0184c000 || address == 0x01820000 || address == 0x01844000) {
        assert(size == 0x4000);
        return;
    }
    assert(outstanding_maps &&
        ((address == 0x60000 && size == 0x8000) || (address == 0x0b010000 && size == 0x4000)));
    outstanding_maps--;
}

static bool ri_rpm_layout(uintptr_t smem)
{
    assert(smem == river_smd_smem && ri_rpm_lock && ri_adsp_lock);
    return true;
}

static int ri_rpm_request_locked(vm_offset_t aux, vm_offset_t doorbell, bool bootstrap,
    unsigned set, uint32_t type, uint32_t resource, const struct ri_rpm_kv *kv,
    unsigned count, uint32_t *id)
{
    unsigned request = rpm_calls++;
    assert(ri_rpm_lock && ri_adsp_lock && outstanding_maps == 2 && count == 1);
    assert(aux == 0x60000 && doorbell == 0x0b011008 && !bootstrap &&
        request < 4 && set == (request & 1));
    if (request < 2) {
        assert(type == 0x61706d73 && resource == 2 && kv->key == 0x006c6676 && kv->value == 384);
    } else {
        assert(type == 0x306b6c63 && resource == 0 && kv->key == 0x62616e45 && kv->value == 1);
    }
    *id = request + 1;
    return request == rpm_fail_at ? -1 : RI_RPM_REPLY_ACK;
}

#include "VenusPlatformFloorXNU.h"
#include "VenusDomainProbeXNU.h"
#include "VenusEarlyProbeXNU.h"

static bool owns(struct ri_venus_gcc_port *port, enum RiverVenusDomain domain, bool branchesOff)
{
    assert(port && (domain == RiverVenusParent || domain == RiverVenusCore0));
    return admitted && (!branchesOff || !(registers[0x1c / 4] & 1));
}

static bool quiet = true;
static unsigned branch_log[8], branch_steps;
static unsigned denied_branch = RiverVenusBranchCount, uncertain_branch = RiverVenusBranchCount;
static bool isolated(void *context) { return context && quiet; }
static enum RiverVenusWrite set_branch(void *context, enum RiverVenusBranch branch, bool on)
{
    assert(branch_steps < sizeof(branch_log) / sizeof(*branch_log));
    branch_log[branch_steps++] = (unsigned)branch + (on ? 0 : RiverVenusBranchCount);
    if (on && (unsigned)branch == denied_branch) {
        return RiverVenusWriteUnchanged;
    }
    enum RiverVenusWrite result = ri_venus_gcc_branch(context, (enum ri_venus_branch)branch, on);
    return on && (unsigned)branch == uncertain_branch ? RiverVenusWriteUnknown : result;
}

static void test_early_power(struct ri_venus_gcc_port *port)
{
    struct RiverVenusEarlyPowerIO io = {
        .domain = ri_venus_domain_io, .rate = ri_venus_clock_io,
        .ownedAndQuiescent = isolated, .branch = set_branch,
    };
    uint32_t inherited[sizeof(registers) / sizeof(*registers)];
    memcpy(inherited, registers, sizeof(inherited));
    struct RiverVenusEarlyPower state = {0};
    unsigned old_writes = writes;
    quiet = false;
    assert(!RiverVenusEarlyPowerStart(&state, &io, port) && writes == old_writes);
    quiet = true;
    assert(RiverVenusEarlyPowerStart(&state, &io, port) && state.confirmedBranches == 15);
    assert(registers[0x18 / 4] == 0x80282000 && registers[0x28 / 4] == 0x80282000);
    quiet = false;
    assert(!RiverVenusEarlyPowerStop(&state, &io, port) && state.phase == RiverVenusDomainOwned);
    quiet = true;
    assert(RiverVenusEarlyPowerStop(&state, &io, port) && state.phase == RiverVenusDomainIdle);
    assert(branch_steps == 8 && !memcmp(registers, inherited, sizeof(registers)));
    for (unsigned i = 0; i < branch_steps; i++) {
        assert(branch_log[i] == i);
    }
    for (unsigned failure = 0; failure < RiverVenusBranchCount; failure++) {
        branch_steps = 0;
        denied_branch = failure;
        assert(!RiverVenusEarlyPowerStart(&state, &io, port) && state.phase == RiverVenusDomainIdle);
        assert(branch_steps == 2 * failure + 1 && !state.confirmedBranches);
        assert(!memcmp(registers, inherited, sizeof(registers)));
    }
    denied_branch = RiverVenusBranchCount;
    for (unsigned failure = 0; failure < RiverVenusBranchCount; failure++) {
        branch_steps = 0;
        uncertain_branch = failure;
        assert(!RiverVenusEarlyPowerStart(&state, &io, port) && state.phase == RiverVenusDomainQuarantined);
        assert(branch_steps == failure + 1 && state.confirmedBranches == (1U << failure) - 1);
        old_writes = writes;
        assert(!RiverVenusEarlyPowerStop(&state, &io, port) &&
            !RiverVenusEarlyPowerStart(&state, &io, port) && writes == old_writes);
        /* Reset only the simulated machine between fault cases. */
        state = (struct RiverVenusEarlyPower){0};
        memcpy(registers, inherited, sizeof(registers));
    }
    puts("Venus early clock/domain sequencing restores confirmed writes and contains ambiguous failures.");
}

int main(void)
{
    struct ri_venus_gcc_port port = {.verify = owns};
    struct RiverVenusDomainLease domain = {0};
    struct RiverVenusClockState clock = {0};
    const unsigned branchOffsets[] = {0x1c, 0x2c, 0x20, 0x24};
    for (unsigned i = 0; i < 4; i++) {
        registers[branchOffsets[i] / 4] = 0x80004110;
    }
    registers[0x18 / 4] = 0x222001;
    registers[0x28 / 4] = 0x222001;
    assert(ri_venus_gcc_bind(&port));
    assert(!RiverVenusDomainEnable(RiverVenusParent, &domain, &ri_venus_domain_io, &port));
    assert(!RiverVenusClockConfigure(&clock, &ri_venus_clock_io, &port));
    assert(ri_venus_gcc_branch(&port, RI_VENUS_CORE, true) == RiverVenusWriteUnchanged && !writes);

    admitted = true;
    assert(RiverVenusDomainEnable(RiverVenusParent, &domain, &ri_venus_domain_io, &port));
    assert(registers[0x18 / 4] == 0x80282000 && writes == 2);
    assert(RiverVenusClockConfigure(&clock, &ri_venus_clock_io, &port));
    assert(registers[1] == 0x406 && writes == 7);
    assert(ri_venus_gcc_branch(&port, RI_VENUS_CORE, true) == RiverVenusWriteConfirmed);
    assert(!RiverVenusClockRestore(&clock, &ri_venus_clock_io, &port));
    assert(ri_venus_gcc_branch(&port, RI_VENUS_CORE, false) == RiverVenusWriteConfirmed);
    assert(RiverVenusClockRestore(&clock, &ri_venus_clock_io, &port) && registers[1] == 0);
    assert(RiverVenusDomainDisable(RiverVenusParent, &domain, &ri_venus_domain_io, &port, true));
    assert(registers[0x18 / 4] == 0x222001 && registers[0x28 / 4] == 0x222001);

    stalled = true;
    unsigned before = waits;
    assert(ri_venus_gcc_branch(&port, RI_VENUS_AHB, true) == RiverVenusWriteUnknown);
    assert(waits - before == 500 && registers[0x20 / 4] == 0x80004111);
    puts("River native Venus GCC gates, exact register map and branch status tests passed.");

    char response[256];
    uint32_t operation = 1;
    struct sysctl_req req = {&operation, sizeof(operation), response, sizeof(response)};
    before = writes;
    assert(ri_venus_domain_probe_sysctl(NULL, &req) == ENOTSUP && writes == before);
    opt_in = 1;
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before && strstr(response, "attempted=0"));
    ri_adsp_start.vote_acks = 0xf;
    ri_adsp_start.vote_attempts = 0xf;
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before && strstr(response, "attempted=0"));
    registers[0x20 / 4] = 0x80004110;
    stalled = false;
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before + 4 &&
        strstr(response, "on=0x80282000 after=0x222001 restored=1"));
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before + 4 && strstr(response, "attempted=0"));
    assert(!rpm_calls);
    puts("River parent GDSC probe borrows a confirmed floor and restores the original timing.");

    ri_adsp_start.vote_attempts = ri_adsp_start.vote_acks = 0;
    operation = 2;
    assert(ri_venus_domain_probe_sysctl(NULL, &req) == ENOTSUP);
    opt_in = operation;
    before = writes;
    ri_venus_domain_probe_attempted = 0;
    registers[0x20 / 4] = 1;
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before && !rpm_calls);
    registers[0x20 / 4] = 0x80004110;
    for (unsigned failed = 0; failed < 4; failed++) {
        ri_venus_floor_attempts = ri_venus_floor_acks = rpm_calls = 0;
        rpm_fail_at = failed;
        assert(!ri_venus_domain_probe_sysctl(NULL, &req) && writes == before && !outstanding_maps);
        assert(rpm_calls == failed + 1 && ri_venus_floor_acks == (1U << failed) - 1);
        assert(!ri_venus_domain_probe_sysctl(NULL, &req) && rpm_calls == failed + 1 &&
            writes == before);
    }
    ri_venus_floor_attempts = ri_venus_floor_acks = rpm_calls = 0;
    rpm_fail_at = 4;
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && rpm_calls == 4 && !outstanding_maps);
    assert(writes == before + 4 && strstr(response, "floor_attempts=0xf floor_ack=0xf attempted=1") &&
        strstr(response, "on=0x80282000 after=0x222001 restored=1"));
    assert(!ri_venus_domain_probe_sysctl(NULL, &req) && rpm_calls == 4 && writes == before + 4);
    puts("River parent GDSC probe uses four exact floor votes and stops on partial acknowledgement.");
    test_early_power(&port);

    operation = 3;
    before = writes;
    assert(ri_venus_early_probe_sysctl(NULL, &req) == ENOTSUP && writes == before);
    opt_in = operation;
    pll_vote = 0;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes == before && strstr(response, "attempted=0"));
    pll_vote = 1;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes == before && strstr(response, "attempted=0"));
    ri_venus_early_consumed = false;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes > before &&
        strstr(response, "cfg=0x406 branches=0xf restored=1 phase=0 firmware_started=0"));
    before = writes;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes == before && strstr(response, "attempted=0"));
    puts("Opt-in native early probe checks inherited PLL vote and verifies restoration.");

    operation = opt_in = 4;
    ri_venus_early_consumed = false;
    rpm_calls = ri_venus_floor_attempts = ri_venus_floor_acks = 0;
    rpm_fail_at = 2;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes == before &&
        strstr(response, "floor_attempts=0x7 floor_acks=0x3 floor_reply=-1 attempted=0"));
    ri_venus_early_consumed = false;
    rpm_calls = ri_venus_floor_attempts = ri_venus_floor_acks = 0;
    rpm_fail_at = 4;
    assert(!ri_venus_early_probe_sysctl(NULL, &req) && writes > before &&
        strstr(response, "floor_attempts=0xf floor_acks=0xf floor_reply=1 attempted=1") &&
        strstr(response, "cfg=0x406 branches=0xf restored=1 phase=0 firmware_started=0"));
}
