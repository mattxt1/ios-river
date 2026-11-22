#import <UIKit/UIKit.h>
#import <AVFoundation/AVFoundation.h>
#import <QuartzCore/QuartzCore.h>
#include <signal.h>
#include <fcntl.h>
#include <math.h>
#include <time.h>
#include <unistd.h>
#import "State.h"
static uint64_t now_ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void record(NSString *event,NSDictionary *fields){
 NSMutableDictionary *entry=[fields mutableCopy] ?: [NSMutableDictionary dictionary];
 entry[@"token"]=@RIVER_PLAYER_TOKEN;entry[@"event"]=event;entry[@"time_ns"]=@(now_ns());entry[@"pid"]=@(getpid());
 NSData *data=[NSJSONSerialization dataWithJSONObject:entry options:0 error:nil];
 if(data){fwrite(data.bytes,1,data.length,stderr);fputc('\n',stderr);fflush(stderr);}
}
static void hard_exit(int sig){(void)sig;_exit(124);}
static void uncaught(NSException *e){record(@"exception",@{@"name":e.name ?: @"unknown",@"reason":e.reason ?: @"none"});}
@interface PlayerView : UIView
@property(nonatomic,strong) AVPlayerLayer *movieLayer;
@end
@implementation PlayerView
- (instancetype)initWithFrame:(CGRect)frame {if((self=[super initWithFrame:frame])){self.backgroundColor=UIColor.blackColor;self.movieLayer=[AVPlayerLayer playerLayerWithPlayer:nil];self.movieLayer.videoGravity=AVLayerVideoGravityResizeAspect;[self.layer addSublayer:self.movieLayer];}return self;}
- (void)layoutSubviews {[super layoutSubviews];self.movieLayer.frame=self.bounds;}
@end
@interface PlayerController : UIViewController
@property(nonatomic,strong) PlayerView *movie;
@property(nonatomic,strong) AVPlayer *player;
@property(nonatomic,strong) AVPlayerItem *item;
@property(nonatomic,strong) UILabel *status;
@property(nonatomic,strong) NSTimer *timer;
@property(nonatomic) BOOL appeared,readyWritten,started,finished;
@property(nonatomic) NSUInteger completed,ticks;
@property(nonatomic) uint64_t launched,playStarted;
@end
@implementation PlayerController
- (void)viewDidLoad {
 [super viewDidLoad];self.view.backgroundColor=UIColor.systemBackgroundColor;self.launched=now_ns();
 UILabel *title=[UILabel new];title.text=@"Native video";title.font=[UIFont preferredFontForTextStyle:UIFontTextStyleTitle1];
 UILabel *detail=[UILabel new];detail.text=@"Local H.264 · 320×180 · 24 fps";detail.font=[UIFont preferredFontForTextStyle:UIFontTextStyleSubheadline];
 self.movie=[PlayerView new];self.status=[UILabel new];self.status.text=@"Preparing clip…";self.status.numberOfLines=3;self.status.font=[UIFont preferredFontForTextStyle:UIFontTextStyleBody];
 for(UIView *view in @[title,detail,self.movie,self.status]){view.translatesAutoresizingMaskIntoConstraints=NO;[self.view addSubview:view];}
 UILayoutGuide *safe=self.view.safeAreaLayoutGuide;
 [NSLayoutConstraint activateConstraints:@[
  [self.movie.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
  [self.movie.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
  [self.movie.centerYAnchor constraintEqualToAnchor:self.view.centerYAnchor constant:-20],
  [self.movie.heightAnchor constraintEqualToAnchor:self.movie.widthAnchor multiplier:180.0/320],
  [title.leadingAnchor constraintEqualToAnchor:self.movie.leadingAnchor],
  [title.bottomAnchor constraintEqualToAnchor:self.movie.topAnchor constant:-40],
  [detail.leadingAnchor constraintEqualToAnchor:title.leadingAnchor],
  [detail.topAnchor constraintEqualToAnchor:title.bottomAnchor constant:8],
  [self.status.leadingAnchor constraintEqualToAnchor:self.movie.leadingAnchor],
  [self.status.trailingAnchor constraintEqualToAnchor:self.movie.trailingAnchor],
  [self.status.topAnchor constraintEqualToAnchor:self.movie.bottomAnchor constant:20]]];
 NSString *path=[NSBundle.mainBundle pathForResource:@"clip" ofType:@"mp4"];
 self.item=[AVPlayerItem playerItemWithURL:[NSURL fileURLWithPath:path]];
 self.player=[AVPlayer playerWithPlayerItem:self.item];self.player.muted=YES;self.movie.movieLayer.player=self.player;
 [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(ended:) name:AVPlayerItemDidPlayToEndTimeNotification object:self.item];
 [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(inactive:) name:UIApplicationWillResignActiveNotification object:nil];
 self.timer=[NSTimer scheduledTimerWithTimeInterval:.1 target:self selector:@selector(tick:) userInfo:nil repeats:YES];
 record(@"backend",@{@"player":@"AVPlayer",@"presentation":@"AVPlayerLayer",@"source":@"bundled original MP4",@"custom_decoder":@NO,@"video_output_copy":@NO,@"token":@RIVER_PLAYER_TOKEN});
}
- (void)viewDidAppear:(BOOL)animated {[super viewDidAppear:animated];self.appeared=YES;record(@"view-visible",@{});}
- (void)viewDidLayoutSubviews {[super viewDidLayoutSubviews];CGRect r=[self.movie convertRect:self.movie.bounds toView:self.view];record(@"video-layout",@{@"x":@(r.origin.x),@"y":@(r.origin.y),@"width":@(r.size.width),@"height":@(r.size.height),@"screen_width":@(self.view.bounds.size.width),@"screen_height":@(self.view.bounds.size.height)});}
- (void)stop:(NSString *)reason {
 if(self.finished)return;self.finished=YES;[self.player pause];[self.timer invalidate];self.timer=nil;self.status.text=reason;record(@"stopped",@{@"reason":reason,@"completed":@(self.completed)});
}
- (void)inactive:(NSNotification *)note {(void)note;[self stop:@"Paused"];}
- (void)ended:(NSNotification *)note {
 (void)note;if(!NSThread.isMainThread){dispatch_async(dispatch_get_main_queue(),^{[self ended:note];});return;}++self.completed;record(@"item-end",@{@"completed":@(self.completed),@"position":@(CMTimeGetSeconds(self.player.currentTime))});
 if(self.completed>=3){[self stop:@"Playback complete"];return;}
 __weak PlayerController *weak=self;
 [self.player seekToTime:kCMTimeZero toleranceBefore:kCMTimeZero toleranceAfter:kCMTimeZero completionHandler:^(BOOL done){dispatch_async(dispatch_get_main_queue(),^{PlayerController *c=weak;if(c && !c.finished && done){[c.player play];record(@"loop-start",@{@"pass":@(c.completed+1)});}else if(c && !done)[c stop:@"Seek failed"];});}];
}
- (void)tick:(NSTimer *)timer {
 (void)timer;
 if(self.item.status==AVPlayerItemStatusFailed || self.item.error || self.player.error){NSError *error=self.item.error ?: self.player.error;record(@"player-error",@{@"domain":error.domain ?: @"unknown",@"code":@(error.code),@"description":error.localizedDescription ?: @"none"});[self stop:@"Playback failed"];return;}
 if(!self.readyWritten && self.appeared && self.item.status==AVPlayerItemStatusReadyToPlay){
  self.readyWritten=YES;self.status.text=@"Ready for capture";
  for(AVPlayerItemTrack *entry in self.item.tracks){AVAssetTrack *track=entry.assetTrack;if(![track.mediaType isEqual:AVMediaTypeVideo])continue;
   CMFormatDescriptionRef format=(__bridge CMFormatDescriptionRef)track.formatDescriptions.firstObject;
   CMVideoDimensions d=format?CMVideoFormatDescriptionGetDimensions(format):(CMVideoDimensions){0,0};
   record(@"codec",@{@"subtype":@(format?CMFormatDescriptionGetMediaSubType(format):0),@"width":@(d.width),@"height":@(d.height),@"nominal_fps":@(track.nominalFrameRate)});break;}
  NSDictionary *ready=@{@"token":@RIVER_PLAYER_TOKEN,@"ready":@YES,@"pid":@(getpid()),@"backend":@"AVPlayerLayer",@"expires_ns":@(self.launched+25ULL*NSEC_PER_SEC)};
  NSData *data=[NSJSONSerialization dataWithJSONObject:ready options:0 error:nil];
  BOOL okay=[[NSFileManager defaultManager] createFileAtPath:RiverPlayerPath(@"ready") contents:data attributes:@{NSFilePosixPermissions:@0600}];
  record(@"ready",@{@"marker_written":@(okay)});if(!okay){[self stop:@"Capture marker unavailable"];return;}
 }
 if(!self.started && self.readyWritten){NSData *go=[NSData dataWithContentsOfFile:RiverPlayerPath(@"go")];if(go.length==1 && ((const char *)go.bytes)[0]=='1'){
  self.started=YES;self.playStarted=now_ns();self.status.text=@"Playing";[self.player play];record(@"play-start",@{@"pass":@1});}}
 if(!self.started && now_ns()-self.launched>25ULL*NSEC_PER_SEC){[self stop:@"Startup timed out"];return;}
 if(self.started && now_ns()-self.playStarted>15ULL*NSEC_PER_SEC){[self stop:@"Playback deadline"];return;}
 if(self.started && !(++self.ticks%5)){
  double position=CMTimeGetSeconds(self.player.currentTime);if(!isfinite(position))position=0;
  self.status.text=[NSString stringWithFormat:@"Playing · pass %lu of 3\n%.2f s",(unsigned long)(self.completed+1),position];
  record(@"sample",@{@"position":@(position),@"pass":@(self.completed+1),@"rate":@(self.player.rate),@"time_control":@(self.player.timeControlStatus),@"layer_ready":@(self.movie.movieLayer.readyForDisplay)});
 }
}
- (void)dealloc {[[NSNotificationCenter defaultCenter] removeObserver:self];[self.timer invalidate];[self.player pause];}
@end
@interface PlayerDelegate:UIResponder<UIApplicationDelegate>
@property(nonatomic,strong) UIWindow *window;
@end
@implementation PlayerDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options {
 (void)application;(void)options;self.window=[[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];self.window.rootViewController=[PlayerController new];[self.window makeKeyAndVisible];return YES;
}
@end
int main(int argc,char **argv){@autoreleasepool{
 signal(SIGALRM,hard_exit);alarm(60);
 NSString *path=RiverPlayerPath(@"log");
 int fd=open(path.fileSystemRepresentation,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
 if(fd<0)return 1;dup2(fd,STDERR_FILENO);close(fd);setvbuf(stderr,NULL,_IOLBF,0);
 NSSetUncaughtExceptionHandler(uncaught);record(@"launch",@{});
 return UIApplicationMain(argc,argv,nil,NSStringFromClass(PlayerDelegate.class));
}}
