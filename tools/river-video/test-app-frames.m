#import <Foundation/Foundation.h>
#import <ImageIO/ImageIO.h>
#import "Frames.h"

int main(int argc, const char *argv[])
{
    @autoreleasepool {
        if (argc != 3) return 2;
        NSError *error = nil;
        NSArray<RiverVideoFrame *> *frames = RiverDecodeFrames(@(argv[1]), &error);
        if (!frames.count) { NSLog(@"decode failed %@", error); return 1; }
        NSMutableSet<NSNumber *> *hashes = [NSMutableSet set];
        for (RiverVideoFrame *frame in frames) {
            [hashes addObject:@(frame.pixelHash)];
            CGImageRef image = [frame copyImage];
            if (!image || CGImageGetWidth(image) != 320 || CGImageGetHeight(image) != 180) return 1;
            CGImageRelease(image);
        }
        if (hashes.count != frames.count) return 1;
        for (NSNumber *index in @[@0, @(frames.count-1)]) {
            NSString *name = [NSString stringWithFormat:@"frame-%lu.png",index.unsignedLongValue];
            NSString *path = [@(argv[2]) stringByAppendingPathComponent:name];
            CGImageRef image = [frames[index.unsignedLongValue] copyImage];
            CGImageDestinationRef destination = CGImageDestinationCreateWithURL(
                (__bridge CFURLRef)[NSURL fileURLWithPath:path], CFSTR("public.png"), 1, NULL);
            if (!destination) return 1;
            CGImageDestinationAddImage(destination,image,NULL);
            BOOL success = CGImageDestinationFinalize(destination);
            CFRelease(destination);
            CGImageRelease(image);
            if (!success) return 1;
        }
        printf("PASS %lu unique decoded frames and matching CGImage dimensions; first=%016llx last=%016llx\n",
            (unsigned long)frames.count, (unsigned long long)frames.firstObject.pixelHash,
            (unsigned long long)frames.lastObject.pixelHash);
        return 0;
    }
}
