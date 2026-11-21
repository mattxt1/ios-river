/* Diagnostics are restricted to mach_task_self(). SIGALRM provides the hard
 * exit even if collecting or writing the diagnostic stalls. */
#ifndef RIVER_VIDEO_DEADLINE_H
#define RIVER_VIDEO_DEADLINE_H
#include <mach/mach.h>
#include <mach/arm/thread_status.h>
#include <pthread.h>
#include <signal.h>
#include <stdio.h>
#include <unistd.h>
#include <errno.h>
#include <time.h>

static void river_video_hard_exit(int signal_number)
{
    (void)signal_number;
    _exit(124);
}

static void river_video_capture(unsigned elapsed)
{
    // No task_for_pid, external process access, suspension or stack contents.
    thread_act_array_t threads = NULL;
    mach_msg_type_number_t count = 0;
    kern_return_t result = task_threads(mach_task_self(), &threads, &count);
    dprintf(STDERR_FILENO, "sample=%us self_task_threads=%d count=%u\n", elapsed, result, count);
    if (result == KERN_SUCCESS) {
        unsigned limit = count < 16 ? count : 16;
        for (unsigned i = 0; i < limit; ++i) {
            thread_basic_info_data_t info = {0};
            mach_msg_type_number_t info_size = THREAD_BASIC_INFO_COUNT;
            kern_return_t info_result = thread_info(threads[i], THREAD_BASIC_INFO,
                (thread_info_t)&info, &info_size);
            if (!info_result) dprintf(STDERR_FILENO,
                "thread=%u user_us=%llu system_us=%llu run_state=%d\n", i,
                (unsigned long long)info.user_time.seconds * 1000000 + info.user_time.microseconds,
                (unsigned long long)info.system_time.seconds * 1000000 + info.system_time.microseconds,
                info.run_state);
            arm_thread_state64_t state = {0};
            mach_msg_type_number_t size = ARM_THREAD_STATE64_COUNT;
            result = thread_get_state(threads[i], ARM_THREAD_STATE64, (thread_state_t)&state, &size);
            if (result != KERN_SUCCESS) {
                dprintf(STDERR_FILENO, "thread=%u state_error=%d\n", i, result);
                continue;
            }
            uint64_t pc = arm_thread_state64_get_pc(state);
            uint64_t lr = arm_thread_state64_get_lr(state);
            uint64_t fp = arm_thread_state64_get_fp(state);
            uint64_t sp = arm_thread_state64_get_sp(state);
            dprintf(STDERR_FILENO, "thread=%u pc=%llx lr=%llx sp=%llx fp=%llx\n", i,
                (unsigned long long)pc, (unsigned long long)lr,
                (unsigned long long)sp, (unsigned long long)fp);
            // Read only frame links and return PCs in a bounded stack window.
            for (unsigned frame = 0; frame < 12 && fp >= sp && fp - sp < 1024 * 1024 && !(fp & 15); ++frame) {
                uint64_t link[2];
                vm_size_t copied = 0;
                result = vm_read_overwrite(mach_task_self(), fp, sizeof(link),
                    (vm_address_t)link, &copied);
                if (result || copied != sizeof(link)) break;
                dprintf(STDERR_FILENO, "thread=%u frame=%u return_pc=%llx\n", i, frame,
                    (unsigned long long)link[1]);
                if (link[0] <= fp) break;
                fp = link[0];
            }
        }
    }
    // At most three snapshots are retained until the imminent process exit.
}

static void *river_video_deadline(void *unused)
{
    (void)unused;
    const unsigned intervals[] = {2, 3, 5};
    unsigned elapsed = 0;
    for (unsigned i = 0; i < 3; ++i) {
        struct timespec delay = {.tv_sec = intervals[i]};
        while (nanosleep(&delay, &delay) && errno == EINTR) {}
        elapsed += intervals[i];
        river_video_capture(elapsed);
    }
    dprintf(STDERR_FILENO, "deadline=10s exit=124\n");
    _exit(124);
}

static int river_video_start_deadline(void)
{
    struct sigaction action = {0};
    action.sa_handler = river_video_hard_exit;
    sigemptyset(&action.sa_mask);
    if (sigaction(SIGALRM, &action, NULL)) return 1;
    alarm(12);
    pthread_t worker;
    if (pthread_create(&worker, NULL, river_video_deadline, NULL)) return 1;
    return pthread_detach(worker) != 0;
}
#endif
