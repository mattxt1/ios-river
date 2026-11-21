/*
 * oslog: stream the unified log (there is no `log` on iOS), like `log stream`.
 *   oslog [-t SECS] [-l] [PROCESS...]   only these processes (name, substring); -l = info+debug too
 *   oslog -w -t SECS                   wallpaper lifecycle, with continuous timestamps
 * LoggingSupport's live store, through diagnosticd. Signed with oslog-ents.plist.
 */
#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <mach/mach_time.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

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

static BOOL wallpaper_event(OSLogEventProxy *event, NSString *process, NSString *sender)
{
	return wallpaper_sender(process, sender) ||
	       ([process isEqualToString:@"SpringBoard"] && [sender isEqualToString:@"SpringBoard"] &&
	        [event respondsToSelector:@selector(formatString)] && wallpaper_format(event.formatString));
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
		int secs = 0, levels = 0, wallpaper = 0, first = 1;
		const char *duration = NULL;
		for (; first < argc && argv[first][0] == '-'; first++) {
			if (!strcmp(argv[first], "-t") && first + 1 < argc)
				duration = argv[++first];
			else if (!strcmp(argv[first], "-l"))
				levels = 1;
			else if (!strcmp(argv[first], "-w"))
				wallpaper = 1;
		}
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
		mach_timebase_info_data_t timebase = {0};
		if (wallpaper && (mach_timebase_info(&timebase) != KERN_SUCCESS || !timebase.denom)) {
			fprintf(stderr, "oslog: no Mach timebase\n");
			return 1;
		}
		dlopen("/System/Library/PrivateFrameworks/LoggingSupport.framework/LoggingSupport", RTLD_NOW);
		__block OSLogEventLiveStream *stream = nil;
		__block atomic_bool activated = false;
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
				if (wallpaper && !wallpaper_event(e, p, sender))
					return;
				struct timeval *tv = e.unixDate;
				struct tm tm;
				time_t s = tv ? tv->tv_sec : 0;
				localtime_r(&s, &tm);
				char prefix[32] = "";
				if (wallpaper) {
					// Zero marks an unavailable event timestamp.
					uint64_t ticks = [e respondsToSelector:@selector(machContinuousTimestamp)]
					                 ? e.machContinuousTimestamp : 0;
					snprintf(prefix, sizeof(prefix), "CT=%" PRIu64 " ", ticks);
				}
				printf("%s%02d:%02d:%02d.%03d %s %s[%d] (%s) %s\n", prefix, tm.tm_hour, tm.tm_min, tm.tm_sec,
				       tv ? (int)(tv->tv_usec / 1000) : 0, type_name(e.logType), p.UTF8String,
				       e.processIdentifier, sender.UTF8String,
				       (e.composedMessage ?: @"").UTF8String);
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
			dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)secs * NSEC_PER_SEC),
			               dispatch_get_main_queue(), ^{
				if (!atomic_load(&activated)) {
					fprintf(stderr, "oslog: stream did not activate before deadline\n");
					exit(1);
				}
				printf("# oslog deadline CT=%" PRIu64 "\n", mach_continuous_time());
				exit(0);
			});
			CFRunLoopRun();
			return 1;
		} else if (secs)
			[[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:secs]];
		else
			[[NSRunLoop currentRunLoop] run];
	}
	return 0;
}
