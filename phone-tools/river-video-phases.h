#ifndef RIVER_VIDEO_PHASES_H
#define RIVER_VIDEO_PHASES_H
#include "river-video-deadline.h"
#include <stdatomic.h>
#include <stdbool.h>

static uint64_t river_video_setup_started;
static atomic_uint_fast64_t river_video_decode_started;

static uint64_t river_video_now(void)
{
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
}

static void *river_video_phased_worker(void *unused)
{
    (void)unused;
    unsigned last_sample = 0;
    bool was_decoding = false;
    for (;;) {
        struct timespec delay = {.tv_sec = 1};
        while (nanosleep(&delay, &delay) && errno == EINTR) {}
        uint64_t decoded = atomic_load_explicit(&river_video_decode_started, memory_order_acquire);
        bool phase = decoded != 0;
        if (phase != was_decoding) { last_sample = 0; was_decoding = phase; }
        unsigned elapsed = (unsigned)((river_video_now() - (phase ? decoded : river_video_setup_started)) / 1000000000);
        unsigned budget = phase ? 10 : 20;
        if (elapsed != last_sample && (elapsed == 2 || elapsed == 5 || elapsed == 10 || elapsed >= budget)) {
            dprintf(STDERR_FILENO, "window=%s elapsed=%us budget=%us\n",
                phase ? "decode" : "setup", elapsed, budget);
            last_sample = elapsed;
            river_video_capture(elapsed);
        }
        if (elapsed >= budget) _exit(124);
    }
}

static int river_video_start_phased_deadline(void)
{
    // Keep the existing deadline implementation compiled and checked too.
    (void)river_video_start_deadline;
    struct sigaction action = {0};
    action.sa_handler = river_video_hard_exit;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGALRM, &action, NULL)) return 1;
    river_video_setup_started = river_video_now();
    alarm(22);
    pthread_t worker;
    if (pthread_create(&worker, NULL, river_video_phased_worker, NULL)) return 1;
    return pthread_detach(worker) != 0;
}

static void river_video_begin_decode(void)
{
    alarm(12);
    atomic_store_explicit(&river_video_decode_started, river_video_now(), memory_order_release);
}
#endif
