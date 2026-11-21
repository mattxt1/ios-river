#import <AVFoundation/AVFoundation.h>
#import <CoreVideo/CoreVideo.h>
#import <VideoToolbox/VideoToolbox.h>
#include "river-video-phases.h"
#include "river-video-fixture.h"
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
static NSData *canonical(CMBlockBufferRef block,int lengthBytes) {
    size_t size=CMBlockBufferGetDataLength(block);
    if(size>1024*1024 || lengthBytes<1 || lengthBytes>4)return nil;
    NSMutableData *raw=[NSMutableData dataWithLength:size];
    if(CMBlockBufferCopyDataBytes(block,0,size,raw.mutableBytes))return nil;
    const uint8_t *bytes=raw.bytes;size_t offset=0;
    NSMutableData *result=[NSMutableData data];
    while(offset<size) {
        if(size-offset<(size_t)lengthBytes)return nil;
        uint32_t length=0;
        for(int i=0;i<lengthBytes;++i)length=(length<<8)|bytes[offset++];
        if(!length || length>size-offset)return nil;
        unsigned kind=bytes[offset]&31;
        // Match extract-fixture.py's exclusion of parameter sets and AUD only.
        if(kind!=7 && kind!=8 && kind!=9) {
            uint32_t big=CFSwapInt32HostToBig(length);
            [result appendBytes:&big length:4];[result appendBytes:bytes+offset length:length];
        }
        offset+=length;
    }
    return result;
}
static BOOL parameterSetsMatch(CMVideoFormatDescriptionRef a,CMVideoFormatDescriptionRef b,int *lengthBytes) {
    for(size_t i=0;i<2;++i) {
        const uint8_t *pa=NULL,*pb=NULL;size_t sa=0,sb=0,ca=0,cb=0;int la=0,lb=0;
        if(CMVideoFormatDescriptionGetH264ParameterSetAtIndex(a,i,&pa,&sa,&ca,&la) ||
           CMVideoFormatDescriptionGetH264ParameterSetAtIndex(b,i,&pb,&sb,&cb,&lb) ||
           ca!=2 || cb!=2 || sa!=sb || memcmp(pa,pb,sa))return NO;
        *lengthBytes=la;
    }
    return YES;
}
static CMSampleBufferRef nextAssetSample(AVAssetReaderTrackOutput *output,BOOL compressed) {
    for(unsigned skipped=0;skipped<8;++skipped) {
        CMSampleBufferRef sample=[output copyNextSampleBuffer];
        if(!sample)return NULL;
        BOOL ready=CMSampleBufferGetNumSamples(sample)>0 && CMSampleBufferGetFormatDescription(sample) &&
            (compressed?CMSampleBufferGetDataBuffer(sample)!=NULL:CMSampleBufferGetImageBuffer(sample)!=NULL);
        if(ready)return sample;
        fprintf(stderr,"reader_marker_skip=%u sample_count=%ld\n",skipped,(long)CMSampleBufferGetNumSamples(sample));
        CFRelease(sample);
    }
    fprintf(stderr,"too_many_reader_markers\n");return NULL;
}
static int diagnose(NSString *path,NSString *packetPath,const char *mode) {
    mark("verify-synthetic-inputs");
    if(!fingerprint(path,"7e86aba09a5b7574be53d0bce14f99d166b3e5f3747564bc6d54adbb0c442fb1") ||
       !fingerprint(packetPath,"9ec9713ef263d794bfe51a7ad13dbe90560a82917efb1ac0a06277ea8dbd77b7")) {
        fprintf(stderr,"synthetic_input_fingerprint_mismatch\n");return 2;
    }
    struct Fixture fixture={0};(void)nextPacket;
    if(!loadFixture(packetPath,&fixture))return 2;
    BOOL compressed=!strcmp(mode,"compressed"),vt=!strcmp(mode,"vt-bgra");
    AVAssetReader *reader=nil;VTDecompressionSessionRef session=NULL;CMSampleBufferRef sample=NULL;
    int result=1;
    @try {
        mark("asset-open");
        AVURLAsset *asset=[AVURLAsset URLAssetWithURL:[NSURL fileURLWithPath:path] options:nil];
        mark("track-load");
        AVAssetTrack *track=[asset tracksWithMediaType:AVMediaTypeVideo].firstObject;
        if(!track) {fprintf(stderr,"video_track_missing\n");return 1;}
        NSError *error=nil;mark("reader-create");
        reader=[[AVAssetReader alloc] initWithAsset:asset error:&error];
        if(!reader){readerError(error,0);return 1;}
        OSType pixel=!strcmp(mode,"reader-nv12")?kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange:kCVPixelFormatType_32BGRA;
        NSDictionary *settings=(compressed||vt)?nil:@{(id)kCVPixelBufferPixelFormatTypeKey:@(pixel)};
        mark("output-create");
        AVAssetReaderTrackOutput *trackOutput=[[AVAssetReaderTrackOutput alloc] initWithTrack:track outputSettings:settings];
        if(![reader canAddOutput:trackOutput]){fprintf(stderr,"cannot_add_output\n");return 1;}
        [reader addOutput:trackOutput];mark("reader-start");
        if(![reader startReading]){readerError(reader.error,0);return 1;}
        mark("first-sample");sample=nextAssetSample(trackOutput,compressed||vt);
        if(!sample){readerError(reader.error,0);return 1;}
        CMVideoFormatDescriptionRef format=CMSampleBufferGetFormatDescription(sample);
        CMVideoDimensions dimensions=CMVideoFormatDescriptionGetDimensions(format);
        printf("mode=%s caller_uid=%u format=%08x dimensions=%dx%d hardwareSupport=%d\n",mode,getuid(),
            (unsigned)CMFormatDescriptionGetMediaSubType(format),dimensions.width,dimensions.height,VTIsHardwareDecodeSupported(kCMVideoCodecType_H264));
        struct FrameStats stats={0};OSStatus decode=0,drain=0,wait=0;unsigned inputs=0,matches=0,badTiming=0;int lengthBytes=0;
        if(compressed||vt) {
            BOOL parameters=parameterSetsMatch(format,fixture.format,&lengthBytes);
            printf("parameter_sets_match=%d nal_length_bytes=%d format_equal=%d\n",parameters,lengthBytes,CMFormatDescriptionEqual(format,fixture.format));
            CFDictionaryRef extensions=CMFormatDescriptionGetExtensions(format);
            // Synthetic-only metadata; cap the description to avoid unbounded logs.
            fprintf(stderr,"asset_format_extensions=%.2048s\n",[(__bridge NSDictionary *)extensions description].UTF8String);
            if(!parameters)return 1;
        }
        if(vt) {
            mark("public-default-vt-create");
            NSDictionary *attrs=@{(id)kCVPixelBufferPixelFormatTypeKey:@(kCVPixelFormatType_32BGRA)};
            VTDecompressionOutputCallbackRecord callback={output,&stats};
            decode=VTDecompressionSessionCreate(NULL,format,NULL,(__bridge CFDictionaryRef)attrs,&callback,&session);
            printf("vt_create=%d\n",decode);if(decode)return 1;
        }
        river_video_begin_decode();mark("sample-loop");
        do {
            if(inputs>=96){fprintf(stderr,"too_many_samples\n");break;}
            CMTime pts=CMSampleBufferGetPresentationTimeStamp(sample);
            if(!CMTIME_IS_NUMERIC(pts) || fabs(CMTimeGetSeconds(pts)-(double)inputs/24)>.001)++badTiming;
            if(compressed||vt) {
                CMBlockBufferRef block=CMSampleBufferGetDataBuffer(sample);
                NSData *packet=block?canonical(block,lengthBytes):nil;
                if(packet && [packet isEqual:fixture.packets[inputs]])++matches;
                else fprintf(stderr,"packet_mismatch=%u\n",inputs);
            }
            ++inputs;
            if(vt)decode=VTDecompressionSessionDecodeFrame(session,sample,0,NULL,NULL);
            else if(!compressed)output(&stats,NULL,0,0,CMSampleBufferGetImageBuffer(sample),pts,CMSampleBufferGetDuration(sample));
            CFRelease(sample);sample=NULL;
            if(decode)break;
            sample=nextAssetSample(trackOutput,compressed||vt);
        }while(sample);
        mark("reader-completion");readerError(reader.error,0);
        if(vt){mark("vt-drain");drain=VTDecompressionSessionFinishDelayedFrames(session);wait=VTDecompressionSessionWaitForAsynchronousFrames(session);}
        printf("summary mode=%s inputs=%u matches=%u bad_timing=%u outputs=%u changing=%u bad=%u reader_status=%ld decode=%d drain=%d wait=%d\n",mode,inputs,matches,badTiming,stats.frames,stats.changingFrames,stats.badFrames,(long)reader.status,decode,drain,wait);
        result=inputs!=96 || badTiming || reader.status!=AVAssetReaderStatusCompleted || decode || drain || wait ||
            ((compressed||vt)&&matches!=96) || (!compressed&&(stats.frames!=96 || stats.badFrames || stats.changingFrames<2));
    } @catch(NSException *e) {exception(e,"caught-own-process");result=65;}
    @finally {
        if(sample)CFRelease(sample);
        if(session){mark("vt-invalidate");VTDecompressionSessionInvalidate(session);CFRelease(session);}
        if(reader){mark("reader-cancel");[reader cancelReading];}
        CFRelease(fixture.format);mark("cleanup-complete");
    }
    return result;
}
int main(int argc,const char *argv[]) { @autoreleasepool {
    setvbuf(stdout,NULL,_IOLBF,0);NSSetUncaughtExceptionHandler(uncaught);
    if(river_video_start_phased_deadline())return 1;
    if(river_video_install_exception_trace())return 66;
    if(argc==2 && !strcmp(argv[1],"--selftest-caught")) {
        @try {mark("selftest-caught");[NSException raise:@"RiverDiagnosticSelfTest" format:@"synthetic caught exception"];}
        @catch(NSException *e){exception(e,"caught-own-process");return 65;}
    }
    if(argc==2 && !strcmp(argv[1],"--selftest-blocked-output")) {
        mark("selftest-blocked-output");char buffer[4096];memset(buffer,'x',sizeof(buffer));
        for(;;)(void)write(STDERR_FILENO,buffer,sizeof(buffer));
    }
    if(argc==2 && !strcmp(argv[1],"--selftest-dispatch")) {
        mark("selftest-dispatch");dispatch_async(dispatch_get_global_queue(QOS_CLASS_DEFAULT,0),^{[NSException raise:@"RiverDiagnosticAsyncSelfTest" format:@"synthetic own-task async exception"];});
        for(;;)pause();
    }
    if(argc!=4 || (strcmp(argv[3],"compressed") && strcmp(argv[3],"vt-bgra") && strcmp(argv[3],"reader-bgra") && strcmp(argv[3],"reader-nv12"))) {
        fprintf(stderr,"usage: river-video-asset-diagnostic ORIGINAL.mp4 ORIGINAL.h264pack compressed|vt-bgra|reader-bgra|reader-nv12\n");return 2;
    }
    @try{return diagnose(@(argv[1]),@(argv[2]),argv[3]);}
    @catch(NSException *e){exception(e,"outer-caught-own-process");return 65;}
} }
