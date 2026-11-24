/* One bounded local-activity declaration; no input injection/authentication.
 * ABI follows installed IOPMLib.h; iPhoneOS SDK exports these functions but
 * omits the public power-management header. Resolve explicitly; no fallback. */
#ifdef RIVER_WAKE_HOST_TEST
#include "wake-host.h"
#else
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOReturn.h>
#include <dlfcn.h>
#include <signal.h>
#include <stdio.h>
#include <stdint.h>
#include <unistd.h>
#endif
#ifndef RIVER_WAKE_SECONDS
#define RIVER_WAKE_SECONDS 3
#endif
typedef uint32_t RiverAssertionID;
typedef IOReturn (*RiverDeclare)(CFStringRef, int, RiverAssertionID *);
typedef IOReturn (*RiverRelease)(RiverAssertionID);
enum { RiverUserActiveLocal = 0 }; /* kIOPMUserActiveLocal in IOPMLib.h */
static void deadline(int sig) {
 (void)sig;
 static const char message[]="wake_only_timeout outcome=indeterminate retry_permitted=0\n";
 (void)write(STDERR_FILENO,message,sizeof(message)-1);
 _exit(124);
}
int main(int argc, char **argv) {
 (void)argv;
 if(argc!=1) return 2;
 if(geteuid()!=0) return 77; /* Coordinator-owned device development tool. */
 setvbuf(stdout,NULL,_IOLBF,0);
 signal(SIGALRM,deadline);alarm(RIVER_WAKE_SECONDS);
 void *lib=dlopen("/System/Library/Frameworks/IOKit.framework/IOKit",RTLD_LAZY|RTLD_LOCAL);
 if(!lib) {puts("wake_only_unavailable stage=framework");return 20;}
 RiverDeclare declare=(RiverDeclare)dlsym(lib,"IOPMAssertionDeclareUserActivity");
 RiverRelease release=(RiverRelease)dlsym(lib,"IOPMAssertionRelease");
 if(!declare || !release) {puts("wake_only_unavailable stage=symbols");dlclose(lib);return 20;}
 RiverAssertionID assertion=0;
 puts("wake_only_begin protocol=1 activity=local declarations_limit=1 native_seconds=3");
 IOReturn status=declare(CFSTR("River coordinated wake only"),RiverUserActiveLocal,&assertion);
 if(status!=kIOReturnSuccess) {
  /* The API only defines AssertionID on success. Never release an undefined
   * ID or issue a second declaration after a failed/ambiguous request. */
  printf("wake_only_declare_failed status=0x%x outcome=indeterminate retry_permitted=0\n",(unsigned)status);
  dlclose(lib);return 21;
 }
 printf("wake_only_declared assertion=%u physical_wake_verified=0\n",assertion);
 /* Immediate release: no sleep loop, retained prevent-sleep assertion or
  * repeated user activity. This may limit efficacy; live evidence is required. */
 status=release(assertion);
 if(status!=kIOReturnSuccess) {
  printf("wake_only_release_failed status=0x%x outcome=indeterminate retry_permitted=0\n",(unsigned)status);
  dlclose(lib);return 22;
 }
 puts("wake_only_released declarations=1 releases=1 physical_wake_verified=0 authentication_unchanged_claim=unverified");
 dlclose(lib);alarm(0);return 0;
}
