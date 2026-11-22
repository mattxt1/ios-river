// Host fixture for the observation hooks with Apple's selectors and argument ABI.
#include <mach/mach_time.h>
static uint64_t ticks;
static uint64_t fixture_time(void) { return ++ticks; }
#define mach_continuous_time fixture_time
#include "../../phone-tools/river-home-wallpaper-timing.m"
#undef mach_continuous_time
#include <assert.h>

static unsigned deliveries;
static unsigned updates;
static unsigned sets;
static id expected_home;

@interface PBUIPosterWallpaperRemoteViewController : NSObject
- (void)setAssociatedPosterConfiguration:(id)home withAnimationSettings:(id)animation;
@end

@implementation PBUIPosterWallpaperRemoteViewController
- (void)setAssociatedPosterConfiguration:(id)home withAnimationSettings:(id)animation
{
	assert(home == expected_home && animation == nil);
	sets++;
}
@end

@interface SBWallpaperController : NSObject
- (void)_activePostersDidChange:(NSNotification *)notification;
- (void)_updateForLockScreenPosterConfiguration:(id)lock homeScreenPosterConfiguration:(id)home;
@end

@implementation SBWallpaperController
- (void)_activePostersDidChange:(NSNotification *)notification
{
	deliveries++;
	[self _updateForLockScreenPosterConfiguration:nil homeScreenPosterConfiguration:notification.userInfo[home_key]];
}
- (void)_updateForLockScreenPosterConfiguration:(id)lock homeScreenPosterConfiguration:(id)home
{
	assert(lock == nil && home == expected_home);
	updates++;
	[[PBUIPosterWallpaperRemoteViewController new] setAssociatedPosterConfiguration:home withAnimationSettings:nil];
}
@end

int main(void)
{
	@autoreleasepool {
		timebase = (mach_timebase_info_data_t){1, 1};
		char armed[] = "rv=1 rws=1";
		char missing[] = "rws=10";
		char duplicate[] = "rws=1 rws=1";
		assert(scanout_armed(armed) && !scanout_armed(missing) && !scanout_armed(duplicate));
		assert(find_method("SBWallpaperController", "_activePostersDidChange:", 4) == NULL);
		assert(find_method("SBWallpaperController", "description", 2) == NULL);
		ticks = setup_budget_ns;
		assert(install(0) == SETUP_BUDGET && count == 0 && !original_notice);
		ticks = 0;
		assert(install(0) == INSTALLED);
		SBWallpaperController *controller = [SBWallpaperController new];
		[controller _activePostersDidChange:[NSNotification notificationWithName:@"fixture" object:nil]];
		assert(count == 1 && events[0].stage == PROBE_READY);
		expected_home = [NSObject new];
		NSNotification *note = [NSNotification notificationWithName:@"fixture"
		    object:nil userInfo:@{home_key: expected_home}];
		[controller _activePostersDidChange:note];
		assert(count == 5);
		for (size_t i = 1; i < count; i++) {
			assert(events[i].stage == i + 1 && events[i].continuous_ns == i + 2);
			assert(events[i].on_main_thread && events[i].configuration == events[1].configuration);
		}
		ticks = cutoff_ns - 1;
		[controller _activePostersDidChange:note];
		assert(count == 5 && deliveries == 3 && updates == 3 && sets == 3);
		ticks = 10;
		atomic_store(&recording, true);
		for (unsigned i = 0; i < 17; i++) {
			[controller _activePostersDidChange:note];
		}
		assert(count == 64 && truncated && deliveries == 20 && updates == 20 && sets == 20);
	}
	return 0;
}
