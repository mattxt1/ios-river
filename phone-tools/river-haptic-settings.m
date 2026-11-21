/* Opt-in Preferences-only compatibility for the original iOS haptic switches.
 * Keep capability answers unchanged outside SoundsAndHapticsSettings. */
#import <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <objc/runtime.h>
#include <stdbool.h>
#include <string.h>
#include <sys/sysctl.h>

extern bool MGGetBoolAnswer(CFStringRef question);

static bool
river_haptics_ready(void)
{
	int ready = 0;
	size_t size = sizeof(ready);
	return sysctlbyname("debug.river_haptic", &ready, &size, NULL, 0) == 0 &&
	       size == sizeof(ready) && ready == 1;
}

static bool
settings_has_haptic_effects(CFStringRef question)
{
	Dl_info caller;
	if (question && CFEqual(question, CFSTR("gqDnklGQnpv5ilgh5uHckw")) &&
	    dladdr(__builtin_return_address(0), &caller) && caller.dli_fname &&
	    !strcmp(caller.dli_fname, "/System/Library/PrivateFrameworks/Settings/SoundsAndHapticsSettings.framework/SoundsAndHapticsSettings") &&
	    river_haptics_ready()) {
		return true;
	}
	return MGGetBoolAnswer(question);
}

__attribute__((used, section("__DATA,__interpose"))) static const struct {
	const void *replacement, *original;
} settings_interposing = {
	(const void *)settings_has_haptic_effects, (const void *)MGGetBoolAnswer
};

static bool (*native_keyboard_support)(id, SEL);

static bool
settings_keyboard_support(id controller, SEL selector)
{
	return river_haptics_ready() || native_keyboard_support(controller, selector);
}

__attribute__((constructor)) static void
river_install_haptic_settings(void)
{
	void *library = dlopen("/System/Library/PrivateFrameworks/Settings/SoundsAndHapticsSettings.framework/SoundsAndHapticsSettings",
	    RTLD_LAZY | RTLD_LOCAL);
	if (!library) {
		return;
	}
	Class controller = objc_getClass("SHSSoundsPrefController");
	SEL selector = sel_registerName("_isKeyHapticsSupported");
	Method method = controller ? class_getInstanceMethod(controller, selector) : NULL;
	if (!method || method_getNumberOfArguments(method) != 2) {
		return;
	}
	char encoded[8];
	method_getReturnType(method, encoded, sizeof(encoded));
	if (strcmp(encoded, @encode(bool))) {
		return;
	}
	native_keyboard_support = (bool (*)(id, SEL))method_getImplementation(method);
	if (!class_addMethod(controller, selector, (IMP)settings_keyboard_support, method_getTypeEncoding(method))) {
		method_setImplementation(method, (IMP)settings_keyboard_support);
	}
}
