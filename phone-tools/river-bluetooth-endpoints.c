/* Inventory the native Bluetooth endpoints without opening any of them. */
#include <IOKit/IOKitLib.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#include "river-bluetooth-control.h"

static void
report_path(const char *path, int character_device)
{
    struct stat info;
    if (stat(path, &info) != 0) {
        printf("path %s: %s\n", path, errno == ENOENT ? "absent" : strerror(errno));
        return;
    }
    int matches = character_device ? S_ISCHR(info.st_mode) : S_ISREG(info.st_mode);
    printf("path %s: %s\n", path, matches ? "present" : "unexpected file type");
}

static void
report_io_service(const char *name)
{
    CFMutableDictionaryRef match = IOServiceNameMatching(name);
    if (!match) {
        printf("service %s: matching unavailable\n", name);
        return;
    }
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, match);
    printf("service %s: %s\n", name, service ? "present" : "absent");
    if (service) IOObjectRelease(service);
}

static void
report_control(void)
{
    static const char *const names[] = {
        RIVER_BT_CONTROL, "com.apple.uart.sk.bluetooth",
    };
    int fd = socket(PF_SYSTEM, SOCK_DGRAM, RIVER_SYSPROTO_CONTROL);
    if (fd < 0) {
        perror("Bluetooth control lookup");
        return;
    }
    for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); i++) {
        struct river_control_info info = { 0 };
        strlcpy(info.name, names[i], sizeof(info.name));
        int result = ioctl(fd, RIVER_CTLIOCGINFO, &info);
        printf("control %s: %s\n", names[i], result == 0 ? "registered" : strerror(errno));
    }
    close(fd);
}

int
main(void)
{
    static const char *const devices[] = {
        "/dev/cu.bluetooth", "/dev/uart.bluetooth", "/dev/btwake", "/dev/btpoweroff",
    };
    static const char *const services[] = {
        "bluetooth", "marconi-bt", "AppleBTHci", "AppleConvergedIPCOLYBTControl",
    };
    report_path("/usr/sbin/bluetoothd", 0);
    report_path("/usr/sbin/BlueTool", 0);
    for (unsigned i = 0; i < sizeof(devices) / sizeof(devices[0]); i++) report_path(devices[i], 1);
    for (unsigned i = 0; i < sizeof(services) / sizeof(services[0]); i++) report_io_service(services[i]);
    report_control();
    return 0;
}
