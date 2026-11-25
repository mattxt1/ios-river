#include "VenusPowerDomain.h"

#include <assert.h>
#include <stdio.h>

struct fixture {
    uint32_t value;
    unsigned waits, writes, lag;
    bool owner, suppressPower, collapsed, changedCollapse;
    enum RiverVenusWrite writeResult;
};

static bool owns(void *context, enum RiverVenusDomain domain)
{ return ((struct fixture *)context)->owner && (domain == RiverVenusParent || domain == RiverVenusCore0); }

static bool readDomain(void *context, enum RiverVenusDomain domain, uint32_t *value)
{
    assert(domain == RiverVenusParent || domain == RiverVenusCore0);
    struct fixture *f = context;
    if (f->changedCollapse && !f->suppressPower && f->lag == 0) {
        f->value = (f->value & ~UINT32_C(0x80000000)) | (f->collapsed ? 0 : UINT32_C(0x80000000));
    }
    *value = f->value;
    return true;
}

static enum RiverVenusWrite masked(void *context, enum RiverVenusDomain domain, uint32_t expected,
    uint32_t mask, uint32_t value)
{
    assert(domain == RiverVenusParent || domain == RiverVenusCore0);
    struct fixture *f = context;
    assert(f->owner && f->value == expected);
    assert((mask == 1 || mask == 0x00fff000) && !(value & ~mask));
    f->writes++;
    if (f->writeResult != RiverVenusWriteUnchanged) {
        if (mask == 1) {
            f->collapsed = value != 0;
            f->changedCollapse = true;
        }
        f->value = (f->value & ~mask) | value;
    }
    return f->writeResult;
}

static void waitUS(void *context, unsigned delay)
{
    struct fixture *f = context;
    assert(delay == 1 || delay == 2);
    f->waits += delay;
    f->lag = delay >= f->lag ? 0 : f->lag - delay;
}

int main(void)
{
    const struct RiverVenusDomainIO io = {owns, readDomain, masked, waitUS};
    const struct fixture rest = {.value = 0x282001, .owner = true, .lag = 5};
    for (enum RiverVenusDomain index = RiverVenusParent; index <= RiverVenusCore0; index++) {
        struct fixture f = rest;
        struct RiverVenusDomainLease state = {0};
        assert(RiverVenusDomainEnable(index, &state, &io, &f));
        assert(state.phase == RiverVenusDomainOwned && f.waits == 7 && f.writes == 1 && f.value == 0x80282000);
        assert(!RiverVenusDomainDisable(index, &state, &io, &f, false) && f.writes == 1);
        assert(RiverVenusDomainDisable(index, &state, &io, &f, true));
        assert(state.phase == RiverVenusDomainIdle && f.writes == 2 && f.value == rest.value);

        f = rest;
        f.value = 0x222001;
        assert(RiverVenusDomainEnable(index, &state, &io, &f) && f.writes == 2 && f.value == 0x80282000);
        assert(RiverVenusDomainDisable(index, &state, &io, &f, true) && f.writes == 4 && f.value == 0x222001);

        f = rest;
        f.owner = false;
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && !f.writes);
        f = rest;
        f.value |= 2;
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && !f.writes);
        f = rest;
        f.value |= UINT32_C(0x80000000);
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && !f.writes);
        f = rest;
        f.writeResult = RiverVenusWriteUnchanged;
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && state.phase == RiverVenusDomainIdle && f.writes == 1);
        f = rest;
        f.writeResult = RiverVenusWriteUnknown;
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && state.phase == RiverVenusDomainQuarantined);
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && f.writes == 1);
        state.phase = RiverVenusDomainIdle;
        f = rest;
        f.suppressPower = true;
        assert(!RiverVenusDomainEnable(index, &state, &io, &f) && state.phase == RiverVenusDomainQuarantined);
        assert(f.writes == 1 && f.waits == 101);
    }
    puts("River Venus power-domain sequencing and unavailable ownership tests passed.");
}
