// Host fixture for the reader's command-line and log formatting regression checks.
#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <sys/resource.h>
#include <sys/sysctl.h>

static Class fixture_class(NSString *name)
{
	return NSClassFromString([@"Test" stringByAppendingString:name]);
}

static void *fixture_dlopen(__unused const char *path, __unused int flags) { return NULL; }

static int fixture_sysctl(__unused const char *name, void *out, size_t *length,
                          __unused void *value, __unused size_t size)
{
	const char *args = getenv("OSLOG_TEST_BOOT_ARGS") ?: "";
	if (strlen(args) >= *length)
		return -1;
	memcpy(out, args, strlen(args) + 1);
	return 0;
}

static int fixture_mkstemp(__unused char *path)
{
	const char *target = getenv("OSLOG_TEST_BOOT_FILE");
	return target ? open(target, O_WRONLY | O_CREAT | O_EXCL, 0600) : -1;
}

static int fixture_cpu(int who, struct rusage *usage)
{
	if (getenv("OSLOG_TEST_CPU_BUDGET")) {
		memset(usage, 0, sizeof(*usage));
		usage->ru_utime.tv_sec = 30;
		return 0;
	}
	return getrusage(who, usage);
}

#define NSClassFromString fixture_class
#define dlopen fixture_dlopen
#define sysctlbyname fixture_sysctl
#define mkstemp fixture_mkstemp
#define getrusage fixture_cpu
#define OSLogEventLiveStore TestOSLogEventLiveStore
#define OSLogEventLiveStream TestOSLogEventLiveStream
#define main oslog_main
#include "../../phone-tools/oslog.m"
#undef main

@interface TestLogEvent : NSObject
@property(nonatomic, strong) NSString *process, *sender, *formatString, *composedMessage;
@property(nonatomic) uint64_t machContinuousTimestamp;
@property(nonatomic) time_t wallSeconds;
@end

@implementation TestLogEvent {
	struct timeval _date;
}
- (struct timeval *)unixDate
{
	_date.tv_sec = self.wallSeconds;
	return &_date;
}
- (int)processIdentifier { return 26; }
- (unsigned long long)logType { return 0; }
@end

@implementation OSLogEventLiveStore
+ (id)liveLocalStore { return [self new]; }
- (void)prepareWithCompletionHandler:(void (^)(id, NSError *))handler
{
	if (!getenv("OSLOG_TEST_NO_ACTIVATION"))
		handler(self, nil);
}
@end

@implementation OSLogEventLiveStream {
	void (^_eventHandler)(id);
	void (^_invalidationHandler)(int, id);
	NSPredicate *_filter;
}
- (id)initWithLiveSource:(__unused id)source { return [super init]; }
- (void)setEventHandler:(void (^)(id))handler { _eventHandler = [handler copy]; }
- (void)setInvalidationHandler:(void (^)(int, id))handler { _invalidationHandler = [handler copy]; }
- (void)setFlags:(__unused unsigned long long)flags {}
- (void)setFilterPredicate:(NSPredicate *)predicate { _filter = [predicate copy]; }
- (BOOL)respondsToSelector:(SEL)selector
{
	if (selector == @selector(setFilterPredicate:) && getenv("OSLOG_TEST_NO_FILTER"))
		return NO;
	return [super respondsToSelector:selector];
}
- (void)deliver:(TestLogEvent *)event
{
	if (!_filter || [_filter evaluateWithObject:event])
		_eventHandler(event);
}
- (void)activate
{
	TestLogEvent *event = [TestLogEvent new];
	event.process = @"PosterBoard";
	event.sender = @"PosterBoard";
	event.wallSeconds = 3660;
	event.machContinuousTimestamp = 100;
	event.composedMessage = @"acquireAssertion:'PrewarmRuntimeAssertion' reason:'Push To Proactive'";
	[self deliver:event];

	event.process = @"SpringBoard";
	event.sender = @"PosterBoardServices";
	event.wallSeconds = 1; // The wall clock stepped backwards.
	event.machContinuousTimestamp = 200;
	event.composedMessage = @"posting PRSServiceDidUpdateActivePosterConfigurationNotification with userInfo={PRSServiceHomeScreenAssociatedPosterConfigurationUserInfoKey = Home;}";
	[self deliver:event];

	event.composedMessage = @"posting PRSServiceDidUpdateActivePosterConfigurationNotification with userInfo={Lock = lock;}";
	[self deliver:event];

	event.sender = @"RunningBoardServices";
	event.machContinuousTimestamp = 250;
	event.composedMessage = @"Acquiring assertion: initializing PRSWallpaperObserver";
	[self deliver:event];

	event.sender = @"SpringBoard";
	event.formatString = @"SETTING WALLPAPER: %{public}@";
	event.machContinuousTimestamp = 300;
	event.composedMessage = @"SETTING WALLPAPER: Home";
	[self deliver:event];

	event.sender = @"PaperBoardUI";
	event.machContinuousTimestamp = 0;
	event.composedMessage = @"wasSnapshotUpdated=YES";
	[self deliver:event];

	event.sender = @"SpringBoard";
	event.formatString = @"App switcher updated";
	event.composedMessage = @"App switcher updated";
	[self deliver:event];

	event.process = @"PosterBoardExtra";
	event.sender = @"PosterBoard";
	event.composedMessage = @"unrelated process";
	[self deliver:event];

	event.process = @"PosterBoard";
	event.sender = @"PosterBoard";
	event.composedMessage = @"gallery update received; taking snapshots";
	[self deliver:event];

	if (_filter) {
		event.formatString = @"Will reap gallery snapshot: %{public}@";
		event.composedMessage = @"Will reap gallery snapshot: unused";
		[self deliver:event];
	}

	if (getenv("OSLOG_TEST_INVALIDATE"))
		_invalidationHandler(42, nil);
}
@end

int main(int argc, char **argv)
{
	return oslog_main(argc, argv);
}
