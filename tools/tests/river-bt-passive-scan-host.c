/* Exercise the signed probe's wire sequence with an in-memory H4 peer. */
#include <assert.h>
#include <pthread.h>
#define main device_main
#include "../../phone-tools/river-bluetooth-passive-scan.c"
#undef main

static const uint8_t report[] = {4, 0x3e, 12, 2, 1, 0, 0, 1, 2, 3, 4, 5, 6, 0, 206};

static void
exchange(int fd, unsigned opcode, const uint8_t *parameters, uint8_t count,
    const uint8_t *output, uint8_t output_count, uint8_t status)
{
    uint8_t actual[12];
    assert(river_hci_read_exact(fd, actual, 4u + count, river_hci_now_ms() + 1500));
    assert(actual[0] == 1 && river_hci_le16(actual + 1) == opcode && actual[3] == count);
    if (count) assert(!memcmp(actual + 4, parameters, count));
    uint8_t reply[71] = {4, 0x0e, 4u + output_count, 1, opcode & 255, opcode >> 8, status};
    if (output_count) memcpy(reply + 7, output, output_count);
    assert(write(fd, reply, 7u + output_count) == (ssize_t)(7u + output_count));
}

struct fixture {
    int fd;
    bool enable_refused;
};

static void *
fake_controller(void *opaque)
{
    const struct fixture *peer = opaque;
    int fd = peer->fd;
    const uint8_t version[] = {9, 0, 0, 9, 0x1d, 0, 0xd3, 0x07};
    uint8_t commands[64] = {0};
    commands[18] = 0x83;
    commands[26] = 0x0c;
    exchange(fd, 0x1001, NULL, 0, version, sizeof(version), 0);
    exchange(fd, 0x1002, NULL, 0, commands, sizeof(commands), 0);
    exchange(fd, 0x0c03, NULL, 0, NULL, 0, 0);
    exchange(fd, 0x0c01, (uint8_t[]){0, 0, 0, 0, 0, 0, 0, 0x20}, 8, NULL, 0, 0);
    exchange(fd, 0x2001, (uint8_t[]){2, 0, 0, 0, 0, 0, 0, 0}, 8, NULL, 0, 0);
    exchange(fd, 0x200b, (uint8_t[]){0, 0x60, 0, 0x30, 0, 0, 0}, 7, NULL, 0, 0);
    exchange(fd, 0x200c, (uint8_t[]){1, 1}, 2, NULL, 0, peer->enable_refused ? 0x0c : 0);
    if (!peer->enable_refused) assert(write(fd, report, sizeof(report)) == sizeof(report));
    exchange(fd, 0x200c, (uint8_t[]){0, 0}, 2, NULL, 0, 0);
    exchange(fd, 0x0c03, NULL, 0, NULL, 0, 0);
    return NULL;
}

int
main(void)
{
    uint8_t malformed[sizeof(report)];
    memcpy(malformed, report, sizeof(report));
    assert(advertising_reports(report) == 1);
    malformed[13] = 31;
    assert(advertising_reports(malformed) == 0);
    malformed[2] = 1;
    assert(advertising_reports(malformed) == 0);
    for (unsigned i = 0; i < 2; i++) {
        int sockets[2];
        assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
        struct fixture peer = {sockets[1], i != 0};
        pthread_t thread;
        assert(!pthread_create(&thread, NULL, fake_controller, &peer));
        assert(passive_scan(sockets[0], 30) == !peer.enable_refused);
        assert(!pthread_join(thread, NULL));
        close(sockets[0]);
        close(sockets[1]);
    }
    puts("PASS passive scan commands, legacy reports, rejection, disable and reset");
    return 0;
}
