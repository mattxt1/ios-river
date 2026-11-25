#include "VenusClock.h"
#include <assert.h>
#include <stdio.h>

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
}
