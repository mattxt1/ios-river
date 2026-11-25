#include "VenusFabricHold.h"
#include <assert.h>
#include <stdio.h>

struct fixture {
    unsigned issued, failAt, revokeAt;
    struct RiverFabricRateReply failure;
};

static bool qualify(void *value)
{
    struct fixture *f = value;
    return f->revokeAt > f->issued;
}

static struct RiverFabricRateReply request(void *value, enum RiverFabricRateTarget target,
    enum RiverFabricRateContext set, uint32_t rate)
{
    struct fixture *f = value;
    assert(qualify(f) && rate == 2147484);
    assert(target == (f->issued % 2 == 0 ? RiverFabricSYSMMNOC : RiverFabricBIMC));
    assert(set == (f->issued < 2 ? RiverFabricActive : RiverFabricDual));
    f->issued++;
    if (f->issued == f->failAt)
        return f->failure;
    return (struct RiverFabricRateReply){RiverFabricRateAcked, 100 + f->issued};
}

int main(void)
{
    const struct RiverFabricHoldIO io = {qualify, request};
    for (unsigned revoke = 0; revoke < 6; revoke++) {
        for (unsigned fail = 0; fail < 6; fail++) {
            for (unsigned kind = 0; kind < 3; kind++) {
                struct fixture f = {.revokeAt = revoke, .failAt = fail,
                    .failure = {kind == 0 ? RiverFabricRateAcked :
                        kind == 1 ? RiverFabricRateNotSent : RiverFabricRateUncertain, kind == 2 ? 99 : 0}};
                struct RiverFabricHold hold = {0};
                const bool passes = revoke > 4 && (fail < 1 || fail > 4);
                assert(RiverVenusHoldFabric(&hold, &io, &f) == passes);
                assert(hold.attempted == f.issued);
                unsigned expected = revoke < 4 ? revoke : 4;
                if (fail && fail < expected)
                    expected = fail;
                assert(f.issued == expected);
                assert(hold.phase == (passes ? RiverFabricRetained :
                    revoke ? RiverFabricQuarantined : RiverFabricFresh));
                assert(!RiverVenusHoldFabric(&hold, &io, &f) && f.issued == expected);
            }
        }
    }
    puts("PASS: fixed RPM fabric scope, all four response failures, partial retention and owner loss");
}
