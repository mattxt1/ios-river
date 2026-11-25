#include "APPSSMMUClocks.h"
#include <assert.h>
#include <stdio.h>

struct fixture {
    uint32_t vote, bitsChanged;
    unsigned status, reads, votes, waits;
    bool owned, uncertain;
};

static bool own(void *value) { return ((struct fixture *)value)->owned; }

static bool read_reg(void *value, enum RiverSMMUClockRegister reg, uint32_t *out)
{
    struct fixture *f = value;
    assert(f->owned);
    f->reads++;
    if (reg == RiverSMMUAPVote) {
        *out = f->vote;
    } else {
        assert(reg == RiverSMMUTBUStatus || reg == RiverSMMUConfigStatus || reg == RiverSMMUTCUStatus);
        *out = f->status << 28;
    }
    return true;
}

static bool replace(void *value, uint32_t expected, uint32_t updated)
{
    struct fixture *f = value;
    assert(f->owned && f->vote == expected && (updated & expected) == expected);
    f->votes++;
    f->bitsChanged = updated ^ expected;
    f->vote = updated;
    return !f->uncertain;
}

static void delay_us(void *value, unsigned us)
{
    assert(us == 1);
    ((struct fixture *)value)->waits++;
}

int main(void)
{
    static const struct RiverSMMUClockIO io = {own, read_reg, replace, delay_us};
    for (unsigned status = 0; status < 16; status++) {
        for (unsigned selection = 0; selection < 8; selection++) {
            for (unsigned tbu = 0; tbu < 2; tbu++) {
                const uint32_t mask = 0x1002 | (tbu ? 0x20 : 0);
                const uint32_t base = 0x80200080 | (selection & 1 ? 2 : 0) |
                    (selection & 2 ? 0x20 : 0) | (selection & 4 ? 0x1000 : 0);
                struct fixture f = {.vote = base, .status = status, .owned = true};
                struct RiverSMMUClocks state = {0};
                const bool ready = status == 0 || status == 2;
                assert(RiverSMMUHoldClocks(&state, &io, &f, tbu) == ready);
                assert(f.vote == (base | mask) && f.bitsChanged == (mask & ~base));
                assert(f.votes == ((base & mask) != mask));
                assert(f.waits == (ready ? 0 : 500));
                assert(state.initialVote == base && state.heldMask == mask);
                assert(state.phase == (ready ? RiverSMMUClocksHeld : RiverSMMUClocksUncertain));
                assert(!RiverSMMUHoldClocks(&state, &io, &f, tbu));
            }
        }
    }
    struct fixture f = {.uncertain = true};
    struct RiverSMMUClocks state = {0};
    assert(!RiverSMMUHoldClocks(&state, &io, &f, true) && !f.reads && !f.votes);
    f.owned = true;
    assert(!RiverSMMUHoldClocks(&state, &io, &f, true));
    assert(f.vote == 0x1022 && state.phase == RiverSMMUClocksUncertain);
    assert(!RiverSMMUHoldClocks(&state, &io, &f, true) && f.votes == 1);
    puts("PASS: exact AP vote and all branch status nibbles; preserved inherited bits and bounded failure");
}
