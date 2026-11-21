#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "river_display_fit.h"
#include "river_wallpaper_scanout.h"

static uint32_t color(uint32_t x, uint32_t y)
{
	return 0xff000000 | ((x * 9u + y * 15u) << 16 & 0xff0000) |
	       ((x * 3u + y * 7u) << 8 & 0x00ff00) | ((x * 11u + y) & 0xff);
}

static uint16_t rgb444(uint32_t pixel)
{
	return (uint16_t)(((pixel >> 20) % 16) * 256 +
	                  ((pixel >> 12) % 16) * 16 + (pixel >> 4) % 16);
}

int main(void)
{
	const unsigned stride = RIVER_PANEL_WIDTH * 4 + 64;
	const size_t panel_bytes = (size_t)stride * RIVER_PANEL_HEIGHT;
	const size_t stage_bytes = (size_t)RIVER_CANVAS_STRIDE * RIVER_CANVAS_HEIGHT;
	uint8_t *stage = calloc(RIVER_CANVAS_HEIGHT, RIVER_CANVAS_STRIDE);
	uint8_t *stage_reference = malloc(stage_bytes);
	uint8_t *panel = malloc(panel_bytes);
	uint8_t *reference = malloc(panel_bytes);
	assert(stage && stage_reference && panel && reference);
	for (unsigned y = 0; y < RIVER_CANVAS_HEIGHT; y++) {
		uint32_t *row = (uint32_t *)(stage + y * RIVER_CANVAS_STRIDE);
		for (unsigned x = 0; x < RIVER_CANVAS_WIDTH; x++)
			row[x] = color(x, y);
	}
	memcpy(stage_reference, stage, stage_bytes);
	memset(panel, 0xa5, panel_bytes);
	struct river_fit_run runs[RIVER_FIT_MAX_RUNS];
	uint32_t count = river_fit_build_runs(runs);
	river_fit_frame(stage, panel, stride, runs, count);
	memcpy(reference, panel, panel_bytes);

	struct river_wallpaper_scanout_trace trace = {0};
	assert(river_wallpaper_scanout_append(&trace, panel, stride, 0));
	assert(!river_wallpaper_scanout_append(&trace, panel, stride, 0));
	assert(!river_wallpaper_scanout_append(&trace, panel, stride, RIVER_WALLPAPER_SCANOUT_PERIOD_NS - 1));
	for (unsigned y = 0; y < 4; y++)
		for (unsigned x = 0; x < 4; x++) {
			unsigned sx = river_fit_axis(river_wallpaper_x[x] - RIVER_VIEW_LEFT, RIVER_VIEW_WIDTH, RIVER_CANVAS_WIDTH);
			unsigned sy = river_fit_axis(river_wallpaper_y[y], RIVER_PANEL_HEIGHT, RIVER_CANVAS_HEIGHT);
			assert(trace.samples[0].rgb444[y * 4 + x] == rgb444(color(sx, sy)));
		}
	for (uint32_t i = 1; i < RIVER_WALLPAPER_RECORDS; i++)
		assert(river_wallpaper_scanout_append(&trace, panel, stride, i * RIVER_WALLPAPER_SCANOUT_PERIOD_NS));
	assert(!river_wallpaper_scanout_append(&trace, panel, stride, RIVER_WALLPAPER_SCANOUT_LIMIT_NS));
	assert(memcmp(panel, reference, panel_bytes) == 0);
	assert(memcmp(stage, stage_reference, stage_bytes) == 0);
	struct river_wallpaper_scanout_trace late = {0};
	assert(!river_wallpaper_scanout_append(&late, panel, stride, RIVER_WALLPAPER_SCANOUT_LIMIT_NS + 1));
	assert(river_wallpaper_scanout_append(&late, panel, stride, RIVER_WALLPAPER_SCANOUT_LIMIT_NS - 1));
	assert(!river_wallpaper_scanout_append(&late, panel, stride, RIVER_WALLPAPER_SCANOUT_LIMIT_NS - 2));
	struct river_wallpaper_scanout_packet packet = {0};
	river_wallpaper_scanout_read(&trace, 0, &packet);
	assert(packet.version == 1 && packet.first == 0 && packet.total == 480 && packet.count == 16);
	river_wallpaper_scanout_read(&trace, 479, &packet);
	assert(packet.first == 479 && packet.count == 1);
	assert(packet.samples[0].submit_continuous_ns == 479 * RIVER_WALLPAPER_SCANOUT_PERIOD_NS);
	river_wallpaper_scanout_read(&trace, 480, &packet);
	assert(packet.first == 480 && packet.count == 0);
	assert(sizeof(trace) == 19208 && sizeof(packet) == 656);
	free(reference);
	free(panel);
	free(stage_reference);
	free(stage);
	puts("PASS exact fitted pixel oracle, read-only sampling, boot deadline, rate, cap and ABI");
	return 0;
}
