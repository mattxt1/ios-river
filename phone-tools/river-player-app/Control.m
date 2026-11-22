#import <Foundation/Foundation.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#import "State.h"
@interface LSApplicationWorkspace:NSObject
+ (instancetype)defaultWorkspace;
- (BOOL)unregisterApplication:(NSURL *)url;
@end
static NSString *bundle=@"/Applications/RiverPlayer.app";
static NSString *identifier=@"org.codex.river.player";
static void hard_exit(int sig){(void)sig;_exit(124);}
static NSDictionary *info(void){
 NSDictionary *d=[NSDictionary dictionaryWithContentsOfFile:[bundle stringByAppendingPathComponent:@"Info.plist"]];
 return [d[@"CFBundleIdentifier"] isEqual:identifier] && [d[@"RiverPlaybackToken"] isEqual:@RIVER_PLAYER_TOKEN]?d:nil;
}
static NSDictionary *ready(void){
 NSData *data=[NSData dataWithContentsOfFile:RiverPlayerPath(@"ready")];if(!data || data.length>4096)return nil;
 id value=[NSJSONSerialization JSONObjectWithData:data options:0 error:nil];
 if(![value isKindOfClass:NSDictionary.class])return nil;
 return [value[@"token"] isEqual:@RIVER_PLAYER_TOKEN] && [value[@"backend"] isEqual:@"AVPlayerLayer"] && [value[@"ready"] boolValue]?value:nil;
}
static BOOL live_ready(void){NSDictionary *marker=ready();if(!marker)return NO;pid_t pid=[marker[@"pid"] intValue];struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);uint64_t now=(uint64_t)t.tv_sec*1000000000+t.tv_nsec;return pid>0 && !kill(pid,0) && now<[marker[@"expires_ns"] unsignedLongLongValue];}
static int frontmost(BOOL player){
 void *lib=dlopen("/System/Library/PrivateFrameworks/SpringBoardServices.framework/SpringBoardServices",RTLD_NOW);
 mach_port_t (*port)(void)=dlsym(lib,"SBSSpringBoardServerPort");
 int (*lockStatus)(mach_port_t,Boolean *,Boolean *)=dlsym(lib,"SBGetScreenLockStatus");
 CFStringRef (*copyFront)(void)=dlsym(lib,"SBSCopyFrontmostApplicationDisplayIdentifier");
 if(!lib || !port || !lockStatus || !copyFront)return 1;
 Boolean locked=true,passcode=true;int status=lockStatus(port(),&locked,&passcode);CFStringRef app=copyFront();
 BOOL home=!app || [(__bridge NSString *)app isEqual:@"com.apple.springboard"];
 BOOL ours=app && [(__bridge NSString *)app isEqual:identifier];
 printf("lock_status=%d locked=%d home=%d player_frontmost=%d\n",status,locked,home,ours);
 if(app)CFRelease(app);return status || locked || !(player?ours:home);
}
int main(int argc,char **argv){@autoreleasepool{
 signal(SIGALRM,hard_exit);alarm(8);setvbuf(stdout,NULL,_IOLBF,0);
 if(argc!=2)return 2;NSString *mode=@(argv[1]);NSFileManager *fm=NSFileManager.defaultManager;
 if([mode isEqual:@"status"])return frontmost(NO);
 if([mode isEqual:@"preflight"]){
  if([fm fileExistsAtPath:bundle])return 1;
  for(NSString *ext in @[@"ready",@"go",@"log"])if([fm fileExistsAtPath:RiverPlayerPath(ext)])return 1;
  return 0;
 }
 if([mode isEqual:@"ready"]){if(!info() || !live_ready() || frontmost(YES))return 1;puts("player_ready=1 backend=AVPlayerLayer");return 0;}
 if([mode isEqual:@"arm"]){
  if(!info() || !live_ready() || frontmost(YES))return 1;
  int fd=open(RiverPlayerPath(@"go").fileSystemRepresentation,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0644);if(fd<0)return 1;
  ssize_t count=write(fd,"1",1);int permissions=fchmod(fd,0644);close(fd);puts("player_capture_gate_armed=1");return count!=1 || permissions!=0;
 }
 if([mode isEqual:@"log"]){
  NSData *data=[NSData dataWithContentsOfFile:RiverPlayerPath(@"log")];if(!data || data.length>65536)return 1;
  NSString *text=[[NSString alloc] initWithData:data encoding:NSUTF8StringEncoding];
  for(NSString *line in [text componentsSeparatedByString:@"\n"]){
   NSData *bytes=[line dataUsingEncoding:NSUTF8StringEncoding];id value=[NSJSONSerialization JSONObjectWithData:bytes options:0 error:nil];
   if([value isKindOfClass:NSDictionary.class] && [value[@"token"] isEqual:@RIVER_PLAYER_TOKEN])printf("%s\n",line.UTF8String);
  }return 0;
 }
 if([mode isEqual:@"cleanup"]){
  NSDictionary *marker=ready();pid_t pid=[marker[@"pid"] intValue];
  if(pid>0){for(unsigned i=0;i<20 && !kill(pid,0);++i)usleep(100000);if(!kill(pid,0))return 1;}
  if([fm fileExistsAtPath:bundle]){
   if(!info())return 1;
   dlopen("/System/Library/Frameworks/CoreServices.framework/CoreServices",RTLD_NOW);
   id ws=[NSClassFromString(@"LSApplicationWorkspace") defaultWorkspace];
   if(!ws || ![ws unregisterApplication:[NSURL fileURLWithPath:bundle]] || ![fm removeItemAtPath:bundle error:nil])return 1;
  }
  for(NSString *ext in @[@"ready",@"go",@"log"]){NSString *path=RiverPlayerPath(ext);if([fm fileExistsAtPath:path] && ![fm removeItemAtPath:path error:nil])return 1;if([fm fileExistsAtPath:path])return 1;}
  puts("player_bundle_and_gate_files_removed=1");return 0;
 }
 return 2;
}}
