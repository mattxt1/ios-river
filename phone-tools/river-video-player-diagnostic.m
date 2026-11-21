#import <AVFoundation/AVFoundation.h>
#import <CoreVideo/CoreVideo.h>
#import <VideoToolbox/VideoToolbox.h>
#include "river-video-phases.h"
#import <QuartzCore/QuartzCore.h>
#include <CommonCrypto/CommonDigest.h>
#include <math.h>
#include <dlfcn.h>
#include <inttypes.h>
#include <stdio.h>
#include <string.h>

struct FrameStats {
    unsigned frames;
    unsigned changingFrames;
    unsigned badFrames;
    uint64_t lastHash;
};

static void output(void *context, void *source, OSStatus status, VTDecodeInfoFlags flags,
                   CVImageBufferRef image, CMTime pts, CMTime duration)
{
    (void)source;
    (void)duration;
    struct FrameStats *stats = context;
    if (status || !image || CVPixelBufferLockBaseAddress(image, kCVPixelBufferLock_ReadOnly)) {
        stats->badFrames++;
        if (stats->badFrames <= 3) fprintf(stderr, "callback failure status=%d flags=%u image=%d\n", status, flags, image != NULL);
        return;
    }
    OSType pixelFormat = CVPixelBufferGetPixelFormatType(image);
    BOOL isBGRA = pixelFormat == kCVPixelFormatType_32BGRA;
    BOOL isPlanar = CVPixelBufferGetPlaneCount(image) == 2;
    const uint8_t *base = isPlanar ? CVPixelBufferGetBaseAddressOfPlane(image, 0) :
        CVPixelBufferGetBaseAddress(image);
    size_t stride = isPlanar ? CVPixelBufferGetBytesPerRowOfPlane(image, 0) :
        CVPixelBufferGetBytesPerRow(image);
    size_t width = CVPixelBufferGetWidth(image), height = CVPixelBufferGetHeight(image);
    size_t visibleBytes = width * (isBGRA ? 4 : 1);
    uint64_t hash = 14695981039346656037ULL;
    if (base && (isBGRA || isPlanar) && visibleBytes <= stride) {
        for (size_t y = 0; y < height; ++y) {
            for (size_t x = 0; x < visibleBytes; ++x) {
                hash ^= base[y * stride + x];
                hash *= 1099511628211ULL;
            }
        }
        if (!stats->frames || stats->lastHash != hash) stats->changingFrames++;
        if (!stats->frames || !(stats->frames % 24))
            printf("frame=%u pts=%.3f dimensions=%zux%zu format=%08x planes=%zu hash=%016" PRIx64 "\n",
                   stats->frames, CMTimeGetSeconds(pts), width, height, pixelFormat, CVPixelBufferGetPlaneCount(image), hash);
        stats->lastHash = hash;
        stats->frames++;
    } else {
        stats->badFrames++;
    }
    CVPixelBufferUnlockBaseAddress(image, kCVPixelBufferLock_ReadOnly);
}

extern int river_video_install_exception_trace(void);
static const char *phase="startup";
static void mark(const char *name) { phase=name;fprintf(stderr,"asset_phase=%s\n",name); }
static void exception(NSException *e,const char *kind) {
    fprintf(stderr,"exception_kind=%s phase=%s name=%.256s reason=%.512s\n",kind,phase,
        e.name.UTF8String ?: "unknown",e.reason.UTF8String ?: "none");
    unsigned count=0;
    for(NSNumber *address in e.callStackReturnAddresses) {
        if(count++>=16)break;
        fprintf(stderr,"exception_frame=%u pc=%llx\n",count,address.unsignedLongLongValue);
    }
}
static void uncaught(NSException *e) { exception(e,"uncaught-own-process"); }
static void readerError(NSError *e,unsigned depth) {
    if(!e || depth>4)return;
    fprintf(stderr,"reader_error_depth=%u phase=%s domain=%.128s code=%ld description=%.512s\n",
        depth,phase,e.domain.UTF8String,(long)e.code,e.localizedDescription.UTF8String);
    readerError(e.userInfo[NSUnderlyingErrorKey],depth+1);
}
static BOOL fingerprint(NSString *path,const char *expected) {
    NSNumber *size=[[NSFileManager defaultManager] attributesOfItemAtPath:path error:nil][NSFileSize];
    if(!size || size.unsignedLongLongValue>1024*1024)return NO;
    NSData *data=[NSData dataWithContentsOfFile:path];if(!data)return NO;
    unsigned char digest[CC_SHA256_DIGEST_LENGTH];char hex[65];
    CC_SHA256(data.bytes,(CC_LONG)data.length,digest);
    for(unsigned i=0;i<sizeof(digest);++i)snprintf(hex+2*i,3,"%02x",digest[i]);
    return !strcmp(hex,expected);
}
static int play(NSURL *url) {
    AVPlayer *player=nil;AVPlayerItem *item=nil;AVPlayerItemVideoOutput *video=nil;int result=1;id endObserver=nil;__block BOOL ended=NO;
    @try {
        mark("player-asset-create");
        AVURLAsset *asset=[AVURLAsset URLAssetWithURL:url options:nil];
        item=[AVPlayerItem playerItemWithAsset:asset];
        endObserver=[[NSNotificationCenter defaultCenter] addObserverForName:AVPlayerItemDidPlayToEndTimeNotification object:item queue:[NSOperationQueue mainQueue] usingBlock:^(NSNotification *note){(void)note;ended=YES;}];
        NSDictionary *attrs=@{(id)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_32BGRA),
            (id)kCVPixelBufferIOSurfacePropertiesKey:@{}};
        video=[[AVPlayerItemVideoOutput alloc] initWithPixelBufferAttributes:attrs];
        [item addOutput:video];player=[AVPlayer playerWithPlayerItem:item];player.muted=YES;
        printf("player_mode=%s caller_uid=%u hardwareSupport=%d\n",url.isFileURL?"local-file":"scoped-http",getuid(),VTIsHardwareDecodeSupported(kCMVideoCodecType_H264));
        mark("player-play");[player play];
        uint64_t started=river_video_now(),firstReady=0;unsigned tick=0;struct FrameStats stats={0};
        NSInteger lastStatus=-1;double lastTime=0;
        for(;;) {
            double elapsed=(river_video_now()-started)/1e9;
            if(item.status!=lastStatus) {
                lastStatus=item.status;
                fprintf(stderr,"player_status=%ld elapsed=%.6f\n",(long)lastStatus,elapsed);
                if(item.status==AVPlayerItemStatusReadyToPlay && !firstReady) {
                    firstReady=river_video_now();river_video_begin_decode();mark("player-output");
                }
            }
            if(item.status==AVPlayerItemStatusFailed || player.error || item.error) {
                readerError(player.error,0);readerError(item.error,0);break;
            }
            CMTime now=[video itemTimeForHostTime:CACurrentMediaTime()];
            if([video hasNewPixelBufferForItemTime:now]) {
                CMTime display=kCMTimeInvalid;
                CVPixelBufferRef pixel=[video copyPixelBufferForItemTime:now itemTimeForDisplay:&display];
                if(pixel) {
                    output(&stats,NULL,0,0,pixel,display,kCMTimeInvalid);CFRelease(pixel);
                }
            }
            CMTime position=player.currentTime;
            lastTime=CMTIME_IS_NUMERIC(position)?CMTimeGetSeconds(position):0;
            if((unsigned)elapsed>=tick) {
                tick=(unsigned)elapsed+1;
                NSString *reason=player.reasonForWaitingToPlay;
                printf("player_sample elapsed=%.3f status=%ld time_control=%ld rate=%.3f current=%.6f frames=%u changing=%u waiting=%.128s\n",
                    elapsed,(long)item.status,(long)player.timeControlStatus,player.rate,lastTime,stats.frames,stats.changingFrames,reason.UTF8String ?: "none");
            }
            if(ended && elapsed>=1)break;
            double phaseSeconds=firstReady?(river_video_now()-firstReady)/1e9:elapsed;
            if(phaseSeconds>= (firstReady?9.0:19.0)) {
                fprintf(stderr,"player_bounded_wait_expired phase=%s\n",firstReady?"playback":"startup");break;
            }
            [[NSRunLoop currentRunLoop] runUntilDate:[NSDate dateWithTimeIntervalSinceNow:1.0/120]];
        }
        printf("player_summary ready=%d ended=%d current=%.6f outputs=%u changing=%u bad=%u item_status=%ld\n",
            firstReady!=0,ended,lastTime,stats.frames,stats.changingFrames,stats.badFrames,(long)item.status);
        result=!firstReady || !ended || lastTime<3.9 || stats.frames<3 || stats.changingFrames<2 || stats.badFrames;
        // Error-log entries are own item's diagnostics; cap count/field length.
        unsigned count=0;
        for(AVPlayerItemErrorLogEvent *event in item.errorLog.events) {
            if(count++>=4)break;
            fprintf(stderr,"player_error_log domain=%.128s code=%ld comment=%.512s\n",event.errorDomain.UTF8String,(long)event.errorStatusCode,event.errorComment.UTF8String ?: "none");
        }
    }@catch(NSException *e){exception(e,"caught-own-process");result=65;}
    @finally {
        mark("player-pause");[player pause];
        if(endObserver)[[NSNotificationCenter defaultCenter] removeObserver:endObserver];
        if(video)[item removeOutput:video];[player replaceCurrentItemWithPlayerItem:nil];
        mark("player-cleanup-complete");
    }
    return result;
}
int main(int argc,const char *argv[]) { @autoreleasepool {
    setvbuf(stdout,NULL,_IOLBF,0);NSSetUncaughtExceptionHandler(uncaught);
    if(river_video_start_phased_deadline() || river_video_install_exception_trace())return 66;
    if(argc!=3 || (strcmp(argv[1],"local") && strcmp(argv[1],"http"))) {
        fprintf(stderr,"usage: river-video-player-diagnostic local ORIGINAL.mp4 | http SCOPED_ORIGINAL_MP4_URL\n");return 2;
    }
    @try {
        NSURL *url=nil;
        if(!strcmp(argv[1],"local")) {
            NSString *path=@(argv[2]);
            if(!fingerprint(path,"7e86aba09a5b7574be53d0bce14f99d166b3e5f3747564bc6d54adbb0c442fb1"))return 2;
            url=[NSURL fileURLWithPath:path];
        }else {
            url=[NSURL URLWithString:@(argv[2])];
            NSArray *hosts=@[@"127.0.0.1",@"192.168.7.1",@"192.168.1.167"];
            if(![url.scheme isEqualToString:@"http"] || ![hosts containsObject:url.host] || url.port.intValue!=8772 ||
               url.user || url.password || url.query || url.fragment || ![url.path hasSuffix:@"/clip.mp4"])return 2;
            // Server must separately verify the exact MP4 fingerprint before serving.
        }
        return play(url);
    }@catch(NSException *e){exception(e,"outer-caught-own-process");return 65;}
} }
