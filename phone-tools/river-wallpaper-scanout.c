/* Read the bounded boot-time fit scanout samples. Root only. */
#include <inttypes.h>
#include <stdio.h>
#include <IOKit/IOKitLib.h>
#include "river_wallpaper_scanout.h"

int
main(int argc, char **argv)
{
	if (argc != 1) {
		fprintf(stderr, "usage: %s\n", argv[0]);
		return 2;
	}
	io_service_t service = IOServiceGetMatchingService(MACH_PORT_NULL, IOServiceMatching("AppleCLCD"));
	if (!service) {
		fprintf(stderr, "AppleCLCD unavailable\n");
		return 1;
	}
	io_connect_t connection = 0;
	kern_return_t status = IOServiceOpen(service, mach_task_self(), 0, &connection);
	IOObjectRelease(service);
	if (status) {
		fprintf(stderr, "open: 0x%x\n", status);
		return 1;
	}

	uint64_t first = 0;
	uint32_t expected = 0;
	do {
		struct river_wallpaper_scanout_packet packet = {0};
		size_t bytes = sizeof(packet);
		status = IOConnectCallMethod(connection, RIVER_WALLPAPER_SCANOUT_READ,
		    &first, 1, NULL, 0, NULL, NULL, &packet, &bytes);
		if (status)
			break;
		if (bytes != sizeof(packet) || packet.version != 1 || packet.first != first ||
		    packet.total > RIVER_WALLPAPER_RECORDS || packet.count > RIVER_WALLPAPER_CHUNK ||
		    first + packet.count > packet.total || (first < packet.total && !packet.count) ||
		    (first && packet.total != expected)) {
			status = kIOReturnError;
			break;
		}
		if (!first) {
			expected = packet.total;
			printf("{\"kind\":\"fit_scanout_content_samples\",\"version\":1,\"total\":%u,\"points\":[",
			    expected);
			for (unsigned y = 0; y < 4; y++)
				for (unsigned x = 0; x < 4; x++)
					printf("%s[%u,%u]", x || y ? "," : "", river_wallpaper_x[x], river_wallpaper_y[y]);
			printf("],\"records\":[");
		}
		for (unsigned i = 0; i < packet.count; i++) {
			const struct river_wallpaper_scanout_record *sample = &packet.samples[i];
			printf("%s{\"submit_continuous_ns\":%" PRIu64 ",\"rgb444\":[",
			    first + i ? "," : "", sample->submit_continuous_ns);
			for (unsigned j = 0; j < RIVER_WALLPAPER_POINTS; j++)
				printf("%s%u", j ? "," : "", sample->rgb444[j]);
			printf("]}");
		}
		first += packet.count;
	} while (first < expected);
	IOServiceClose(connection);
	if (status) {
		fprintf(stderr, "scanout read: 0x%x (requires fit, rws=1 and the 480-second boot window to end)\n", status);
		return 1;
	}
	puts("]}");
	return 0;
}
