#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "watchdog.h"

typedef unsigned long vm_offset_t;
typedef int DTEntry;
static const unsigned ppid[] = {0x201, 0x210, 0x211, 0x213, 0x215, 0x216};
static int ri_power_ready, ri_power_busy;
static uint32_t opt_in;
static bool root, held, duplicate;
static uint8_t banks[6][256];
static unsigned maps, writes;

#define kSuccess 0
#define CTLTYPE_STRING 1
#define CTLFLAG_RD 2
#define CTLFLAG_RW 4
#define CTLFLAG_LOCKED 8
#define SYSCTL_PROC(a,b,c,d,e,f,g,h,i)
#define SYSCTL_HANDLER_ARGS (void *oidp, unsigned arg2, struct sysctl_req *req)
#define SYSCTL_IN(req, value, size) (memcpy((value), (req)->newptr, (size)), 0)
struct sysctl_req { const void *newptr; size_t newlen; char *oldptr; size_t oldlen; };
static int SecureDTLookupEntry(void *start, const char *path, DTEntry *entry)
{
    assert(!start && !strcmp(path, "/"));
    *entry = 1;
    return 0;
}
static int SecureDTGetProperty(DTEntry entry, const char *name, const void **data, unsigned *size)
{
    assert(entry == 1 && !strcmp(name, "river-wdog-test"));
    *data = &opt_in;
    *size = sizeof(opt_in);
    return 0;
}
static int kauth_cred_get(void) { return 1; }
static bool kauth_cred_issuser(int uid) { assert(uid == 1); return root; }
static int sysctl_handle_string(void *oid, const char *result, int zero, struct sysctl_req *req)
{
    assert(!oid && !zero && strlen(result) < req->oldlen);
    strcpy(req->oldptr, result);
    return 0;
}
static vm_offset_t ri_map(vm_offset_t address) { maps++; return address; }
static uint32_t ri_rd(vm_offset_t address, unsigned reg)
{
    if (address == 0x0200a000) {
        assert(reg == 0x714);
        return 0;
    }
    assert(address == 0x0200f000);
    if (!reg) return 0x20010000;
    unsigned entry = (reg - 0x800) / 4;
    if (duplicate && entry == 450) return 0x216 << 8;
    return entry < 6 ? ppid[entry] << 8 : 0;
}
static bool ri_power_read(vm_offset_t addr, unsigned reg, unsigned count, uint32_t *value)
{
    assert(addr >= 0x02c00000 && count == 1 && reg < 256);
    unsigned bank = (unsigned)(addr - 0x02c00000) / 0x8000;
    assert(bank < 6);
    *value = banks[bank][reg];
    return true;
}
static bool ri_spmi_acquire(void) { assert(!held); held = true; return true; }
static void ri_spmi_release(bool timeout) { assert(held && !timeout); held = false; }
static bool ri_spmi_read_locked(vm_offset_t addr, unsigned reg, unsigned count, uint32_t *value, bool *timeout)
{
    assert(held && addr == 0x02c28000);
    *timeout = false;
    return ri_power_read(addr, reg, count, value);
}
static bool ri_spmi_write_locked(vm_offset_t addr, unsigned reg, uint8_t value, bool *timeout)
{
    assert(held && addr == 0x02428000 && (reg == 0x51 || reg == 0x53));
    assert(banks[1][0x42] == 0 && banks[1][0x06] == 7);
    *timeout = false;
    banks[5][reg] = value;
    writes++;
    return true;
}

#include "watchdog-xnu.h"

int main(void)
{
    uint32_t command = 1;
    char response[256];
    struct sysctl_req request = {NULL, 0, response, sizeof(response)};
    ri_power_ready = 1;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == EPERM && !maps);
    root = true;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == ENOTSUP && !maps);
    opt_in = 1;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == EINVAL && !maps);
    request.newptr = &command;
    request.newlen = sizeof(command);
    assert(ri_wdog_probe_sysctl(NULL, 2, &request) == EINVAL && !maps);
    ri_power_busy = 1;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == EBUSY && !maps);
    ri_power_busy = 0;
    duplicate = true;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == ENOTSUP && !writes);
    duplicate = false;
    ri_wdog_probe = (struct ri_wdog_probe){0};
    banks[0][4] = 0x51;
    banks[0][5] = 0x25;
    banks[1][6] = 7;
    banks[5][0x53] = 0x8f;
    banks[3][0x10] = 0x10;
    banks[4][0x0b] = 1;
    request.newptr = NULL;
    assert(ri_wdog_probe_sysctl(NULL, 0, &request) == 0 && !writes &&
           strstr(response, "configured=0 enable=0 timing=0x8f"));
    request.newptr = &command;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == EIO && !writes);
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == ENOTSUP && !writes);
    ri_wdog_probe = (struct ri_wdog_probe){0};
    banks[3][0x10] = 0;
    banks[4][0x0b] = 0;
    banks[2][0x0b] = 0x94;
    assert(ri_wdog_probe_sysctl(NULL, 1, &request) == 0 && writes == 2);
    assert(strstr(response, "configured=1") && strstr(response, "cutoff_verified=0"));
    banks[2][0x0b] = 0x95;
    banks[3][0x10] = 0x10;
    banks[4][0x0b] = 1;
    banks[5][0x18] = 2;
    request.newptr = NULL;
    assert(ri_wdog_probe_sysctl(NULL, 0, &request) == 0 && writes == 2 && strstr(response, "bark=1"));
    request.newptr = &command;
    command = 2;
    banks[1][0x42] = 1;
    assert(ri_wdog_probe_sysctl(NULL, 2, &request) == EIO && writes == 2);
    banks[1][0x42] = 0;
    assert(ri_wdog_probe_sysctl(NULL, 2, &request) == 0 && writes == 4);
    assert(banks[5][0x51] == 0 && banks[5][0x53] == 0x8f && !held && !ri_power_busy);
    puts("River XNU watchdog request gates, latched bark, and disabled restoration passed.");
}
