#ifndef RIVER_BLUETOOTH_CONTROL_H_
#define RIVER_BLUETOOTH_CONTROL_H_

#include <stdint.h>
#include <sys/ioctl.h>

/* XNU bsd/sys/kern_control.h and sys_domain.h are absent from the iOS SDK. */
struct river_control_info {
    uint32_t id;
    char name[96];
};
struct river_control_address {
    uint8_t length;
    uint8_t family;
    uint16_t sysaddr;
    uint32_t id;
    uint32_t unit;
    uint32_t reserved[5];
};
_Static_assert(sizeof(struct river_control_info) == 100, "Darwin ctl_info ABI");
_Static_assert(sizeof(struct river_control_address) == 32, "Darwin sockaddr_ctl ABI");
#define RIVER_CTLIOCGINFO _IOWR('N', 3, struct river_control_info)
#define RIVER_SYSPROTO_CONTROL 2
#define RIVER_AF_SYS_KERNCONTROL 2
#define RIVER_BT_CONTROL "com.apple.uart.bluetooth"

#endif
