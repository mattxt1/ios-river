#include "jeita-compare.h"

#include <assert.h>
#include <stdio.h>

struct fake {
    struct river_jeita_context regs;
    unsigned writes, reads, waits;
    unsigned fail_read, ambiguous_write;
    bool no_assert, corrupt_cold, fail_restore;
};

static bool sample(void *context, struct river_jeita_context *out)
{
    struct fake *hw = context;
    if (++hw->reads == hw->fail_read) {
        return false;
    }
    *out = hw->regs;
    return true;
}

static bool set_hot(void *context, uint16_t expected, uint16_t target)
{
    struct fake *hw = context;
    assert(hw->regs.hot == expected && hw->regs.cold == RiverJeitaColdInherited);
    hw->writes++;
    if (hw->fail_restore && hw->writes == 2) {
        return false;
    }
    hw->regs.hot = target;
    if (hw->corrupt_cold) {
        hw->regs.cold--;
    }
    return hw->writes != hw->ambiguous_write;
}

static void wait_20ms(void *context)
{
    struct fake *hw = context;
    hw->waits++;
    if (!hw->no_assert) {
        hw->regs.status = hw->regs.hot == RiverJeitaHotTest ? RiverJeitaHardHot : 0;
    }
}

static struct fake reset(void)
{
    return (struct fake){.regs = {
        .hot = RiverJeitaHotInherited, .cold = RiverJeitaColdInherited, .charge_state = 7,
    }};
}

int main(void)
{
    const struct river_jeita_backend io = {sample, set_hot, wait_20ms};
    struct fake hw = reset();
    struct river_jeita_result r = river_jeita_compare(&io, &hw);
    assert(r.attempted && r.acknowledged && r.asserted && r.restored && r.cleared);
    assert(hw.writes == 2 && hw.waits == 2 && hw.regs.hot == RiverJeitaHotInherited);
    assert(r.asserted_status == RiverJeitaHardHot && r.final_status == 0);
    hw = reset();
    hw.no_assert = true;
    r = river_jeita_compare(&io, &hw);
    assert(r.attempted && r.acknowledged && !r.asserted && r.restored && !r.cleared && hw.waits == 50);
    hw = reset();
    hw.ambiguous_write = 1;
    r = river_jeita_compare(&io, &hw);
    assert(r.attempted && !r.acknowledged && !r.asserted && r.restored && hw.writes == 2);
    hw = reset();
    hw.ambiguous_write = 2;
    r = river_jeita_compare(&io, &hw);
    assert(r.asserted && r.restored && r.cleared && hw.writes == 2);
    hw = reset();
    hw.fail_restore = true;
    r = river_jeita_compare(&io, &hw);
    assert(r.asserted && !r.restored && hw.writes == 2 && hw.regs.hot == RiverJeitaHotTest);
    hw = reset();
    hw.corrupt_cold = true;
    r = river_jeita_compare(&io, &hw);
    assert(r.attempted && !r.restored && hw.writes == 1);
    hw = reset();
    hw.fail_read = 1;
    r = river_jeita_compare(&io, &hw);
    assert(!r.attempted && !hw.writes);
    for (unsigned i = 2; i <= 8; i++) {
        hw = reset();
        hw.fail_read = i;
        r = river_jeita_compare(&io, &hw);
        assert(r.attempted && hw.writes <= 2);
    }
    hw = reset();
    hw.regs.status = RiverJeitaHardHot;
    assert(!river_jeita_compare(&io, &hw).attempted && !hw.writes);
    hw = reset();
    hw.regs.charge_state = 6;
    assert(!river_jeita_compare(&io, &hw).attempted && !hw.writes);
    puts("JEITA comparator model passed strict threshold, flags, and readback recovery cases.");
}
