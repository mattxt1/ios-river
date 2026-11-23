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

enum { RIVER_HCI_EVENT_FRAME_MAX = 3 + 255 };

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
river_hci_read_event(int fd, uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX], uint64_t deadline)
{
    if (!river_hci_read_exact(fd, frame, 1, deadline)) return false;
    if (frame[0] != 4) {
        errno = EPROTO;
        return false;
    }
    /* A timeout between header and payload leaves the stream out of sync. */
    if (river_hci_read_exact(fd, frame + 1, 2, deadline) &&
        river_hci_read_exact(fd, frame + 3, frame[2], deadline)) return true;
    if (errno == ETIMEDOUT) errno = EPROTO;
    return false;
}

/* Return the matching H4 event without discarding the status or parameters. */
static inline bool
river_hci_command_with_parameters(int fd, unsigned opcode, const uint8_t *parameters,
    uint8_t parameter_count, uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX],
    unsigned *length, bool accept_failure_status)
{
    uint8_t command[] = { 1, opcode & 255, opcode >> 8, parameter_count };
    /* Split the H4 type from its command header across two writes. */
    if (write(fd, command, 1) != 1 || write(fd, command + 1, 3) != 3) return false;
    if (parameter_count && write(fd, parameters, parameter_count) != parameter_count) return false;
    uint64_t deadline = river_hci_now_ms() + 2000;
    for (unsigned i = 0; i < 64; i++) {
        if (!river_hci_read_event(fd, frame, deadline)) return false;
        bool complete = frame[1] == 0x0e && frame[2] >= 3 && river_hci_le16(frame + 4) == opcode;
        bool refused = accept_failure_status && frame[1] == 0x0f && frame[2] == 4 &&
            frame[3] != 0 && river_hci_le16(frame + 5) == opcode;
        if (!complete && !refused) continue;
        *length = 3 + frame[2];
        return true;
    }
    errno = EPROTO;
    return false;
}

static inline bool
river_hci_command_reply(int fd, unsigned opcode, uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX],
    unsigned *length, bool accept_failure_status)
{
    return river_hci_command_with_parameters(fd, opcode, NULL, 0, frame, length, accept_failure_status);
}

static inline bool
river_hci_command_complete(int fd, unsigned opcode, uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX],
    unsigned *length)
{
    return river_hci_command_reply(fd, opcode, frame, length, false);
}

static inline bool
river_hci_command(int fd, unsigned opcode, uint8_t *reply, unsigned expected)
{
    uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX];
    unsigned length;
    if (!river_hci_command_complete(fd, opcode, frame, &length)) return false;
    if (expected > 251 || length != expected + 7 || frame[6]) {
        errno = EPROTO;
        return false;
    }
    memcpy(reply, frame + 7, expected);
    return true;
}

#endif
