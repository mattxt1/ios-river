/* Independent passive discovery on River's preflight-only H4 endpoint. */
#include "river-bluetooth-hci.h"
#include <signal.h>
#include <stdio.h>

static volatile sig_atomic_t stopped;

static void
stop_scan(int signal_number)
{
    (void)signal_number;
    stopped = 1;
}

static bool
scan_command(int fd, unsigned opcode, const uint8_t *parameters, uint8_t count)
{
    uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX];
    unsigned length;
    if (!river_hci_command_with_parameters(fd, opcode, parameters, count, frame, &length, true)) {
        fprintf(stderr, "HCI 0x%04x: %s\n", opcode, strerror(errno));
        return false;
    }
    if (length != 7) {
        fprintf(stderr, "HCI 0x%04x: malformed reply\n", opcode);
        return false;
    }
    unsigned status = frame[frame[1] == 0x0f ? 3 : 6];
    printf("HCI 0x%04x status=0x%02x\n", opcode, status);
    return status == 0;
}

/* Count only complete legacy advertising reports. Never retain identifiers. */
static unsigned
advertising_reports(const uint8_t *event)
{
    if (event[1] != 0x3e || event[2] < 2 || event[3] != 0x02) return 0;
    unsigned count = event[4], remaining = event[2] - 2;
    const uint8_t *report = event + 5;
    for (unsigned i = 0; i < count; i++) {
        if (remaining < 10 || report[8] > 31 || remaining < 10u + report[8]) return 0;
        unsigned length = 10u + report[8];
        remaining -= length;
        report += length;
    }
    return remaining == 0 ? count : 0;
}

static bool
passive_scan(int fd, unsigned duration_ms)
{
    uint8_t version[8], commands[64];
    if (!river_hci_command(fd, 0x1001, version, sizeof(version)) ||
        version[0] != 9 || river_hci_le16(version + 4) != 0x001d ||
        river_hci_le16(version + 6) != 0x07d3 ||
        !river_hci_command(fd, 0x1002, commands, sizeof(commands)) ||
        (commands[26] & 0x0c) != 0x0c) {
        fputs("Expected Pronto firmware and advertised legacy LE scanning\n", stderr);
        return false;
    }
    if (stopped || !scan_command(fd, 0x0c03, NULL, 0)) return false;

    const uint8_t event_mask[] = {0, 0, 0, 0, 0, 0, 0, 0x20};
    const uint8_t le_mask[] = {0x02, 0, 0, 0, 0, 0, 0, 0};
    const uint8_t passive_parameters[] = {0, 0x60, 0, 0x30, 0, 0, 0};
    const uint8_t enable[] = {1, 1}, disable[] = {0, 0};
    bool configured = !stopped &&
        scan_command(fd, 0x0c01, event_mask, sizeof(event_mask)) &&
        scan_command(fd, 0x2001, le_mask, sizeof(le_mask)) &&
        scan_command(fd, 0x200b, passive_parameters, sizeof(passive_parameters));
    bool enable_attempted = configured && !stopped;
    bool captured = enable_attempted && scan_command(fd, 0x200c, enable, sizeof(enable));
    unsigned reports = 0;
    if (captured) {
        uint64_t end = river_hci_now_ms() + duration_ms;
        uint8_t frame[RIVER_HCI_EVENT_FRAME_MAX];
        while (!stopped && river_hci_now_ms() < end) {
            if (!river_hci_read_event(fd, frame, end)) {
                captured = errno == ETIMEDOUT;
                break;
            }
            reports += advertising_reports(frame);
        }
    }
    bool disabled = !enable_attempted || scan_command(fd, 0x200c, disable, sizeof(disable));
    bool reset = scan_command(fd, 0x0c03, NULL, 0);
    printf("Passive LE advertising reports=%u observation=%s scan_disable=%s final_reset=%s\n",
        reports, captured && !stopped ? "complete" : "incomplete", disabled ? "ok" : "failed",
        reset ? "ok" : "failed");
    return captured && !stopped && disabled && reset;
}

int
main(void)
{
    if (signal(SIGPIPE, SIG_IGN) == SIG_ERR) return 1;
    const int signals[] = {SIGHUP, SIGINT, SIGTERM};
    for (unsigned i = 0; i < sizeof(signals) / sizeof(signals[0]); i++) {
        if (signal(signals[i], stop_scan) == SIG_ERR) return 1;
    }
    setvbuf(stdout, NULL, _IOLBF, 0);
    int fd = river_hci_open();
    if (fd < 0) {
        perror("Passive scan H4 open");
        return 1;
    }
    bool result = passive_scan(fd, 6000);
    if (close(fd) != 0) {
        perror("Passive scan H4 close");
        return 1;
    }
    puts("Passive scan H4 closed");
    return result ? 0 : 1;
}
