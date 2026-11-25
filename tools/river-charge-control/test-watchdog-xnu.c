#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "charger-pmic.h"
#include "watchdog.h"

typedef unsigned long vm_offset_t;
typedef int DTEntry;
static const unsigned ppid[] = {0x201, 0x210, 0x211, 0x213, 0x215, 0x216};
static int ri_power_ready, ri_power_busy;
static uint32_t opt_in;
static bool root, held, duplicate;
static uint8_t banks[6][256];
static unsigned maps, writes;
static bool chgr_owner_changed;

#define kSuccess 0
#define CTLTYPE_STRING 1
#define CTLFLAG_RD 2
#define CTLFLAG_RW 4
#define CTLFLAG_LOCKED 8
#define SYSCTL_PROC(a,b,c,d,e,f,g,h,i)
#define SYSCTL_HANDLER_ARGS (void *oidp __attribute__((unused)), unsigned arg2, struct sysctl_req *req)
#define SYSCTL_IN(req, value, size) (memcpy((value), (req)->newptr, (size)), 0)
#define SYSCTL_OUT(req, value, size) mock_copyout((req), (value), (size))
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
static int mock_copyout(struct sysctl_req *req, const char *result, size_t bytes)
{
    assert(bytes == strlen(result) + 1 && bytes <= req->oldlen);
    memcpy(req->oldptr, result, bytes);
    return 0;
}
static vm_offset_t ri_map(vm_offset_t address) { maps++; return address; }
static uint32_t ri_rd(vm_offset_t address, unsigned reg)
{
    if (address == 0x0200a000) {
        assert(reg == 0x714 || reg == 0x704);
        return reg == 0x704 && chgr_owner_changed ? 1 : 0;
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
    assert(held && (addr == 0x02c28000 || addr == 0x02c08000 || addr == 0x02c10000 ||
                    addr == 0x02c18000 || addr == 0x02c20000));
    *timeout = false;
    return ri_power_read(addr, reg, count, value);
}
static bool ri_spmi_write_locked(vm_offset_t addr, unsigned reg, uint8_t value, bool *timeout)
{
    assert(held && (addr == 0x02428000 || addr == 0x02408000));
    *timeout = false;
    if (addr == 0x02428000) {
        assert((reg == 0x51 || reg == 0x53 || (reg == 0x43 && value == 1)) &&
            banks[1][0x42] == 0 && banks[1][0x06] == 7);
        banks[5][reg] = value;
    } else {
        assert(reg == RIVER_CHGR_ENABLE || reg == RIVER_CHGR_FCC || reg == RIVER_CHGR_FV);
        banks[1][reg] = value;
        if (reg == RIVER_CHGR_ENABLE) {
            banks[1][RIVER_CHGR_STATUS] = (value & 1) ? 3 : 7;
        }
    }
    writes++;
    return true;
}

#include "watchdog-xnu.h"
#include "charger-xnu.h"

static bool verified_source(struct ri_chgr_port *port, const struct river_charge_permit *permit)
{ return port->permit == permit && permit->source_generation == 1; }

static bool verified_cutoff(struct ri_chgr_port *port, const struct river_charge_permit *permit)
{ return port->permit == permit && permit->expires_ms == 125; }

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

    struct river_charge_permit permit = {.sample_id = 1, .source_generation = 1, .expires_ms = 125,
        .limits = {300000, 4200000}};
    struct ri_chgr_port port = {.permit = &permit, .verify_source = verified_source};
    assert(!ri_chgr_port_bind(&port, &ri_wdog_probe));
    ri_power_busy = 1;
    chgr_owner_changed = true;
    assert(!ri_chgr_port_bind(&port, &ri_wdog_probe));
    chgr_owner_changed = false;
    assert(ri_chgr_port_bind(&port, &ri_wdog_probe));
    assert(!ri_chgr_port_io.write(&port, RIVER_CHGR_ENABLE, 1, 1) && writes == 4);
    assert(!ri_chgr_port_io.write(&port, RIVER_CHGR_STATUS, 1, 1) && writes == 4);
    port.verify_cutoff = verified_cutoff;
    banks[3][0x10] = 0x18;
    assert(!ri_chgr_port_io.write(&port, RIVER_CHGR_ENABLE, 1, 1) && writes == 4);
    banks[3][0x10] = 0x10;
    struct river_chgr_limits_state saved = {0};
    assert(river_chgr_prepare_limits(&saved, &ri_chgr_port_io, &port, &permit));
    assert(river_chgr_enable(&ri_chgr_port_io, &port, &permit) && writes == 7);
    assert(!ri_chgr_port_io.write(&port, RIVER_CHGR_FCC, 0xff, 50) && writes == 7);
    assert(river_chgr_disable(&ri_chgr_port_io, &port));
    assert(river_chgr_restore_limits(&saved, &ri_chgr_port_io, &port));
    assert(writes == 10 && !banks[1][0x42] && banks[1][0x06] == 7 && !held);
    puts("River XNU charge port verifies owner, cutoff and physical input before writes.");

    ri_power_busy = 0;
    ri_wdog_probe = (struct ri_wdog_probe){0};
    banks[5][0x18] = 0;
    command = 3;
    assert(!ri_wdog_probe_sysctl(NULL, 3, &request) && writes == 12 && strstr(response, "configured=1"));
    command = 4;
    assert(!ri_wdog_probe_sysctl(NULL, 4, &request) && writes == 13 && banks[5][0x43] == 1);
    assert(ri_wdog_probe_sysctl(NULL, 4, &request) == ENOTSUP && writes == 13);
    banks[5][0x10] = 2;
    request.newptr = NULL;
    assert(!ri_wdog_probe_sysctl(NULL, 0, &request) && strstr(response, "latch=0 bark=1") &&
           strstr(response, "realtime=0x2"));
    request.newptr = &command;
    command = 2;
    assert(!ri_wdog_probe_sysctl(NULL, 2, &request) && writes == 15 && strstr(response, "saved=0"));
    puts("River attached-source watchdog mode is explicit and preserves charger disable.");
}
