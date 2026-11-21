#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>

@interface RiverVideoFrame : NSObject
@property(nonatomic, strong) NSData *pixels;
@property(nonatomic) size_t width;
@property(nonatomic) size_t height;
@property(nonatomic) size_t stride;
@property(nonatomic) uint64_t pixelHash;
- (CGImageRef)copyImage CF_RETURNS_RETAINED;
@end

NSArray<RiverVideoFrame *> *RiverDecodeFrames(NSString *path, NSError **error);
