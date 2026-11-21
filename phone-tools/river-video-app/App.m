#import <UIKit/UIKit.h>
#import <QuartzCore/QuartzCore.h>
#import "Frames.h"

@interface RiverVideoController : UIViewController
@property(nonatomic, strong) UIImageView *video;
@property(nonatomic, strong) UILabel *status;
@property(nonatomic, strong) UIButton *play;
@property(nonatomic, strong) NSArray<UIImage *> *images;
@property(nonatomic, strong) CADisplayLink *displayLink;
@property(nonatomic) NSUInteger nextFrame;
@property(nonatomic) CFTimeInterval nextTime;
@property(nonatomic) BOOL decodingExpired;
@property(nonatomic) BOOL decodeFinished;
@end

@implementation RiverVideoController
- (void)viewDidLoad
{
    [super viewDidLoad];
    self.view.backgroundColor = UIColor.systemBackgroundColor;
    UILabel *title = [UILabel new];
    title.text = @"River Video";
    title.font = [UIFont preferredFontForTextStyle:UIFontTextStyleTitle1];
    self.video = [UIImageView new];
    self.video.backgroundColor = UIColor.blackColor;
    self.video.contentMode = UIViewContentModeScaleAspectFit;
    self.status = [UILabel new];
    self.status.text = @"Loading clip…";
    self.status.font = [UIFont preferredFontForTextStyle:UIFontTextStyleBody];
    self.play = [UIButton buttonWithType:UIButtonTypeSystem];
    [self.play setTitle:@"Play" forState:UIControlStateNormal];
    [self.play addTarget:self action:@selector(togglePlayback) forControlEvents:UIControlEventTouchUpInside];
    self.play.enabled = NO;
    UIStackView *stack = [[UIStackView alloc] initWithArrangedSubviews:@[title,self.video,self.status,self.play]];
    stack.axis = UILayoutConstraintAxisVertical;
    stack.spacing = 20;
    stack.translatesAutoresizingMaskIntoConstraints = NO;
    [self.view addSubview:stack];
    UILayoutGuide *safe = self.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [stack.leadingAnchor constraintEqualToAnchor:safe.leadingAnchor constant:20],
        [stack.trailingAnchor constraintEqualToAnchor:safe.trailingAnchor constant:-20],
        [stack.centerYAnchor constraintEqualToAnchor:safe.centerYAnchor],
        [self.video.heightAnchor constraintEqualToAnchor:self.video.widthAnchor multiplier:180.0/320.0],
        [self.play.heightAnchor constraintEqualToConstant:44]]];
    [[NSNotificationCenter defaultCenter] addObserver:self selector:@selector(pausePlayback)
        name:UIApplicationWillResignActiveNotification object:nil];
    __weak RiverVideoController *weak = self;
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, 35*NSEC_PER_SEC), dispatch_get_main_queue(), ^{
        RiverVideoController *controller = weak;
        if (controller && !controller.decodeFinished) {
            controller.decodingExpired = YES;
            controller.status.text = @"Decoding timed out.";
            NSLog(@"RiverVideo decode deadline expired");
        }
    });
    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED,0), ^{
        @autoreleasepool {
            NSError *error = nil;
            NSString *path = [NSBundle.mainBundle pathForResource:@"clip" ofType:@"h264pack"];
            NSArray<RiverVideoFrame *> *frames = path ? RiverDecodeFrames(path, &error) : nil;
            dispatch_async(dispatch_get_main_queue(), ^{
                RiverVideoController *controller = weak;
                if (!controller || controller.decodingExpired) return;
                controller.decodeFinished = YES;
                if (!frames.count) {
                    controller.status.text = error.localizedDescription ?: @"The clip is unavailable.";
                    return;
                }
                NSMutableArray<UIImage *> *images = [NSMutableArray array];
                for (RiverVideoFrame *frame in frames) {
                    CGImageRef image = [frame copyImage];
                    if (!image) { controller.status.text = @"The frame could not be displayed."; return; }
                    [images addObject:[UIImage imageWithCGImage:image]];
                    CGImageRelease(image);
                }
                controller.images = images;
                controller.play.enabled = YES;
                controller.displayLink = [CADisplayLink displayLinkWithTarget:controller selector:@selector(tick:)];
                controller.displayLink.paused = YES;
                [controller.displayLink addToRunLoop:NSRunLoop.mainRunLoop forMode:NSRunLoopCommonModes];
                [controller togglePlayback];
            });
        }
    });
}

- (void)togglePlayback
{
    if (!self.displayLink.paused) { [self pausePlayback]; return; }
    if (self.nextFrame >= self.images.count * 4) self.nextFrame = 0;
    self.nextTime = 0;
    self.displayLink.paused = NO;
    self.status.text = @"Playing";
    [self.play setTitle:@"Pause" forState:UIControlStateNormal];
}

- (void)pausePlayback
{
    self.displayLink.paused = YES;
    if (self.images.count) self.status.text = @"Paused";
    [self.play setTitle:@"Play" forState:UIControlStateNormal];
}

- (void)tick:(CADisplayLink *)link
{
    if (self.nextTime && link.timestamp < self.nextTime) return;
    NSUInteger index = self.nextFrame % self.images.count;
    self.video.image = self.images[index];
    if (index == 0 || index == self.images.count-1)
        NSLog(@"RiverVideo display submitted frame=%lu cycle=%lu", (unsigned long)index,
            (unsigned long)(self.nextFrame/self.images.count));
    self.nextFrame++;
    if (!self.nextTime) self.nextTime = link.timestamp;
    self.nextTime += 1.0/24.0;
    if (self.nextFrame == self.images.count*4) {
        self.displayLink.paused = YES;
        self.status.text = @"Playback complete";
        [self.play setTitle:@"Replay" forState:UIControlStateNormal];
        NSLog(@"RiverVideo playback complete submissions=%lu", (unsigned long)self.nextFrame);
    }
}
@end

@interface RiverVideoDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow *window;
@end
@implementation RiverVideoDelegate
- (BOOL)application:(UIApplication *)application didFinishLaunchingWithOptions:(NSDictionary *)options
{
    (void)application; (void)options;
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = [RiverVideoController new];
    [self.window makeKeyAndVisible];
    return YES;
}
@end

int main(int argc, char **argv)
{
    @autoreleasepool {
        NSString *log = [NSTemporaryDirectory() stringByAppendingPathComponent:@"RiverVideo.log"];
        freopen(log.fileSystemRepresentation, "a", stderr);
        NSLog(@"RiverVideo launch log=%@", log);
        return UIApplicationMain(argc,argv,nil,NSStringFromClass(RiverVideoDelegate.class));
    }
}
