/* Real host CoreVideo/IOSurface and Foundation JSON, never EAGL or River. */
#import <Foundation/Foundation.h>
#include <assert.h>
#include "river-video-plane-geometry.h"
#include "river-video-plane-json.h"
static void check(CVPixelBufferRef buffer,bool bgra,const char *name) {
 struct rvp_geometry g;rvp_geometry_snapshot(buffer,bgra,&g);
 unsigned failures=rvp_geometry_failures(&g,bgra);
 printf("host_geometry=%s cv_planes=%zu surface_planes=%zu cv_planar=%u failures=%u\n",name,g.cv_planes,g.surface_planes,g.cv_planar,failures);
 assert(!failures);
 struct rvp_geometry bad=g;
 bad.surface_planes=bgra?2:1;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_COUNTS);
 bad=g;bad.planes[0].stride--;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_COMPONENTS);
 bad=g;bad.planes[0].bpe++;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_COMPONENTS);
 bad=g;bad.planes[0].element_width=2;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_COMPONENTS);
 bad=g;bad.planes[0].base_matches=false;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_COMPONENTS);
 bad=g;bad.allocation=1;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_BOUNDS);
 bad=g;bad.lock_status=-1;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_LOCK);
 bad=g;bad.unlock_status=-1;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_LOCK);
 bad=g;bad.surface_format=0;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_FORMAT);
 bad=g;bad.cv_width++;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_DIMENSIONS);
 bad=g;bad.planes[0].offset_valid=false;assert(rvp_geometry_failures(&bad,bgra)&RVP_GEOM_BOUNDS);
 if(bgra){
  bad=g;bad.planes[0].offset=1;assert(rvp_geometry_failures(&bad,true)&RVP_GEOM_PACKED_ROOT);
  bad=g;bad.root_stride++;assert(rvp_geometry_failures(&bad,true)&RVP_GEOM_PACKED_ROOT);
  bad=g;bad.cv_planar=true;assert(rvp_geometry_failures(&bad,true)&RVP_GEOM_COUNTS);
 }else{
  bad=g;bad.planes[1].offset=0;assert(rvp_geometry_failures(&bad,false)&RVP_GEOM_OVERLAP);
  bad=g;bad.planes[0].stride=SIZE_MAX;assert(rvp_geometry_failures(&bad,false)&RVP_GEOM_OVERLAP);
  bad=g;bad.planes[1].bpe=1;assert(rvp_geometry_failures(&bad,false)&RVP_GEOM_COMPONENTS);
 }
}
int main(void){@autoreleasepool{
 CVPixelBufferRef packed=NULL,planar=NULL,one=NULL;
 NSDictionary *attrs=@{(id)kCVPixelBufferIOSurfacePropertiesKey:@{}};
 assert(!CVPixelBufferCreate(NULL,RVP_WIDTH,RVP_HEIGHT,kCVPixelFormatType_32BGRA,(__bridge CFDictionaryRef)attrs,&packed));
 assert(!CVPixelBufferCreate(NULL,RVP_WIDTH,RVP_HEIGHT,kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,(__bridge CFDictionaryRef)attrs,&planar));
 check(packed,true,"BGRA_default");check(planar,false,"NV12_default");
 NSDictionary *plane=@{(id)kIOSurfacePlaneWidth:@128,(id)kIOSurfacePlaneHeight:@256,(id)kIOSurfacePlaneBytesPerElement:@4,
  (id)kIOSurfacePlaneBytesPerRow:@512,(id)kIOSurfacePlaneOffset:@0,(id)kIOSurfacePlaneSize:@131072,
  (id)kIOSurfacePlaneElementWidth:@1,(id)kIOSurfacePlaneElementHeight:@1};
 NSDictionary *props=@{(id)kIOSurfaceWidth:@128,(id)kIOSurfaceHeight:@256,(id)kIOSurfaceBytesPerElement:@4,
  (id)kIOSurfaceBytesPerRow:@512,(id)kIOSurfaceAllocSize:@131072,(id)kIOSurfacePixelFormat:@(kCVPixelFormatType_32BGRA),
  (id)kIOSurfaceElementWidth:@1,(id)kIOSurfaceElementHeight:@1,(id)kIOSurfacePlaneInfo:@[plane]};
 IOSurfaceRef surface=IOSurfaceCreate((__bridge CFDictionaryRef)props);assert(surface);
 assert(!CVPixelBufferCreateWithIOSurface(NULL,surface,NULL,&one));
 assert(CVPixelBufferGetPlaneCount(one)==0 && IOSurfaceGetPlaneCount(surface)==1);
 check(one,true,"BGRA_explicit_one_surface_plane");
 struct rvp_geometry missing;rvp_geometry_snapshot(NULL,true,&missing);assert(rvp_geometry_failures(&missing,true)&RVP_GEOM_MISSING);
 NSDictionary *json=@{@"canonical_true":rvp_json_bool(1<2),@"canonical_false":rvp_json_bool(1>2),
  @"legacy_comparison_true":@(1<2),@"legacy_comparison_false":@(1>2),
  @"invalid_number":@2,@"invalid_string":@"true",@"boxed_double_one":@1.0,@"invalid_null":NSNull.null};
 NSData *data=[NSJSONSerialization dataWithJSONObject:json options:NSJSONWritingSortedKeys error:nil];assert(data);
 fwrite(data.bytes,1,data.length,stdout);putchar('\n');
 CFRelease(one);CFRelease(surface);CFRelease(planar);CFRelease(packed);
}}
