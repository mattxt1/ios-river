/* Bounded H4 transport verification with read-only controller commands. */
#include "river-bluetooth-control.h"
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

static int
open_control(void)
{
    struct river_control_info info = { .name = RIVER_BT_CONTROL };
    int fd = socket(PF_SYSTEM, SOCK_STREAM, RIVER_SYSPROTO_CONTROL);
    if (fd < 0) return -1;
    if (!ioctl(fd, RIVER_CTLIOCGINFO, &info)) {
        struct river_control_address address = {
            .length = sizeof(address), .family = AF_SYSTEM,
            .sysaddr = RIVER_AF_SYS_KERNCONTROL, .id = info.id,
        };
        struct timeval send_timeout = { .tv_sec = 2 };
        if (!setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &send_timeout, sizeof(send_timeout)) &&
            !connect(fd, (const struct sockaddr *)&address, sizeof(address))) return fd;
    }
    int error = errno;
    close(fd);
    errno = error;
    return -1;
}

static unsigned
le16(const uint8_t *data)
{
    return data[0] | (unsigned)data[1] << 8;
}

static uint64_t
monotonic_ms(void)
{
    struct timespec current;
    clock_gettime(CLOCK_MONOTONIC, &current);
    return (uint64_t)current.tv_sec * 1000 + (uint64_t)current.tv_nsec / 1000000;
}

static bool
read_exact(int fd, uint8_t *bytes, unsigned length, uint64_t deadline)
{
    while (length) {
        uint64_t now = monotonic_ms();
        if (now >= deadline) {
            errno = ETIMEDOUT;
            return false;
        }
        struct pollfd poll_fd = { .fd = fd, .events = POLLIN };
        int ready = poll(&poll_fd, 1, (int)(deadline - now));
        if (ready < 0 && errno == EINTR) continue;
        if (ready <= 0) {
            if (!ready) errno = ETIMEDOUT;
            return false;
        }
        ssize_t count = read(fd, bytes, length);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) {
            if (!count) errno = ECONNRESET;
            return false;
        }
        bytes += count;
        length -= (unsigned)count;
    }
    return true;
}

static bool
read_command(int fd, unsigned opcode, uint8_t *reply, unsigned expected)
{
    uint8_t command[] = { 1, opcode & 255, opcode >> 8, 0 };
    /* Split the H4 type from its command header across two writes. */
    if (write(fd, command, 1) != 1 || write(fd, command + 1, 3) != 3) return false;
    uint64_t deadline = monotonic_ms() + 2000;
    for (unsigned i = 0; i < 8; i++) {
        uint8_t header[3], event[255];
        if (!read_exact(fd, header, sizeof(header), deadline)) return false;
        if (header[0] != 4) {
            errno = EPROTO;
            return false;
        }
        if (!read_exact(fd, event, header[2], deadline)) return false;
        if (header[1] != 0x0e || header[2] < 3 || le16(event + 1) != opcode) continue;
        if (header[2] != expected + 4 || event[3]) {
            errno = EPROTO;
            return false;
        }
        memcpy(reply, event + 4, expected);
        return true;
    }
    errno = EPROTO;
    return false;
}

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
        int competing = open_control();
        if (competing >= 0) {
            close(competing);
            errno = EPROTO;
            return false;
        }
        if (errno != EBUSY) return false;
        puts("Exclusive stream ownership verified");
    }
    if (!read_command(fd, 0x1001, version, 8)) return false;
    printf("HCI version=%#x manufacturer=%#x LMP subversion=%#x\n",
        version[0], le16(version + 4), le16(version + 6));

    if (first) {
        uint8_t address[6], buffers[7];
        if (!read_command(fd, 0x1009, address, sizeof(address)) ||
            !read_command(fd, 0x1005, buffers, sizeof(buffers))) return false;
        bool zero = true, ones = true;
        for (unsigned i = 0; i < sizeof(address); i++) {
            zero &= address[i] == 0;
            ones &= address[i] == 255;
        }
        printf("Controller address=%s ACL packet bytes=%u ACL packet count=%u\n",
            zero ? "all-zero" : ones ? "all-ones" : "nonempty",
            le16(buffers), le16(buffers + 3));
    }
    return true;
}

int
main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    uint8_t versions[2][8];
    for (unsigned session = 0; session < 2; session++) {
        int fd = open_control();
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
