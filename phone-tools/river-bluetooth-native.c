/* Launch the unmodified iOS daemon after validating the actual River HCI.
 * BlueTool's boot/init reply reports the already-started Pronto firmware. */
#include "river-bluetooth-hci.h"
#include <IOKit/IOKitLib.h>
#include <dispatch/dispatch.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/sysctl.h>
#include <xpc/xpc.h>

#define RIVER_BT_READY "debug.river_bt_native_ready"
#define RIVER_BT_DAEMON "/usr/sbin/bluetoothd"
#define RIVER_BT_SERVICE "com.apple.BlueTool"
#define RIVER_BT_TRANSPORT "H4BC:POSIX:" RIVER_BT_CONTROL ",3000000"
#define RIVER_BT_BOOT_WAIT_MS 180000u

extern int proc_pidpath(int pid, void *buffer, uint32_t size);
extern pid_t river_xpc_pid(xpc_connection_t connection) __asm__("_xpc_connection_get_pid");
extern xpc_connection_t river_create_mach_listener(const char *, dispatch_queue_t, uint64_t)
    __asm__("_xpc_connection_create_mach_service");

static bool
controller_registered(void)
{
    CFMutableDictionaryRef match = IOServiceNameMatching("bluetooth");
    if (!match) return false;
    io_service_t service = IOServiceGetMatchingService(kIOMainPortDefault, match);
    if (!service) return false;
    CFTypeRef config = IORegistryEntryCreateCFProperty(service, CFSTR("transport-encoding"),
        kCFAllocatorDefault, 0);
    uint32_t encoding = 0;
    if (config && CFGetTypeID(config) == CFDataGetTypeID() &&
        CFDataGetLength((CFDataRef)config) == sizeof(encoding))
        CFDataGetBytes((CFDataRef)config, CFRangeMake(0, sizeof(encoding)), (uint8_t *)&encoding);
    if (config) CFRelease(config);
    IOObjectRelease(service);
    return encoding == 3;
}

static bool
controller_verified(void)
{
    int ready = 0;
    size_t length = sizeof(ready);
    return !sysctlbyname(RIVER_BT_READY, &ready, &length, NULL, 0) &&
        length == sizeof(ready) && ready == 1;
}

static bool
read_controller(int fd, char address[18])
{
    uint8_t version[8], bytes[6];
    if (!river_hci_command(fd, 0x1001, version, sizeof(version)) ||
        version[0] != 9 || river_hci_le16(version + 4) != 0x001d ||
        river_hci_le16(version + 6) != 0x07d3 ||
        !river_hci_command(fd, 0x1009, bytes, sizeof(bytes)) || !controller_verified())
        return false;
    /* HCI returns little-endian address bytes. bluetoothd parses normal
     * colon-delimited order. Never print or persist the controller address. */
    return snprintf(address, 18, "%02x:%02x:%02x:%02x:%02x:%02x",
        bytes[5], bytes[4], bytes[3], bytes[2], bytes[1], bytes[0]) == 17;
}

static int
launch_native(bool preflight_only)
{
    uint64_t deadline = river_hci_now_ms() + RIVER_BT_BOOT_WAIT_MS;
    while (!controller_registered()) {
        if (river_hci_now_ms() >= deadline) {
            fputs("River Bluetooth: timed out waiting for the controller service\n", stderr);
            return 1;
        }
        usleep(250000);
    }
    int fd = river_hci_open();
    if (fd < 0) {
        perror("River Bluetooth controller open");
        return 1;
    }
    char address[18];
    bool valid = read_controller(fd, address);
    close(fd);
    if (!valid) {
        fputs("River Bluetooth: controller identity check failed\n", stderr);
        return 1;
    }
    if (preflight_only) {
        puts("River Bluetooth: verified controller identity and closed preflight transport");
        return 0;
    }
    if (setenv("BT_DEVICE_ADDRESS", address, 1) || setenv("BT_HCI_TRANSPORT", RIVER_BT_TRANSPORT, 1)) {
        perror("River Bluetooth transport environment");
        return 1;
    }
    puts("River Bluetooth: verified controller identity; starting stock bluetoothd");
    char *const args[] = {RIVER_BT_DAEMON, NULL};
    execv(RIVER_BT_DAEMON, args);
    perror("River Bluetooth stock daemon exec");
    return 1;
}

static bool
stock_bluetooth_client(xpc_connection_t connection)
{
    if (xpc_connection_get_euid(connection) != 501) return false;
    char path[1024];
    int count = proc_pidpath(river_xpc_pid(connection), path, sizeof(path));
    return count > 0 && (size_t)count < sizeof(path) && !strcmp(path, RIVER_BT_DAEMON);
}

static void
handle_request(xpc_connection_t connection, xpc_object_t message)
{
    if (xpc_get_type(message) != XPC_TYPE_DICTIONARY) return;
    xpc_object_t reply = xpc_dictionary_create_reply(message);
    if (!reply) return;

    const char *operation = xpc_dictionary_get_string(message, "kMsgId");
    xpc_object_t args = xpc_dictionary_get_value(message, "kMsgArgs");
    const char *script = args && xpc_get_type(args) == XPC_TYPE_DICTIONARY ?
        xpc_dictionary_get_string(args, "script") : NULL;
    bool supported = operation && !strcmp(operation, "RunBuiltinScript") && script &&
        (!strcmp(script, "boot") || !strcmp(script, "init"));
    bool ready = supported && stock_bluetooth_client(connection) && controller_verified();
    /* The 20H392 daemon recognizes result 10 as a failed firmware/platform
     * selection. Only acknowledge scripts already satisfied by WCNSS. */
    xpc_dictionary_set_int64(reply, "result", ready ? 0 : 10);
    if (ready) {
        xpc_dictionary_set_int64(reply, "manufacturer", 0x001d);
        xpc_dictionary_set_string(reply, "firmware", "WCNSS-07d3");
        printf("River Bluetooth: BlueTool %s acknowledged for verified Pronto\n", script);
    } else {
        puts("River Bluetooth: BlueTool request rejected");
    }
    xpc_connection_send_message(connection, reply);
    xpc_release(reply);
}

static int
run_bluetool(void)
{
    xpc_connection_t listener = river_create_mach_listener(RIVER_BT_SERVICE,
        dispatch_get_main_queue(), XPC_CONNECTION_MACH_SERVICE_LISTENER);
    if (!listener) return 1;
    xpc_connection_set_event_handler(listener, ^(xpc_object_t event) {
        if (xpc_get_type(event) != XPC_TYPE_CONNECTION) return;
        xpc_connection_t peer = (xpc_connection_t)event;
        xpc_connection_set_event_handler(peer, ^(xpc_object_t message) {
            handle_request(peer, message);
        });
        xpc_connection_resume(peer);
    });
    xpc_connection_resume(listener);
    dispatch_main();
}

int
main(int argc, char **argv)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    if (argc == 2 && !strcmp(argv[1], "--launch")) return launch_native(false);
    if (argc == 2 && !strcmp(argv[1], "--preflight")) return launch_native(true);
    if (argc == 2 && !strcmp(argv[1], "--bluetool")) return run_bluetool();
    return 2;
}
