#!/usr/bin/env python3
"""Check fit pixels and scanout trace metadata against an applied River XNU tree."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

SOURCE = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "river_display_fit.h"
#include "river_fb_composition_trace.h"

static void test_fit(void)
{
    const unsigned stride = RIVER_PANEL_WIDTH * 4 + 64;
    uint8_t *stage = malloc(RIVER_CANVAS_STRIDE * RIVER_CANVAS_HEIGHT);
    uint8_t *panel = malloc(stride * RIVER_PANEL_HEIGHT);
    assert(stage && panel);
    for (unsigned y = 0; y < RIVER_CANVAS_HEIGHT; y++) {
        uint32_t *row = (uint32_t *)(stage + y * RIVER_CANVAS_STRIDE);
        for (unsigned x = 0; x < RIVER_CANVAS_WIDTH; x++) row[x] = (y << 16) | x;
    }
    __builtin_memset(panel, 0x5a, stride * RIVER_PANEL_HEIGHT);
    struct river_fit_run runs[RIVER_FIT_MAX_RUNS];
    uint32_t count = river_fit_build_runs(runs);
    assert(count && count <= RIVER_FIT_MAX_RUNS);
    river_fit_frame(stage, panel, stride, runs, count);
    for (unsigned y = 0; y < RIVER_PANEL_HEIGHT; y++) {
        const uint32_t *row = (const uint32_t *)(panel + y * stride);
        unsigned sy = (y * 2436 + 1135) / 2270;
        for (unsigned x = 0; x < RIVER_PANEL_WIDTH; x++) {
            uint32_t expected = 0xff000000;
            if (x >= 16 && x < 1064) expected = (sy << 16) | (((x - 16) * 1125 + 524) / 1048);
            assert(row[x] == expected);
        }
        for (unsigned x = RIVER_PANEL_WIDTH * 4; x < stride; x++) assert(panel[y * stride + x] == 0x5a);
    }
    assert(river_fit_axis(-16, 1048, 1125) == 0);
    assert(river_fit_axis(1063 - 16, 1048, 1125) == 1124);
    assert(river_fit_axis(1079 - 16, 1048, 1125) == 1124);
    free(panel);
    free(stage);
}

static void test_trace(void)
{
    struct river_fb_trace_ring ring = {0};
    struct river_fb_trace_packet legacy = {0};
    struct river_fb_trace_fit_packet fit = {0};
    _Static_assert(sizeof(fit) < 4096, "IOKit inline output size");
    river_fb_trace_read_fit(&ring, 0, &fit);
    assert(fit.attempts.version == 2 && fit.attempts.count == 0);
    const uint64_t count = RIVER_FB_TRACE_CAPACITY + 7;
    for (uint64_t i = 0; i < count; i++) {
        struct river_fb_trace_record attempt = {.time_ns = i * 10, .swap_id = (uint32_t)i, .mask = 1};
        river_fb_trace_append(&ring, &attempt);
        if (i % 3 != 0) river_fb_trace_finish_fit(&ring, i, i * 10 + 4, i % 3 == 1);
    }
    river_fb_trace_finish_fit(&ring, 0, 1, true); /* Evicted. */
    river_fb_trace_finish_fit(&ring, count, 1, true); /* Pending append. */
    for (uint32_t first = 0; first < RIVER_FB_TRACE_CAPACITY; first += RIVER_FB_TRACE_CHUNK) {
        river_fb_trace_read(&ring, first, &legacy);
        river_fb_trace_read_fit(&ring, first, &fit);
        assert(legacy.version == 1 && legacy.total == fit.attempts.total);
        assert(legacy.count == fit.attempts.count);
        for (uint32_t j = 0; j < legacy.count; j++) {
            uint64_t ordinal = first + j + 7;
            assert(legacy.records[j].ordinal == ordinal && fit.attempts.records[j].ordinal == ordinal);
            assert(legacy.records[j].time_ns == ordinal * 10 && fit.attempts.records[j].time_ns == ordinal * 10);
            assert(fit.fit[j].finished_ns == (ordinal % 3 ? ordinal * 10 + 4 : 0));
            assert(fit.fit[j].scanout_submit_ns == (ordinal % 3 == 1 ? ordinal * 10 + 4 : 0));
        }
    }
}

int main(void)
{
    test_fit();
    test_trace();
    puts("PASS nearest-neighbor fit pixels, edge geometry, and legacy/fit scanout trace packets");
}
"""

include = Path(sys.argv[1]).resolve() / "iokit/Kernel/arm"
with tempfile.TemporaryDirectory() as directory:
    binary = Path(directory) / "fit-scanout"
    subprocess.run([os.getenv("CC", "cc"), "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-fsanitize=address,undefined", "-I", str(include), "-x", "c", "-",
                    "-o", str(binary)], input=SOURCE, text=True, check=True)
    subprocess.run([str(binary)], check=True)
