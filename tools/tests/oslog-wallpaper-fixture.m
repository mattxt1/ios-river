// Host fixture for the reader's command-line and log formatting regression checks.
#import <Foundation/Foundation.h>
#include <dlfcn.h>

static Class fixture_class(NSString *name)
{
	return NSClassFromString([@"Test" stringByAppendingString:name]);
}

static void *fixture_dlopen(__unused const char *path, __unused int flags) { return NULL; }

#define NSClassFromString fixture_class
#define dlopen fixture_dlopen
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
}
- (id)initWithLiveSource:(__unused id)source { return [super init]; }
- (void)setEventHandler:(void (^)(id))handler { _eventHandler = [handler copy]; }
- (void)setInvalidationHandler:(void (^)(int, id))handler { _invalidationHandler = [handler copy]; }
- (void)setFlags:(__unused unsigned long long)flags {}
- (void)activate
{
	TestLogEvent *event = [TestLogEvent new];
	event.process = @"PosterBoard";
	event.sender = @"PosterBoard";
	event.wallSeconds = 3660;
	event.machContinuousTimestamp = 100;
	event.composedMessage = @"acquireAssertion:'PrewarmRuntimeAssertion' reason:'Push To Proactive'";
	_eventHandler(event);

	event.process = @"SpringBoard";
	event.sender = @"PosterBoardServices";
	event.wallSeconds = 1; // The wall clock stepped backwards.
	event.machContinuousTimestamp = 200;
	event.composedMessage = @"posting PRSServiceDidUpdateActivePosterConfigurationNotification";
	_eventHandler(event);

	event.sender = @"RunningBoardServices";
	event.machContinuousTimestamp = 250;
	event.composedMessage = @"Acquiring assertion: initializing PRSWallpaperObserver";
	_eventHandler(event);

	event.sender = @"SpringBoard";
	event.formatString = @"SETTING WALLPAPER: %{public}@";
	event.machContinuousTimestamp = 300;
	event.composedMessage = @"SETTING WALLPAPER: Home";
	_eventHandler(event);

	event.sender = @"PaperBoardUI";
	event.machContinuousTimestamp = 0;
	event.composedMessage = @"Wallpaper is no longer required";
	_eventHandler(event);

	event.sender = @"SpringBoard";
	event.formatString = @"App switcher updated";
	event.composedMessage = @"App switcher updated";
	_eventHandler(event);

	event.process = @"PosterBoardExtra";
	event.sender = @"PosterBoard";
	event.composedMessage = @"unrelated process";
	_eventHandler(event);

	if (getenv("OSLOG_TEST_INVALIDATE"))
		_invalidationHandler(42, nil);
}
@end

int main(int argc, char **argv)
{
	return oslog_main(argc, argv);
}
