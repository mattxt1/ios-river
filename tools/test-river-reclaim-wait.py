#!/usr/bin/env python3
"""Exercise the River vnode wait sampler from the applied kernel source."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile

source = (Path(sys.argv[1]) / "osfmk/vm/vm_object.c").read_text()
start = source.index("enum { RIVER_RECLAIM_WAIT_LIMIT")
end = source.index("\n#endif\n\nkern_return_t\nvm_object_destroy", start)

preamble = r"""
#include <assert.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
struct memory_object_pager_ops { int id; };
const struct memory_object_pager_ops vnode_pager_ops = {1}, other_ops = {2};
typedef struct { const struct memory_object_pager_ops *mo_pager_ops; } *memory_object_t;
#define MEMORY_OBJECT_NULL NULL
typedef struct upl { unsigned flags; struct upl *next; } *upl_t;
#define UPL_IO_WIRE 0x200
#define queue_iterate(head, item, type, link) for ((item) = *(head); (item); (item) = (item)->next)
typedef struct { unsigned paging_in_progress, activity_in_progress; upl_t uplq; } *vm_object_t;

static const char *process = "backboardd";
static void proc_selfname(char *name, int size) { snprintf(name, size, "%s", process); }
static int current_thread(void) { return 47; }
static unsigned long long thread_tid(int thread) { return thread; }
static char logline[256];
static void capture(const char *message, ...) {
    va_list arguments;
    va_start(arguments, message);
    vsnprintf(logline, sizeof(logline), message, arguments);
    va_end(arguments);
}
#define printf capture
"""
body = r"""
int main(void) {
    struct upl list[17] = {0};
    for (unsigned i = 0; i < 17; i++) {
        list[i].flags = (i % 2 == 0) ? UPL_IO_WIRE : 0;
        list[i].next = i + 1 < 17 ? &list[i + 1] : NULL;
    }
    __typeof__(* (vm_object_t)NULL) object = { .uplq = list };
    __typeof__(* (memory_object_t)NULL) vnode = { &vnode_pager_ops };
    __typeof__(* (memory_object_t)NULL) other = { &other_ops };
    assert(!river_reclaim_wait_begin(&object, &vnode));

    object.paging_in_progress = 2;
    assert(!river_reclaim_wait_begin(&object, NULL));
    assert(!river_reclaim_wait_begin(&object, &other));
    process = "backboardd2";
    assert(!river_reclaim_wait_begin(&object, &vnode));
    process = "backboardd";
    assert(river_reclaim_wait_begin(&object, &vnode) == 1);
    assert(strstr(logline, "sample=1 tid=47 paging=2 activity=0"));
#if CONFIG_IOSCHED
    assert(strstr(logline, "tracking_supported=1 tracked_upl=16 wired_upl=8 truncated=1"));
#else
    assert(strstr(logline, "tracking_supported=0 tracked_upl=0 wired_upl=0 truncated=0"));
#endif

    object.paging_in_progress = 0;
    object.activity_in_progress = 4;
    object.uplq = NULL;
    assert(river_reclaim_wait_begin(&object, &vnode) == 2);
    assert(strstr(logline, "sample=2 tid=47 paging=0 activity=4"));
    assert(strstr(logline, "tracked_upl=0 wired_upl=0 truncated=0"));
    for (unsigned ticket = 3; ticket <= 8; ticket++)
        assert(river_reclaim_wait_begin(&object, &vnode) == ticket);
    assert(!river_reclaim_wait_begin(&object, &vnode));
    assert(strstr(logline, "sample=8"));
}
"""

with tempfile.TemporaryDirectory(prefix="river-reclaim-wait-") as directory:
    output = Path(directory) / "wait-test"
    for tracking in (0, 1):
        subprocess.run([os.environ.get("CC", "cc"), "-std=gnu11", "-x", "c", "-",
                        "-o", str(output), "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", f"-DCONFIG_IOSCHED={tracking}"],
                       input=preamble + source[start:end] + body, text=True, check=True)
        subprocess.run([str(output)], check=True)
print("PASS external vnode, process, counter, tracked UPL and eight-ticket gates")
