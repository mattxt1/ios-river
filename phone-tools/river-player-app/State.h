#import <Foundation/Foundation.h>
#ifndef RIVER_PLAYER_TOKEN
#error A unique build token is required
#endif
static NSString *RiverPlayerPath(NSString *extension) {
 return [@"/private/var/tmp" stringByAppendingPathComponent:[NSString stringWithFormat:@"RiverPlayer-%@.%@",@RIVER_PLAYER_TOKEN,extension]];
}
