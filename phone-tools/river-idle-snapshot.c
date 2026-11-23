/* One read-only power endpoint. No assertions, timers, or wake requests. */
#include <inttypes.h>
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <stdio.h>
#include <sys/sysctl.h>
#include <sys/time.h>

static uint64_t time_ns(uint64_t ticks, mach_timebase_info_data_t scale)
{
    return (uint64_t)((__uint128_t)ticks * scale.numer / scale.denom);
}

int main(int argc, char **argv)
{
    if (argc != 1) {
        fprintf(stderr, "usage: %s\n", argv[0]);
        return 2;
    }
    struct timeval boot = {0};
    size_t boot_size = sizeof(boot);
    mach_timebase_info_data_t scale;
    if (sysctlbyname("kern.boottime", &boot, &boot_size, NULL, 0) ||
        boot_size != sizeof(boot) || mach_timebase_info(&scale) != KERN_SUCCESS ||
        !scale.numer || !scale.denom) return 1;

    const uint64_t absolute_before = mach_absolute_time();
    const uint64_t continuous = mach_continuous_time();
    const uint64_t absolute_after = mach_absolute_time();
    printf("version=1\nboot_seconds=%lld\nboot_microseconds=%d\n",
        (long long)boot.tv_sec, boot.tv_usec);
    printf("absolute_before_ns=%" PRIu64 "\ncontinuous_ns=%" PRIu64 "\nabsolute_after_ns=%" PRIu64 "\n",
        time_ns(absolute_before, scale), time_ns(continuous, scale), time_ns(absolute_after, scale));

    host_cpu_load_info_data_t cpu;
    mach_msg_type_number_t counts = HOST_CPU_LOAD_INFO_COUNT;
    mach_port_t host = mach_host_self();
    kern_return_t status = host_statistics(host, HOST_CPU_LOAD_INFO, (host_info_t)&cpu, &counts);
    mach_port_deallocate(mach_task_self(), host);
    if (status == KERN_SUCCESS && counts == HOST_CPU_LOAD_INFO_COUNT) {
        printf("cpu_user=%u\ncpu_system=%u\ncpu_idle=%u\ncpu_nice=%u\n",
            cpu.cpu_ticks[CPU_STATE_USER], cpu.cpu_ticks[CPU_STATE_SYSTEM],
            cpu.cpu_ticks[CPU_STATE_IDLE], cpu.cpu_ticks[CPU_STATE_NICE]);
    } else {
        printf("cpu_unavailable=%d\n", status);
    }

    char battery[512] = {0};
    size_t battery_size = sizeof(battery) - 1;
    if (sysctlbyname("debug.river_battery", battery, &battery_size, NULL, 0) == 0 &&
        battery_size > 1 && battery_size < sizeof(battery) && battery[battery_size - 1] == '\0') {
        printf("battery=%s\n", battery);
    } else {
        puts("battery=unavailable");
    }
    puts("end=1");
    return ferror(stdout) ? 1 : 0;
}
