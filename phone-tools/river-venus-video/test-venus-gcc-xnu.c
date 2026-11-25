#include "VenusClock.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

typedef uintptr_t vm_offset_t;
static uint32_t registers[12];
static unsigned writes, waits;
static bool admitted, stalled;

static vm_offset_t ri_map(uintptr_t address)
{
    assert(address == 0x0184c000);
    return address;
}

static uint32_t ri_rd(vm_offset_t base, unsigned offset)
{
    assert(base == 0x0184c000 && !(offset & 3) && offset < sizeof(registers));
    return registers[offset / 4];
}

static void ri_wr(vm_offset_t base, unsigned offset, uint32_t value)
{
    assert(base == 0x0184c000 && !(offset & 3) && offset < sizeof(registers));
    unsigned index = offset / 4;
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

#include "VenusDomainProbeXNU.h"

static bool owns(struct ri_venus_gcc_port *port, enum RiverVenusDomain domain, bool branchesOff)
{
    assert(port && (domain == RiverVenusParent || domain == RiverVenusCore0));
    return admitted && (!branchesOff || !(registers[0x1c / 4] & 1));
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
    puts("River parent GDSC probe borrows a confirmed floor and restores the original timing.");
}
