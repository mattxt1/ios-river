/* Capture the controller's unmodified Read Local Supported Commands reply. */
#include "river-bluetooth-hci.h"
#include <stdio.h>

int
main(void)
{
    int fd = river_hci_open();
    if (fd < 0) {
        perror("Supported Commands H4 open");
        return 1;
    }

    uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX];
    unsigned length;
    bool received = river_hci_command_complete(fd, 0x1002, frame, &length);
    int read_error = errno;
    int closed = close(fd);
    int close_error = errno;
    if (!received) {
        errno = read_error;
        perror("Read Local Supported Commands");
    } else {
        fputs("H4 0x1002 Command Complete", stdout);
        for (unsigned i = 0; i < length; i++) printf(" %02x", (unsigned)frame[i]);
        putchar('\n');
        if (length != 71 || frame[6] != 0) {
            fputs("Expected a successful reply with the full 64-octet bitmap\n", stderr);
            received = false;
        }
    }
    if (closed != 0) {
        errno = close_error;
        perror("Supported Commands H4 close");
        return 1;
    }
    puts("Supported Commands H4 closed");
    return received ? 0 : 1;
}
