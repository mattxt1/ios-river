/*
 * oslog: stream the unified log (there is no `log` on iOS), like `log stream`.
 *   oslog [-t SECS] [-l] [PROCESS...]   only these processes (name, substring); -l = info+debug too
 *   oslog -w -t SECS                   wallpaper lifecycle with event and receipt clocks
 *   oslog -b -w -t SECS                boot-armed lifecycle markers to a private local file
 * LoggingSupport's live store, through diagnosticd. Signed with oslog-ents.plist.
 */
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <limits.h>
#include <mach/mach_time.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <sys/sysctl.h>
#include <time.h>
#include <unistd.h>

@interface OSLogEventLiveStore : NSObject
+ (id)liveLocalStore;
- (void)prepareWithCompletionHandler:(void (^)(id source, NSError *error))handler;
@end
@interface OSLogEventLiveStream : NSObject
- (id)initWithLiveSource:(id)source;
- (void)setEventHandler:(void (^)(id event))handler;
- (void)setInvalidationHandler:(void (^)(int reason, id position))handler;
- (void)setFlags:(unsigned long long)flags;
- (void)activate;
@end
@interface OSLogEventProxy : NSObject
- (NSString *)composedMessage;
- (NSString *)formatString;
- (NSString *)process;
- (NSString *)sender;
- (NSString *)subsystem;
- (int)processIdentifier;
- (unsigned long long)logType;
- (uint64_t)machContinuousTimestamp;
- (struct timeval *)unixDate;
@end

static BOOL wallpaper_process(NSString *process)
{
	return [process isEqualToString:@"PosterBoard"] || [process isEqualToString:@"SpringBoard"];
}

static BOOL wallpaper_sender(NSString *process, NSString *sender)
{
	return [sender isEqualToString:@"PosterBoardServices"] ||
	       [sender isEqualToString:@"PaperBoardUI"] ||
	       [sender isEqualToString:@"PosterBoardUI"] ||
	       [sender isEqualToString:@"WallpaperKit"] ||
	       [sender isEqualToString:@"RunningBoardServices"] ||
	       ([process isEqualToString:@"PosterBoard"] && [sender isEqualToString:@"PosterBoard"]);
}

static BOOL wallpaper_format(NSString *format)
{
	return format.length &&
	       ([format rangeOfString:@"wallpaper" options:NSCaseInsensitiveSearch].location != NSNotFound ||
	        [format rangeOfString:@"poster" options:NSCaseInsensitiveSearch].location != NSNotFound);
}

static const char *wallpaper_stage(NSString *process, NSString *sender, NSString *message)
{
	if ([process isEqualToString:@"SpringBoard"] && [sender isEqualToString:@"PosterBoardServices"]) {
		if ([message hasPrefix:@"posting PRSServiceDidUpdateActivePosterConfigurationNotification "])
			return [message containsString:@"PRSServiceHomeScreenAssociatedPosterConfigurationUserInfoKey"]
			       ? "active-home-notice" : "active-config-notice";
		if ([message hasPrefix:@"posting PRSServiceDidUpdateAssociatedHomeScreenPosterConfigurationNotification "])
			return "associated-home-notice";
	}
	if ([process isEqualToString:@"SpringBoard"] && [sender isEqualToString:@"PaperBoardUI"] &&
	    [message hasPrefix:@"wasSnapshotUpdated="])
		return "wallpaper-snapshot";
	if ([process isEqualToString:@"SpringBoard"] && [sender isEqualToString:@"SpringBoard"] &&
	    [message hasPrefix:@"SETTING WALLPAPER:"])
		return "wallpaper-set";
	if ([process isEqualToString:@"PosterBoard"] && [sender isEqualToString:@"PosterBoard"]) {
		if ([message containsString:@"Snapshotter is snapshotting"] ||
		    [message hasPrefix:@"Prewarm Assertion was acquired;"] ||
		    [message hasPrefix:@"Prewarm Assertion was not acquired; operation queue is suspended"] ||
		    [message hasPrefix:@"Operations active "])
			return "gallery-snapshot-queue";
		if ([message containsString:@"_pushPosterDescriptorsToProactiveForReason:"] ||
		    [message containsString:@"reason:'Push To Proactive'"])
			return "proactive-gallery";
		if ([message containsString:@"enqueueGalleryConfigurationUpdateWithOptions:"] ||
		    [message containsString:@"reason:'Gallery Async Fetch'"] ||
		    [message hasPrefix:@"gallery update received;"])
			return "gallery-update";
	}
	return NULL;
}

static BOOL boot_armed(void)
{
	char bootargs[1024] = "";
	size_t len = sizeof(bootargs) - 1;
	if (sysctlbyname("kern.bootargs", bootargs, &len, NULL, 0) != 0)
		return NO;
	char *save = NULL;
	for (const char *arg = strtok_r(bootargs, " \t", &save); arg; arg = strtok_r(NULL, " \t", &save))
		if (!strcmp(arg, "rwt=1"))
			return YES;
	return NO;
}

static int boot_output(void)
{
	char path[] = "/private/var/tmp/river-wallpaper-boot.XXXXXX";
	int fd = mkstemp(path);
	if (fd < 0) {
		perror("wallpaper capture file");
		return -1;
	}
	int status = dup2(fd, STDOUT_FILENO) < 0 || dup2(fd, STDERR_FILENO) < 0 ? -1 : 0;
	if (fd > STDERR_FILENO)
		close(fd);
	if (status == 0)
		printf("# oslog boot capture %s\n", path);
	return status;
}

static const char *type_name(unsigned long long t)
{
	switch (t) {
	case 0x00: return "Df";
	case 0x01: return "In";
	case 0x02: return "Db";
	case 0x10: return "Er";
	case 0x11: return "Ft";
	default: return "  ";
	}
}

int main(int argc, char **argv)
{
	@autoreleasepool {
		// Keep general-purpose output and selection unchanged unless -w is used.
		int secs = 0, levels = 0, wallpaper = 0, boot = 0, first = 1;
		const char *duration = NULL;
		for (; first < argc && argv[first][0] == '-'; first++) {
			if (!strcmp(argv[first], "-t") && first + 1 < argc)
				duration = argv[++first];
			else if (!strcmp(argv[first], "-l"))
				levels = 1;
			else if (!strcmp(argv[first], "-w"))
				wallpaper = 1;
			else if (!strcmp(argv[first], "-b"))
				boot = 1;
		}
		if (boot && !wallpaper)
			return 2;
		if (wallpaper) {
			char *end = NULL;
			long requested = duration ? strtol(duration, &end, 10) : 0;
			if (!duration || requested < 1 || requested > 600 || *end || first != argc) {
				fprintf(stderr, "usage: oslog -w -t SECS (1-600, no process arguments)\n");
				return 2;
			}
			secs = (int)requested;
		} else if (duration) {
			secs = atoi(duration);
		}
		NSMutableArray *procs = [NSMutableArray array];
		for (int i = first; i < argc; i++)
			[procs addObject:@(argv[i])];
		setvbuf(stdout, NULL, _IOLBF, 0);
		if (boot) {
			if (!boot_armed())
				return 0;
			if (boot_output() < 0)
				return 1;
		}
		mach_timebase_info_data_t timebase = {0};
		if (wallpaper && (mach_timebase_info(&timebase) != KERN_SUCCESS || !timebase.denom)) {
			fprintf(stderr, "oslog: no Mach timebase\n");
			return 1;
		}
		__block atomic_bool activated = false;
		if (wallpaper) {
			// The watchdog covers framework loading and live-source preparation too.
			dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)secs * NSEC_PER_SEC),
			               dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
				if (!atomic_load(&activated)) {
					fprintf(stderr, "oslog: stream did not activate before deadline\n");
					exit(1);
				}
				printf("# oslog deadline CT=%" PRIu64 "\n", mach_continuous_time());
				exit(0);
			});
		}
		dlopen("/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport", RTLD_NOW);
		__block OSLogEventLiveStream *stream = nil;
		__block atomic_uint boot_records = 0;
		id store = [NSClassFromString(@"OSLogEventLiveStore") liveLocalStore];
		if (wallpaper && !store) {
			fprintf(stderr, "oslog: no live store\n");
			return 1;
		}
		[store prepareWithCompletionHandler:^(id source, NSError *err) {
			if (!source) {
				printf("oslog: no live source: %s\n", err.description.UTF8String);
				exit(1);
			}
			stream = [[NSClassFromString(@"OSLogEventLiveStream") alloc] initWithLiveSource:source];
			if (wallpaper && !stream) {
				fprintf(stderr, "oslog: no live stream\n");
				exit(1);
			}
			[stream setFlags:levels ? 0x3f : 0x3f];	/* info, debug */
			[stream setEventHandler:^(OSLogEventProxy *e) {
				NSString *p = e.process ?: @"?";
				if (wallpaper && !wallpaper_process(p))
					return;
				if (procs.count) {
					BOOL hit = NO;
					for (NSString *want in procs)
						if ([p rangeOfString:want].location != NSNotFound)
							hit = YES;
					if (!hit)
						return;
				}
				NSString *sender = e.sender ?: @"";
				BOOL springboard = wallpaper && [p isEqualToString:@"SpringBoard"] &&
				                   [sender isEqualToString:@"SpringBoard"];
				if (wallpaper && !wallpaper_sender(p, sender) && !springboard)
					return;
				NSString *format = springboard && [e respondsToSelector:@selector(formatString)]
				                   ? e.formatString : nil;
				if (format.length && !wallpaper_format(format))
					return;
				uint64_t receipt = wallpaper ? mach_continuous_time() : 0;
				NSString *message = e.composedMessage ?: @"";
				if (springboard && !format.length && !wallpaper_format(message))
					return;
				const char *stage = wallpaper ? wallpaper_stage(p, sender, message) : NULL;
				if (boot) {
					if (!stage || [message hasPrefix:@"Operations active "] ||
					    [message hasPrefix:@"Prewarm Assertion was not acquired;"])
						return;
					unsigned record = atomic_fetch_add(&boot_records, 1);
					if (record == 1024)
						printf("# oslog boot record limit reached\n");
					if (record >= 1024)
						return;
				}
				struct timeval *tv = e.unixDate;
				struct tm tm;
				time_t s = tv ? tv->tv_sec : 0;
				localtime_r(&s, &tm);
				char prefix[160] = "";
				if (wallpaper) {
					// Receipt includes delivery delay and never substitutes for event time.
					uint64_t ticks = [e respondsToSelector:@selector(machContinuousTimestamp)]
					                 ? e.machContinuousTimestamp : 0;
					char event_ticks[24] = "-";
					char utc[40] = "-";
					if (ticks)
						snprintf(event_ticks, sizeof(event_ticks), "%" PRIu64, ticks);
					if (tv)
						snprintf(utc, sizeof(utc), "%" PRId64 ".%06d", (int64_t)tv->tv_sec, (int)tv->tv_usec);
					snprintf(prefix, sizeof(prefix), "CT=%s RX=%" PRIu64 " UTC=%s stage=%s ",
					         event_ticks, receipt, utc, stage ?: "context");
				}
				printf("%s%02d:%02d:%02d.%03d %s %s[%d] (%s) %.*s\n", prefix, tm.tm_hour, tm.tm_min, tm.tm_sec,
				       tv ? (int)(tv->tv_usec / 1000) : 0, type_name(e.logType), p.UTF8String,
				       e.processIdentifier, sender.UTF8String, boot ? 960 : INT_MAX,
				       message.UTF8String);
			}];
			[stream setInvalidationHandler:^(int reason, __unused id pos) {
				printf("oslog: stream ended (%d)\n", reason);
				exit(wallpaper ? 1 : 0);
			}];
			if (wallpaper)
				printf("# oslog activating CT=%" PRIu64 " timebase=%u/%u\n",
				       mach_continuous_time(), timebase.numer, timebase.denom);
			[stream activate];
			if (wallpaper) {
				atomic_store(&activated, true);
				printf("# oslog active CT=%" PRIu64 "\n", mach_continuous_time());
			}
		}];
		if (wallpaper) {
			CFRunLoopRun();
			return 1;
		} else if (secs)
			[[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:secs]];
		else
			[[NSRunLoop currentRunLoop] run];
	}
	return 0;
}
