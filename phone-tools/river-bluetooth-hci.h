#ifndef RIVER_BLUETOOTH_HCI_H_
#define RIVER_BLUETOOTH_HCI_H_

#include "river-bluetooth-control.h"
#include <errno.h>
#include <poll.h>
#include <stdbool.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

static inline int
river_hci_open(void)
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

static inline unsigned
river_hci_le16(const uint8_t *data)
{
    return data[0] | (unsigned)data[1] << 8;
}

static inline uint64_t
river_hci_now_ms(void)
{
    struct timespec current;
    clock_gettime(CLOCK_MONOTONIC, &current);
    return (uint64_t)current.tv_sec * 1000 + (uint64_t)current.tv_nsec / 1000000;
}

static inline bool
river_hci_read_exact(int fd, uint8_t *bytes, unsigned length, uint64_t deadline)
{
    while (length) {
        uint64_t now = river_hci_now_ms();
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

static inline bool
river_hci_command(int fd, unsigned opcode, uint8_t *reply, unsigned expected)
{
    uint8_t command[] = { 1, opcode & 255, opcode >> 8, 0 };
    /* Split the H4 type from its command header across two writes. */
    if (write(fd, command, 1) != 1 || write(fd, command + 1, 3) != 3) return false;
    uint64_t deadline = river_hci_now_ms() + 2000;
    for (unsigned i = 0; i < 8; i++) {
        uint8_t header[3], event[255];
        if (!river_hci_read_exact(fd, header, sizeof(header), deadline)) return false;
        if (header[0] != 4) {
            errno = EPROTO;
            return false;
        }
        if (!river_hci_read_exact(fd, event, header[2], deadline)) return false;
        if (header[1] != 0x0e || header[2] < 3 || river_hci_le16(event + 1) != opcode) continue;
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

#endif
