/* Fixed River development reboot command. No register or reboot-mode input. */
#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sysexits.h>
#include <sys/sysctl.h>
#include <unistd.h>

/* iPhoneOS SDK omits the Darwin reboot declaration. */
extern int reboot(int howto);

#define RIVER_REBOOT_FASTBOOT 0x40000000
#define RIVER_FASTBOOT_PROTOCOL 1

static int
read_uuid(const char *name, char uuid[37])
{
    size_t size = 37;
    if (sysctlbyname(name, uuid, &size, NULL, 0) != 0 ||
        size != 37 || uuid[36] != '\0') {
        return -1;
    }
    for (size_t i = 0; i < 36; i++) {
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (uuid[i] != '-') {
                return -1;
            }
        } else if (!isxdigit((unsigned char)uuid[i])) {
            return -1;
        }
    }
    return 0;
}

int
main(int argc, char **argv)
{
    if (argc != 2 || (strcmp(argv[1], "--status") != 0 &&
        strcmp(argv[1], "--reboot-to-bootloader") != 0)) {
        fputs("usage: river-reboot-fastboot --status | --reboot-to-bootloader\n", stderr);
        return EX_USAGE;
    }
    if (geteuid() != 0) {
        fputs("river-reboot-fastboot requires root\n", stderr);
        return EX_NOPERM;
    }

    int protocol = 0;
    size_t size = sizeof(protocol);
    char kernel_uuid[37], boot_uuid[37];
    if (sysctlbyname("debug.river_fastboot_protocol", &protocol, &size, NULL, 0) != 0 ||
        size != sizeof(protocol) || protocol != RIVER_FASTBOOT_PROTOCOL ||
        read_uuid("kern.uuid", kernel_uuid) != 0 ||
        read_uuid("kern.bootsessionuuid", boot_uuid) != 0) {
        fputs("river-reboot-fastboot is unavailable on this boot\n", stderr);
        return EX_UNAVAILABLE;
    }

    if (strcmp(argv[1], "--status") == 0) {
        printf("protocol=%d state=ready kernel_uuid=%s boot_session_uuid=%s\n",
            protocol, kernel_uuid, boot_uuid);
        return fflush(stdout) == 0 ? EX_OK : EX_IOERR;
    }

    printf("protocol=%d state=requesting kernel_uuid=%s boot_session_uuid=%s\n",
        protocol, kernel_uuid, boot_uuid);
    if (fflush(stdout) != 0) {
        return EX_IOERR;
    }
    if (reboot(RIVER_REBOOT_FASTBOOT) != 0) {
        perror("river-reboot-fastboot");
    } else {
        fputs("river-reboot-fastboot returned without resetting\n", stderr);
    }
    return EX_OSERR;
}
