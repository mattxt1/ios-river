/* Bounded H4 transport verification with read-only controller commands. */
#include "river-bluetooth-hci.h"
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static bool
check_session(int fd, bool first, uint8_t version[8])
{
    struct termios original, changed, actual;
    socklen_t length = sizeof(original);
    if (getsockopt(fd, RIVER_SYSPROTO_CONTROL, TIOCGETA, &original, &length) ||
        length != sizeof(original)) return false;
    changed = original;
    cfmakeraw(&changed);
    changed.c_ispeed = changed.c_ospeed = 3000000;
    if (setsockopt(fd, RIVER_SYSPROTO_CONTROL, TIOCSETA, &changed, sizeof(changed)) ||
        getsockopt(fd, RIVER_SYSPROTO_CONTROL, TIOCGETA, &actual, &length) ||
        length != sizeof(actual) || actual.c_ospeed != changed.c_ospeed ||
        actual.c_iflag != changed.c_iflag) {
        return false;
    }
    puts("H4 termios round-trip verified");
    if (first) {
        int competing = river_hci_open();
        if (competing >= 0) {
            close(competing);
            errno = EPROTO;
            return false;
        }
        if (errno != EBUSY) return false;
        puts("Exclusive stream ownership verified");
    }
    if (!river_hci_command(fd, 0x1001, version, 8)) return false;
    printf("HCI version=%#x manufacturer=%#x LMP subversion=%#x\n",
        version[0], river_hci_le16(version + 4), river_hci_le16(version + 6));

    if (first) {
        uint8_t address[6], buffers[7];
        if (!river_hci_command(fd, 0x1009, address, sizeof(address)) ||
            !river_hci_command(fd, 0x1005, buffers, sizeof(buffers))) return false;
        bool zero = true, ones = true;
        for (unsigned i = 0; i < sizeof(address); i++) {
            zero &= address[i] == 0;
            ones &= address[i] == 255;
        }
        printf("Controller address=%s ACL packet bytes=%u ACL packet count=%u\n",
            zero ? "all-zero" : ones ? "all-ones" : "nonempty",
            river_hci_le16(buffers), river_hci_le16(buffers + 3));
    }
    return true;
}

int
main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    uint8_t versions[2][8];
    for (unsigned session = 0; session < 2; session++) {
        int fd = river_hci_open();
        if (fd < 0) {
            fprintf(stderr, "H4 session %u open failed: %s\n", session + 1, strerror(errno));
            return 1;
        }
        printf("H4 stream session %u opened\n", session + 1);
        bool passed = check_session(fd, session == 0, versions[session]);
        int error = errno;
        close(fd);
        if (!passed) {
            errno = error;
            perror("check H4 stream");
            return 1;
        }
        printf("H4 stream session %u closed\n", session + 1);
        if (session == 0) usleep(250000);
    }
    if (memcmp(versions[0], versions[1], sizeof(versions[0]))) {
        fputs("Controller version changed across reopen\n", stderr);
        return 1;
    }
    return 0;
}
