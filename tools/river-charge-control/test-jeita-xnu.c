#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>

static uintptr_t ri_charge_chgr = 1;
static bool ri_power_ready = true;
static int ri_power_busy;
static bool is_root = true;
static unsigned reads, fail_at, change_at;

struct sysctl_req {
    const void *newptr;
    char *oldptr;
    size_t oldlen;
};
#define SYSCTL_HANDLER_ARGS (struct sysctl_req *req)
#define SYSCTL_OUT(req, bytes, length) (memcpy((req)->oldptr, (bytes), (length)), 0)
#define SYSCTL_PROC(...)
static bool kauth_cred_issuser(bool root) { return root; }
static bool kauth_cred_get(void) { return is_root; }

static bool ri_power_read(uintptr_t address, unsigned offset, unsigned width, uint32_t *output)
{
    static const unsigned offsets[] = {0x42, 0x0d, 0x90, 0x98, 0x99, 0x9a, 0x9b};
    static const unsigned stock[] = {0, 0x04, 0x12, 0x21, 0x34, 0x57, 0x86};
    unsigned i = reads % 7;
    assert(address == ri_charge_chgr && width == 1 && ri_power_busy == 1 && offset == offsets[i]);
    reads++;
    *output = stock[i] ^ (reads == change_at ? 1 : 0);
    return reads != fail_at;
}

#include "jeita-xnu.h"

int main(void)
{
    char result[256] = {0}, replay[256] = {0};
    struct sysctl_req req = {.oldptr = result, .oldlen = sizeof(result)};
    ri_power_ready = false;
    assert(ri_jeita_sysctl(&req) == ENXIO && reads == 0);
    ri_power_ready = true;
    ri_power_busy = 1;
    assert(ri_jeita_sysctl(&req) == EBUSY && reads == 0);
    ri_power_busy = 0;
    is_root = false;
    assert(ri_jeita_sysctl(&req) == EPERM && reads == 0);
    is_root = true;
    req.oldlen--;
    assert(ri_jeita_sysctl(&req) == EINVAL && reads == 0);
    req.oldlen++;
    req.newptr = result;
    assert(ri_jeita_sysctl(&req) == EPERM && reads == 0);
    req.newptr = NULL;
    for (unsigned i = 1; i <= 14; i++) {
        ri_jeita_cached = false;
        reads = 0;
        fail_at = i;
        assert(ri_jeita_sysctl(&req) == EIO && reads == i);
        assert(ri_jeita_sysctl(&req) == EIO && reads == i && !result[0]);
    }
    fail_at = 0;
    for (unsigned i = 8; i <= 14; i++) {
        ri_jeita_cached = false;
        reads = 0;
        change_at = i;
        assert(ri_jeita_sysctl(&req) == EAGAIN && reads == 14 && !result[0]);
    }
    ri_jeita_cached = false;
    reads = change_at = 0;
    assert(!ri_jeita_sysctl(&req) && reads == 14);
    assert(strstr(result, "hard_hot_raw=0x2134 hard_cold_raw=0x5786") &&
        strstr(result, "cutoff_verified=0"));
    req.oldptr = replay;
    assert(!ri_jeita_sysctl(&req) && reads == 14 && !strcmp(result, replay));
    puts("PMI632 JEITA read order, paired stability, failure caching, and guards passed.");
}
