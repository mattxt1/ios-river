// Opt-in SpringBoard probe for the active Home configuration path.
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <inttypes.h>
#include <mach/mach_time.h>
#include <objc/runtime.h>
#include <os/lock.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <unistd.h>

enum stage {
	PROBE_READY = 1,
	HOME_NOTICE,
	HOME_UPDATE,
	HOME_SET_BEGIN,
	HOME_SET_END,
};

struct event {
	uint64_t continuous_ns;
	uintptr_t configuration;
	enum stage stage;
	bool on_main_thread;
};

static const uint64_t cutoff_ns = 480ULL * NSEC_PER_SEC;
static const uint64_t setup_budget_ns = 5ULL * NSEC_PER_MSEC;
static mach_timebase_info_data_t timebase;
static os_unfair_lock buffer_lock = OS_UNFAIR_LOCK_INIT;
static struct event events[64];
static size_t count;
static bool truncated;
static bool sealed;
static atomic_bool recording;

static uint64_t
continuous_ns(void)
{
	return (uint64_t)((__uint128_t)mach_continuous_time() * timebase.numer / timebase.denom);
}

static void
record(enum stage stage, id configuration)
{
	const uint64_t ns = continuous_ns();
	if (ns >= cutoff_ns) {
		atomic_store_explicit(&recording, false, memory_order_relaxed);
		return;
	}
	const struct event event = {
		ns, (uintptr_t)(__bridge void *)configuration, stage, pthread_main_np() != 0,
	};
	os_unfair_lock_lock(&buffer_lock);
	if (sealed) {
		os_unfair_lock_unlock(&buffer_lock);
		return;
	}
	if (count < sizeof(events) / sizeof(events[0])) {
		events[count++] = event;
	} else {
		truncated = true;
		atomic_store_explicit(&recording, false, memory_order_relaxed);
	}
	os_unfair_lock_unlock(&buffer_lock);
}

static void (*original_notice)(id, SEL, NSNotification *);
static void (*original_update)(id, SEL, id, id);
static void (*original_set)(id, SEL, id, id);
static NSString *const home_key = @"PRSServiceHomeScreenAssociatedPosterConfigurationUserInfoKey";

static void
notice(id self, SEL cmd, NSNotification *notification)
{
	if (atomic_load_explicit(&recording, memory_order_relaxed)) {
		id home = notification.userInfo[home_key];
		if (home) {
			record(HOME_NOTICE, home);
		}
	}
	original_notice(self, cmd, notification);
}

static void
update(id self, SEL cmd, id lock, id home)
{
	if (home && atomic_load_explicit(&recording, memory_order_relaxed)) {
		record(HOME_UPDATE, home);
	}
	original_update(self, cmd, lock, home);
}

static void
set_home(id self, SEL cmd, id home, id animation)
{
	bool measure = home && atomic_load_explicit(&recording, memory_order_relaxed);
	if (measure) {
		record(HOME_SET_BEGIN, home);
	}
	original_set(self, cmd, home, animation);
	if (measure && atomic_load_explicit(&recording, memory_order_relaxed)) {
		record(HOME_SET_END, home);
	}
}

static Method
find_method(const char *class_name, const char *selector, unsigned arguments)
{
	Class cls = objc_lookUpClass(class_name);
	SEL sel = sel_registerName(selector);
	unsigned count = 0;
	Method *methods = cls ? class_copyMethodList(cls, &count) : NULL;
	Method found = NULL;
	for (unsigned i = 0; i < count; i++) {
		if (sel_isEqual(method_getName(methods[i]), sel)) {
			found = methods[i];
			break;
		}
	}
	free(methods);
	if (!found || method_getNumberOfArguments(found) != arguments) {
		return NULL;
	}
	char type[16];
	method_getReturnType(found, type, sizeof(type));
	if (strcmp(type, "v") != 0) {
		return NULL;
	}
	for (unsigned i = 2; i < arguments; i++) {
		method_getArgumentType(found, i, type, sizeof(type));
		if (strcmp(type, "@") != 0) {
			return NULL;
		}
	}
	return found;
}

enum installation {
	INSTALLED,
	METHOD_UNAVAILABLE,
	SETUP_BUDGET,
};

static enum installation
install(uint64_t start_ns)
{
	Method active = find_method("SBWallpaperController", "_activePostersDidChange:", 3);
	Method apply = find_method("SBWallpaperController",
	    "_updateForLockScreenPosterConfiguration:homeScreenPosterConfiguration:", 4);
	Method setter = find_method("PBUIPosterWallpaperRemoteViewController",
	    "setAssociatedPosterConfiguration:withAnimationSettings:", 4);
	if (!active || !apply || !setter) {
		return METHOD_UNAVAILABLE;
	}
	if (continuous_ns() - start_ns >= setup_budget_ns) {
		return SETUP_BUDGET;
	}
	// Called during image initialization before SpringBoard begins servicing notifications.
	original_notice = (void *)method_getImplementation(active);
	original_update = (void *)method_getImplementation(apply);
	original_set = (void *)method_getImplementation(setter);
	method_setImplementation(active, (IMP)notice);
	method_setImplementation(apply, (IMP)update);
	method_setImplementation(setter, (IMP)set_home);
	atomic_store_explicit(&recording, true, memory_order_relaxed);
	record(PROBE_READY, nil);
	return INSTALLED;
}

static void
write_trace(enum installation outcome, uint64_t setup_ns)
{
	atomic_store_explicit(&recording, false, memory_order_relaxed);
	struct event frozen[sizeof(events) / sizeof(events[0])];
	os_unfair_lock_lock(&buffer_lock);
	sealed = true;
	const size_t total = count;
	const bool overflow = truncated;
	memcpy(frozen, events, total * sizeof(frozen[0]));
	os_unfair_lock_unlock(&buffer_lock);

	char path[] = "/private/var/tmp/river-home-wallpaper-timing.XXXXXX";
	int fd = mkstemp(path);
	if (fd < 0) {
		return;
	}
	FILE *out = fdopen(fd, "w");
	if (!out) {
		close(fd);
		unlink(path);
		return;
	}
	const char *names[] = {
		NULL, "ready", "active-home-notice", "home-update", "home-set-begin", "home-set-end",
	};
	const char *outcomes[] = {"installed", "method-unavailable", "setup-budget"};
	fprintf(out, "version=2 pid=%d installed=%d reason=%s truncated=%d setup_ns=%" PRIu64
	    " cutoff_ns=%" PRIu64 "\n", getpid(), outcome == INSTALLED, outcomes[outcome],
	    overflow, setup_ns, cutoff_ns);
	for (size_t i = 0; i < total; i++) {
		size_t token = 0;
		if (frozen[i].configuration) {
			token = i + 1;
			for (size_t earlier = 0; earlier < i; earlier++) {
				if (frozen[earlier].configuration == frozen[i].configuration) {
					token = earlier + 1;
					break;
				}
			}
		}
		fprintf(out, "%" PRIu64 " %s configuration=%zu main=%d\n",
		    frozen[i].continuous_ns, names[frozen[i].stage], token, frozen[i].on_main_thread);
	}
	fprintf(out, "end count=%zu\n", total);
	if (fclose(out) != 0) {
		unlink(path);
	}
}

static bool
scanout_armed(char *args)
{
	char *save = NULL;
	bool armed = false;
	for (const char *arg = strtok_r(args, " \t", &save); arg; arg = strtok_r(NULL, " \t", &save)) {
		if (strncmp(arg, "rws=", 4) == 0) {
			if (armed || strcmp(arg, "rws=1") != 0) {
				return false;
			}
			armed = true;
		}
	}
	return armed;
}

__attribute__((constructor)) static void
start_probe(void)
{
	if (strcmp(getprogname(), "SpringBoard") != 0 ||
	    mach_timebase_info(&timebase) != KERN_SUCCESS || !timebase.denom) {
		return;
	}
	const uint64_t now = continuous_ns();
	char args[1024] = {0};
	size_t size = sizeof(args) - 1;
	if (now >= cutoff_ns || sysctlbyname("kern.bootargs", args, &size, NULL, 0) != 0 ||
	    !scanout_armed(args)) {
		return;
	}
	const enum installation outcome = install(now);
	const uint64_t after_setup = continuous_ns();
	const uint64_t delay = after_setup < cutoff_ns ? cutoff_ns - after_setup : 0;
	dispatch_after(dispatch_time(DISPATCH_TIME_NOW, delay),
	    dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
		write_trace(outcome, after_setup - now);
	});
}
