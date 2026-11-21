/* Host model of the extra sampler path over a 480-second, 60-Hz boot. */
#include <inttypes.h>
#include <mach/mach_time.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "river_wallpaper_scanout.h"

static bool armed;
static uint64_t next_ns;
static mach_timebase_info_data_t timebase;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static struct river_wallpaper_scanout_trace trace;

static __attribute__((noinline)) void submit(const uint8_t *buffer, uint32_t stride, uint64_t frame_ns)
{
	if (!__atomic_load_n(&armed, __ATOMIC_ACQUIRE))
		return;
	uint64_t real_ticks = mach_continuous_time();
	/* Keep a real clock read and conversion in the cost while advancing
	 * the simulated boot clock by 1/60 second per frame. */
	uint64_t ns = frame_ns + ((real_ticks * timebase.numer / timebase.denom) & 255);
	if (ns < RIVER_WALLPAPER_SCANOUT_LIMIT_NS &&
	    ns >= __atomic_load_n(&next_ns, __ATOMIC_RELAXED)) {
		pthread_mutex_lock(&lock);
		if (river_wallpaper_scanout_append(&trace, buffer, stride, ns))
			__atomic_store_n(&next_ns, ns + RIVER_WALLPAPER_SCANOUT_PERIOD_NS, __ATOMIC_RELAXED);
		pthread_mutex_unlock(&lock);
	}
}

static uint64_t cpu_ns(void)
{
	struct timespec t;
	if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t))
		abort();
	return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

int main(void)
{
	enum { frames = 480 * 60, repeats = 100, stride = 1080 * 4 };
	if (mach_timebase_info(&timebase) != KERN_SUCCESS)
		return 1;
	uint8_t *buffer = malloc(stride * 2270);
	if (!buffer)
		return 1;
	memset(buffer, 127, stride * 2270);
	for (int phase = 0; phase < 2; phase++) {
		__atomic_store_n(&armed, phase != 0, __ATOMIC_RELEASE);
		uint64_t start = cpu_ns();
		unsigned total = 0;
		for (int run = 0; run < repeats; run++) {
			trace.count = 0;
			next_ns = 0;
			for (unsigned f = 0; f < frames; f++)
				submit(buffer, stride, (uint64_t)f * 1000000000 / 60);
			total += trace.count;
		}
		printf("%s frames_per_run=%d repeats=%d total_records=%u cpu_ns_per_run=%" PRIu64 "\n",
		    phase ? "armed" : "disabled", frames, repeats, total, (cpu_ns() - start) / repeats);
		if ((phase && (total < 470 * repeats || total > 480 * repeats)) || (!phase && total))
			return 1;
	}
	free(buffer);
}
