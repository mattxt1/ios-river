/* Observe whether firmware implements Read Default Erroneous Data Reporting. */
#include "river-bluetooth-hci.h"
#include <stdio.h>

int
main(void)
{
    int fd = river_hci_open();
    if (fd < 0) {
        perror("Erroneous Data Reporting H4 open");
        return 1;
    }
    uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX];
    unsigned length;
    bool received = river_hci_command_reply(fd, 0x0c5a, frame, &length, true);
    int read_error = errno;
    if (close(fd) != 0) {
        perror("Erroneous Data Reporting H4 close");
        return 1;
    }
    if (!received) {
        errno = read_error;
        perror("Read Default Erroneous Data Reporting");
        return 1;
    }
    fputs("H4 0x0c5a reply", stdout);
    for (unsigned i = 0; i < length; i++) printf(" %02x", (unsigned)frame[i]);
    putchar('\n');
    puts("Erroneous Data Reporting H4 closed");

    if (frame[1] == 0x0f || length >= 7) {
        unsigned status = frame[1] == 0x0f ? frame[3] : frame[6];
        if (status != 0) {
            printf("Controller status 0x%02x%s\n", status, status == 1 ? " (Unknown HCI Command)" : "");
            return 0;
        }
        if (length == 8 && frame[7] <= 1) {
            printf("Controller status 0x00, reporting %s\n", frame[7] ? "enabled" : "disabled");
            return 0;
        }
    }
    fputs("Malformed Read Default Erroneous Data Reporting reply\n", stderr);
    return 1;
}
