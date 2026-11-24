#include "adc-control.h"
#include "adc-spmi-v2.h"
#include "thermistor.h"

#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>

typedef uintptr_t vm_offset_t;
typedef const void *DTEntry;
struct sysctl_oid { int unused; };
struct sysctl_req { char *oldptr; size_t oldlen; void *newptr; };
#define SYSCTL_HANDLER_ARGS (struct sysctl_oid *oidp, struct sysctl_req *req)
#define SYSCTL_PROC(...)
enum { kSuccess = 0 };

enum {
    CORE = 0x0200f000, CONFIGURATION = 0x0200a000, ADC_OBSERVER = 0x02cf8000,
    ADC_WRITER = 0x024f8000, REVID = 0x02c20000, CHARGER = 0x02d00000, BATIF = 0x02d08000,
};

static int ri_power_ready;
static int ri_power_busy;
static uint32_t opt_in;
static uint32_t profile;
static bool root_user;
static bool wrong_owner;
static bool duplicate_adc;
static bool charge_enabled;
static bool start_timeout;
static bool poisoned;
static bool lock_held;
static unsigned maps;
static uint64_t ticks;
static uint8_t configuration[6];
static const uint8_t original_configuration[6] = {0x18, 0x80, 6, 0, 0, 0};
static uint32_t fifo[2];
static unsigned io_commands;
static uint32_t commands[3];
static uint64_t completion;

static vm_offset_t ri_map(vm_offset_t address)
{
    maps++;
    assert(address == CORE || address == CONFIGURATION || address == ADC_OBSERVER ||
        address == ADC_WRITER || address == REVID || address == CHARGER || address == BATIF);
    return address;
}

static uint32_t ri_rd(vm_offset_t address, unsigned offset)
{
    switch (address) {
    case CORE:
        switch (offset) {
        case 0: return 0x20010000;
        case 0x810: return 0x20100;
        case 0x87c: return 0x23100;
        case 0x880: return 0x21000;
        case 0x884: return 0x21200;
        case 0xc00: return duplicate_adc ? 0x23100 : 0;
        default: return 0;
        }
    case CONFIGURATION:
        assert(offset == 0x77c);
        return wrong_owner ? 1 : 0;
    case ADC_WRITER:
        assert(lock_held && offset == 8);
        return start_timeout ? 0 : 1;
    case ADC_OBSERVER:
        assert(lock_held && offset == 0x1c);
        return (uint32_t)configuration[4] | (uint32_t)configuration[5] << 8;
    default:
        assert(false);
        return 0;
    }
}

static void ri_wr(vm_offset_t address, unsigned offset, uint32_t value)
{
    assert(lock_held && address == ADC_WRITER);
    if (offset == 0x10 || offset == 0x14) {
        fifo[(offset - 0x10) / 4] = value;
        return;
    }
    assert(offset == 0 && io_commands < 3);
    commands[io_commands++] = value;
    switch (value) {
    case 0x425:
        assert(!charge_enabled && configuration[4] == 0);
        for (unsigned i = 0; i < 4; i++) {
            configuration[i] = (uint8_t)(fifo[0] >> (i * 8));
        }
        configuration[4] = (uint8_t)fifo[1];
        configuration[5] = 0;
        assert(configuration[2] == 0x4a && configuration[4] == 0x80);
        completion = ticks + 200;
        break;
    case 0x460:
        assert(fifo[0] == 0);
        configuration[4] = 0;
        completion = 0;
        break;
    case 0x423:
        assert(configuration[4] == 0);
        for (unsigned i = 0; i < 4; i++) {
            configuration[i] = (uint8_t)(fifo[0] >> (i * 8));
        }
        break;
    default:
        assert(false);
    }
}

static bool ri_spmi_read_locked(vm_offset_t address, unsigned offset,
    unsigned count, uint32_t *result, bool *timeout)
{
    assert(address == ADC_OBSERVER && lock_held);
    *timeout = false;
    switch (offset) {
    case 0x08:
        assert(count == 1);
        *result = !completion ? 0 : ticks < completion ? 2 : 1;
        break;
    case 0x42:
        assert(count == 6);
        *result = (uint32_t)configuration[0] | (uint32_t)configuration[1] << 8 |
            (uint32_t)configuration[2] << 16 | (uint32_t)configuration[3] << 24;
        break;
    case 0x50: case 0x51:
        assert(count == 1 && completion && ticks >= completion);
        *result = offset == 0x50 ? 0x10 : 0x48;
        break;
    default:
        assert(false);
    }
    return true;
}

static bool ri_spmi_acquire(void)
{
    assert(!lock_held);
    return lock_held = !poisoned;
}

static void ri_spmi_release(bool timeout)
{
    assert(lock_held);
    lock_held = false;
    poisoned |= timeout;
}

static bool ri_power_read(vm_offset_t address, unsigned offset, unsigned count, uint32_t *output)
{
    assert(count == 1 && !lock_held);
    if (poisoned) {
        return false;
    }
    if (address == REVID) {
        assert(offset == 4 || offset == 5);
        *output = offset == 4 ? 0x51 : 0x25;
    } else if (address == CHARGER) {
        assert(offset == 0x42 || offset == 6);
        *output = offset == 0x42 ? (unsigned)charge_enabled : 7;
    } else {
        assert(address == BATIF && offset == 0x10);
        *output = 0;
    }
    return true;
}

static void delay(unsigned us) { ticks += us; }
static uint64_t mach_absolute_time(void) { return ticks; }
static void absolutetime_to_nanoseconds(uint64_t value, uint64_t *ns) { *ns = value * 1000; }
static bool kauth_cred_get(void) { return root_user; }
static bool kauth_cred_issuser(bool is_root) { return is_root; }

static int SecureDTLookupEntry(DTEntry entry, const char *path, DTEntry *root)
{
    assert(!entry && strcmp(path, "/") == 0);
    *root = &profile;
    return kSuccess;
}

static int SecureDTGetProperty(DTEntry entry, const char *name, const void **property, unsigned *size)
{
    assert(entry == &profile);
    *size = sizeof(uint32_t);
    *property = strcmp(name, "river-battery-profile") == 0 ? &profile : &opt_in;
    return kSuccess;
}

static int sysctl_handle_string(struct sysctl_oid *oidp, const char *data, int unused,
    struct sysctl_req *request)
{
    (void)oidp;
    (void)unused;
    if (strlen(data) + 1 > request->oldlen) {
        return ENOMEM;
    }
    memcpy(request->oldptr, data, strlen(data) + 1);
    return 0;
}

#include "adc-xnu.h"

static void reset(void)
{
    ri_power_ready = 1;
    ri_power_busy = 0;
    opt_in = 1;
    profile = 2;
    root_user = true;
    wrong_owner = duplicate_adc = charge_enabled = start_timeout = poisoned = lock_held = false;
    maps = ticks = io_commands = completion = 0;
    ri_pack_adc_cache_state = 0;
    memcpy(configuration, original_configuration, sizeof(configuration));
}

int main(void)
{
    char buffer[256];
    struct sysctl_req req = { .oldptr = buffer, .oldlen = sizeof(buffer) };
    reset();
    opt_in = 0;
    assert(ri_pack_adc_sysctl(NULL, &req) == ENOTSUP && !maps);
    opt_in = 1;
    profile = 1;
    assert(ri_pack_adc_sysctl(NULL, &req) == ENOTSUP && !maps);
    profile = 2;
    root_user = false;
    assert(ri_pack_adc_sysctl(NULL, &req) == EPERM && !maps);
    root_user = true;
    req.newptr = buffer;
    assert(ri_pack_adc_sysctl(NULL, &req) == EPERM && !maps);
    req.newptr = NULL;
    req.oldlen = 32;
    assert(ri_pack_adc_sysctl(NULL, &req) == EINVAL && !maps);
    req.oldlen = sizeof(buffer);

    reset();
    wrong_owner = true;
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && !io_commands &&
        strstr(buffer, "route=write_owner start=0 ack=0"));
    reset();
    duplicate_adc = true;
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && !io_commands &&
        strstr(buffer, "route=peripheral_map start=0 ack=0"));
    reset();
    charge_enabled = true;
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && !io_commands &&
        strstr(buffer, "route=charger_state start=0 ack=0"));
    reset();
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && strstr(buffer, "outcome=completed"));
    assert(io_commands == 3 && commands[0] == 0x425 && commands[1] == 0x460 && commands[2] == 0x423);
    assert(memcmp(configuration, original_configuration, sizeof(configuration)) == 0);
    unsigned previous_maps = maps;
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && io_commands == 3 && maps == previous_maps);

    reset();
    start_timeout = true;
    assert(ri_pack_adc_sysctl(NULL, &req) == 0 && strstr(buffer, "reason=2 route=ready start=1 ack=0"));
    assert(poisoned && io_commands == 1 && commands[0] == 0x425 && !lock_held && !ri_power_busy);
    puts("XNU ADC adapter permission, fixed register, cache and timeout tests passed.");
}
