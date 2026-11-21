/* Test raw Command Complete capture without a controller or kernel control. */
#include "../../phone-tools/river-bluetooth-hci.h"
#include <assert.h>
#include <stdio.h>

int
main(void)
{
    int sockets[2];
    assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
    uint8_t unrelated[] = {4, 0x0f, 4, 0, 1, 0x03, 0x0c};
    uint8_t expected[71] = {4, 0x0e, 68, 1, 0x02, 0x10, 0};
    for (unsigned i = 7; i < sizeof(expected); i++) expected[i] = i;

    assert(write(sockets[1], unrelated, sizeof(unrelated)) == sizeof(unrelated));
    assert(write(sockets[1], expected, sizeof(expected)) == sizeof(expected));
    uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX], sent[4];
    unsigned length;
    assert(river_hci_command_complete(sockets[0], 0x1002, frame, &length));
    assert(length == sizeof(expected) && memcmp(frame, expected, length) == 0);
    assert(river_hci_read_exact(sockets[1], sent, sizeof(sent), river_hci_now_ms() + 100));
    assert(memcmp(sent, (uint8_t[]){1, 0x02, 0x10, 0}, sizeof(sent)) == 0);

    assert(write(sockets[1], expected, sizeof(expected)) == sizeof(expected));
    uint8_t decoded[64];
    assert(river_hci_command(sockets[0], 0x1002, decoded, sizeof(decoded)));
    assert(memcmp(decoded, expected + 7, sizeof(decoded)) == 0);

    uint8_t refused[] = {4, 0x0e, 4, 1, 0x02, 0x10, 1};
    assert(write(sockets[1], refused, sizeof(refused)) == sizeof(refused));
    assert(river_hci_command_complete(sockets[0], 0x1002, frame, &length));
    assert(length == sizeof(refused) && memcmp(frame, refused, length) == 0);
    assert(write(sockets[1], refused, sizeof(refused)) == sizeof(refused));
    assert(!river_hci_command(sockets[0], 0x1002, decoded, sizeof(decoded)) && errno == EPROTO);

    const uint8_t failed_status[] = {4, 0x0f, 4, 1, 1, 0x5a, 0x0c};
    assert(write(sockets[1], failed_status, sizeof(failed_status)) == sizeof(failed_status));
    assert(river_hci_command_reply(sockets[0], 0x0c5a, frame, &length, true));
    assert(length == sizeof(failed_status) && memcmp(frame, failed_status, length) == 0);
    const uint8_t accepted_status[] = {4, 0x0f, 4, 0, 1, 0x5a, 0x0c};
    const uint8_t reporting_disabled[] = {4, 0x0e, 5, 1, 0x5a, 0x0c, 0, 0};
    assert(write(sockets[1], accepted_status, sizeof(accepted_status)) == sizeof(accepted_status));
    assert(write(sockets[1], reporting_disabled, sizeof(reporting_disabled)) == sizeof(reporting_disabled));
    assert(river_hci_command_reply(sockets[0], 0x0c5a, frame, &length, true));
    assert(length == sizeof(reporting_disabled) && memcmp(frame, reporting_disabled, length) == 0);
    assert(write(sockets[1], failed_status, sizeof(failed_status)) == sizeof(failed_status));
    assert(write(sockets[1], reporting_disabled, sizeof(reporting_disabled)) == sizeof(reporting_disabled));
    assert(river_hci_command_complete(sockets[0], 0x0c5a, frame, &length));
    assert(length == sizeof(reporting_disabled) && memcmp(frame, reporting_disabled, length) == 0);
    close(sockets[0]);
    close(sockets[1]);
    puts("PASS exact raw event, unrelated event filtering, request opcode, decoded reply, and refusal");
    return 0;
}
