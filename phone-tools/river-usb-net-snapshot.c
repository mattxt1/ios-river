/* Read the running River CDC-ECM interface without touching controller registers. */
#include <arpa/inet.h>
#include <errno.h>
#include <ifaddrs.h>
#include <inttypes.h>
#include <mach/mach_time.h>
#include <net/if.h>
#include <net/route.h>
#include <stdio.h>
#include <string.h>
#include <sys/sysctl.h>
#include <sys/time.h>

static void usb_counters(unsigned index)
{
    // An interface-specific NET_RT_IFLIST2 dump contains one if_msghdr2 and
    // address records. Retain the real 64-bit kernel counters.
    int mib[] = {CTL_NET, PF_ROUTE, 0, 0, NET_RT_IFLIST2, (int)index};
    unsigned char buffer[8192];
    size_t size = sizeof(buffer);
    if (sysctl(mib, sizeof(mib) / sizeof(mib[0]), buffer, &size, NULL, 0) != 0) {
        printf("counters_errno=%d\n", errno);
        return;
    }
    for (size_t offset = 0; size - offset >= sizeof(struct if_msghdr2);) {
        struct if_msghdr2 row;
        memcpy(&row, buffer + offset, sizeof(row));
        if (!row.ifm_msglen || row.ifm_msglen > size - offset) break;
        if (row.ifm_version == RTM_VERSION && row.ifm_type == RTM_IFINFO2 &&
            row.ifm_msglen >= sizeof(row) && row.ifm_index == index) {
            const struct if_data64 *stats = &row.ifm_data;
            printf("rx_packets=%" PRIu64 "\ntx_packets=%" PRIu64 "\nrx_bytes=%" PRIu64
                "\ntx_bytes=%" PRIu64 "\nrx_errors=%" PRIu64 "\ntx_errors=%" PRIu64 "\n",
                stats->ifi_ipackets, stats->ifi_opackets, stats->ifi_ibytes, stats->ifi_obytes,
                stats->ifi_ierrors, stats->ifi_oerrors);
            return;
        }
        offset += row.ifm_msglen;
    }
    puts("counters=unavailable");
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
    const uint64_t ns = (uint64_t)((__uint128_t)mach_continuous_time() * scale.numer / scale.denom);
    printf("version=1\nboot_seconds=%lld\nboot_microseconds=%d\ncontinuous_ns=%" PRIu64 "\n",
        (long long)boot.tv_sec, boot.tv_usec, ns);

    unsigned index = if_nametoindex("ue0");
    printf("ue0_index=%u\n", index);
    struct ifaddrs *interfaces = NULL;
    if (getifaddrs(&interfaces) != 0) {
        printf("addresses_errno=%d\n", errno);
    } else {
        for (struct ifaddrs *row = interfaces; row; row = row->ifa_next) {
            if (!row->ifa_name || strcmp(row->ifa_name, "ue0") || !row->ifa_addr ||
                row->ifa_addr->sa_family != AF_INET) continue;
            const struct sockaddr_in *address = (const struct sockaddr_in *)row->ifa_addr;
            char ip[INET_ADDRSTRLEN];
            if (inet_ntop(AF_INET, &address->sin_addr, ip, sizeof(ip)))
                printf("ue0_ipv4=%s flags=%#x\n", ip, row->ifa_flags);
        }
        freeifaddrs(interfaces);
    }
    if (index) usb_counters(index);
    puts("end=1");
    return ferror(stdout) ? 1 : 0;
}
