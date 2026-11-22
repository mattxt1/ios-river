#ifndef RIVER_VIDEO_PLANE_JSON_H
#define RIVER_VIDEO_PLANE_JSON_H
#import <Foundation/Foundation.h>
#include <stdbool.h>
/* C comparison expressions can box as integer1. Explicit CFBoolean-backed
 * literals make the wire schema unambiguous on host and iOS. */
static NSNumber *rvp_json_bool(bool value){return value?@YES:@NO;}
#endif
