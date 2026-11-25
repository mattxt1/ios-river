#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uintptr_t vm_offset_t;
typedef unsigned ppnum_t;
#define PAGE_SIZE 0x4000
#define VM_WIMG_IO 1
#define Z_WAITOK 1
#define RIVER_FACTORY_PMSG_HOST 1
struct request { const void *newptr; char *oldptr; size_t oldlen; };
#define SYSCTL_HANDLER_ARGS (struct request *req)
#define SYSCTL_PROC(...)
#define SYSCTL_OUT(req, data, size) (memcpy((req)->oldptr, (data), (size)), 0)
static uint32_t store[PAGE_SIZE / 4];
static unsigned maps, unmaps;
static bool excluded = true, root = true;
static bool kauth_cred_issuser(bool user) { return user; }
static bool kauth_cred_get(void) { return root; }
static bool pmap_valid_page(ppnum_t ppn) { assert(ppn == 0xef060000 / PAGE_SIZE); return !excluded; }
static vm_offset_t ml_io_map_unmappable(vm_offset_t base, unsigned bytes, unsigned wimg)
{
    assert(base == 0xef060000 && bytes == PAGE_SIZE && wimg == VM_WIMG_IO);
    maps++;
    return (vm_offset_t)store;
}
static void ml_io_unmap(vm_offset_t address, unsigned bytes)
{
    assert(address == (vm_offset_t)store && bytes == PAGE_SIZE);
    unmaps++;
}
static uint32_t ri_rd(vm_offset_t address, unsigned offset)
{
    assert(address == (vm_offset_t)store && offset <= 8 && !(offset & 3));
    return store[offset / 4];
}
static void *kalloc_data(size_t n, unsigned flags) { assert(flags == Z_WAITOK); return malloc(n); }
static void kfree_data(void *p, size_t n) { assert(n < PAGE_SIZE); free(p); }

#include "factory-pmsg-xnu.h"

int main(void)
{
    char out[8192] = {0};
    struct request req = {.oldptr = out, .oldlen = sizeof(out)};
    static const char fixture[] = "RIVER-PMSG-CHARGE-V1-47e399c277\n"
        "status=Charging temp=265 volts=3710000 current=-280000\n"
        "END-PMSG-47e399c277\n";
    assert(ri_factory_pmsg_sysctl(&req) == ENODATA && maps == 1 && unmaps == 1);
    root = false;
    assert(ri_factory_pmsg_sysctl(&req) == EPERM && maps == 1);
    root = true;
    req.oldlen--;
    assert(ri_factory_pmsg_sysctl(&req) == EINVAL && maps == 1);
    req.oldlen++;
    excluded = false;
    assert(ri_factory_pmsg_sysctl(&req) == ENOTSUP && maps == 1);
    excluded = true;
    store[0] = 0x43474244;
    store[1] = store[2] = sizeof(fixture) - 1;
    memcpy(store + 3, fixture, sizeof(fixture) - 1);
    assert(!ri_factory_pmsg_sysctl(&req) && !strcmp(out, fixture) && maps == 2 && unmaps == 2);
    memset(out, 0, sizeof(out));
    unsigned char *bytes = (unsigned char *)(store + 3);
    bytes[0] = 'X';
    assert(ri_factory_pmsg_sysctl(&req) == ENODATA && !out[0]);
    bytes[0] = 'R';
    bytes[43] = 0;
    assert(ri_factory_pmsg_sysctl(&req) == ENODATA && !out[0]);
    store[1] = store[2] = 8192;
    assert(ri_factory_pmsg_sysctl(&req) == ENODATA && !out[0] && maps == unmaps);
    puts("Factory pmsg admission, bounds, framing and printable-only extraction passed.");
}
