#ifndef RIVER_VIDEO_PLANE_GEOMETRY_H
#define RIVER_VIDEO_PLANE_GEOMETRY_H
#include <CoreVideo/CoreVideo.h>
#include <IOSurface/IOSurfaceRef.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include "river-video-plane-pattern.h"
struct rvp_plane_geometry {
 size_t width,height,stride,bpe,element_width,element_height;
 size_t cv_width,cv_height,cv_stride,offset;
 bool base_available,base_matches,offset_valid;
};
struct rvp_geometry {
 bool buffer_available,surface_available,base_available,cv_planar;
 int lock_status,unlock_status;
 size_t cv_width,cv_height,cv_planes,surface_width,surface_height,surface_planes;
 size_t allocation,root_stride,root_bpe,root_element_width,root_element_height;
 uint32_t cv_format,surface_format;
 struct rvp_plane_geometry planes[2];
};
/* Read-only snapshots always precede validation. No pixel dereference or raw
 * address logging. Both allocations can be reported even if the first fails. */
static void rvp_geometry_snapshot(CVPixelBufferRef buffer,bool bgra,struct rvp_geometry *out) {
 memset(out,0,sizeof(*out));out->lock_status=out->unlock_status=-1;
 if(!buffer)return;out->buffer_available=true;
 out->cv_width=CVPixelBufferGetWidth(buffer);out->cv_height=CVPixelBufferGetHeight(buffer);
 out->cv_format=CVPixelBufferGetPixelFormatType(buffer);out->cv_planar=CVPixelBufferIsPlanar(buffer);
 out->cv_planes=CVPixelBufferGetPlaneCount(buffer);IOSurfaceRef s=CVPixelBufferGetIOSurface(buffer);
 if(!s)return;out->surface_available=true;
 out->surface_width=IOSurfaceGetWidth(s);out->surface_height=IOSurfaceGetHeight(s);out->surface_planes=IOSurfaceGetPlaneCount(s);
 out->surface_format=IOSurfaceGetPixelFormat(s);out->allocation=IOSurfaceGetAllocSize(s);
 out->root_stride=IOSurfaceGetBytesPerRow(s);out->root_bpe=IOSurfaceGetBytesPerElement(s);
 out->root_element_width=IOSurfaceGetElementWidth(s);out->root_element_height=IOSurfaceGetElementHeight(s);
 out->lock_status=CVPixelBufferLockBaseAddress(buffer,kCVPixelBufferLock_ReadOnly);
 if(out->lock_status)return;
 uintptr_t root=(uintptr_t)IOSurfaceGetBaseAddress(s);out->base_available=root!=0;
 for(unsigned i=0;i<(bgra?1:2);i++){
  struct rvp_plane_geometry *p=&out->planes[i];
  p->width=IOSurfaceGetWidthOfPlane(s,i);p->height=IOSurfaceGetHeightOfPlane(s,i);
  p->stride=IOSurfaceGetBytesPerRowOfPlane(s,i);p->bpe=IOSurfaceGetBytesPerElementOfPlane(s,i);
  p->element_width=IOSurfaceGetElementWidthOfPlane(s,i);p->element_height=IOSurfaceGetElementHeightOfPlane(s,i);
  // CoreVideo's per-plane accessors are undefined for a nonplanar view.
  // Record unexpected counts without invoking an invalid accessor.
  uintptr_t cv=0;
  if(bgra && !out->cv_planar && !out->cv_planes){
   p->cv_width=out->cv_width;p->cv_height=out->cv_height;
   p->cv_stride=CVPixelBufferGetBytesPerRow(buffer);cv=(uintptr_t)CVPixelBufferGetBaseAddress(buffer);
  }else if(!bgra && out->cv_planar && i<out->cv_planes){
   p->cv_width=CVPixelBufferGetWidthOfPlane(buffer,i);p->cv_height=CVPixelBufferGetHeightOfPlane(buffer,i);
   p->cv_stride=CVPixelBufferGetBytesPerRowOfPlane(buffer,i);cv=(uintptr_t)CVPixelBufferGetBaseAddressOfPlane(buffer,i);
  }
  uintptr_t at=(uintptr_t)IOSurfaceGetBaseAddressOfPlane(s,i);
  p->base_available=cv && at;p->base_matches=p->base_available && cv==at;
  p->offset_valid=root && at>=root;p->offset=p->offset_valid?at-root:0;
 }
 out->unlock_status=CVPixelBufferUnlockBaseAddress(buffer,kCVPixelBufferLock_ReadOnly);
}
enum { RVP_GEOM_MISSING=1,RVP_GEOM_LOCK=2,RVP_GEOM_DIMENSIONS=4,RVP_GEOM_FORMAT=8,
 RVP_GEOM_COUNTS=16,RVP_GEOM_COMPONENTS=32,RVP_GEOM_BOUNDS=64,
 RVP_GEOM_OVERLAP=128,RVP_GEOM_PACKED_ROOT=256 };
static unsigned rvp_geometry_failures(const struct rvp_geometry *s,bool bgra) {
 unsigned errors=0;uint32_t fmt=bgra?0x42475241:0x34323076;
 if(!s->buffer_available || !s->surface_available || !s->base_available)errors|=RVP_GEOM_MISSING;
 if(s->lock_status || s->unlock_status)errors|=RVP_GEOM_LOCK;
 if(s->cv_width!=RVP_WIDTH || s->cv_height!=RVP_HEIGHT || s->surface_width!=RVP_WIDTH || s->surface_height!=RVP_HEIGHT)errors|=RVP_GEOM_DIMENSIONS;
 if(s->cv_format!=fmt || s->surface_format!=fmt)errors|=RVP_GEOM_FORMAT;
 // CoreVideo exposes packed BGRA as nonplanar (0), while IOSurface may
 // represent the same packed storage with its header (0) or one plane (1).
 // Count1 is permitted ONLY with all identical packed geometry/root checks.
 if(bgra?(s->cv_planar || s->cv_planes || s->surface_planes>1):(!s->cv_planar || s->cv_planes!=2 || s->surface_planes!=2))errors|=RVP_GEOM_COUNTS;
 for(unsigned i=0;i<(bgra?1:2);i++){
  const struct rvp_plane_geometry *p=&s->planes[i];size_t w=RVP_WIDTH/(i?2:1),h=RVP_HEIGHT/(i?2:1),bpe=bgra?4:i?2:1;
  if(p->width!=w || p->height!=h || p->cv_width!=w || p->cv_height!=h || p->stride!=p->cv_stride ||
     p->bpe!=bpe || p->element_width!=1 || p->element_height!=1 || !p->base_available || !p->base_matches)errors|=RVP_GEOM_COMPONENTS;
  if(!p->offset_valid || p->offset>s->allocation || !p->stride || p->stride<w*bpe ||
     (p->stride && p->offset<=s->allocation && h>(s->allocation-p->offset)/p->stride))errors|=RVP_GEOM_BOUNDS;
 }
 if(bgra){const struct rvp_plane_geometry *p=&s->planes[0];
  if(p->offset!=0 || s->root_stride!=p->stride || s->root_bpe!=4 || s->root_element_width!=1 || s->root_element_height!=1)errors|=RVP_GEOM_PACKED_ROOT;
 }else{
  const struct rvp_plane_geometry *y=&s->planes[0],*uv=&s->planes[1];
  if(y->stride>SIZE_MAX/RVP_HEIGHT || y->offset>SIZE_MAX-y->stride*RVP_HEIGHT ||
     uv->offset<32768 || uv->offset<y->offset+y->stride*RVP_HEIGHT)errors|=RVP_GEOM_OVERLAP;
 }
 return errors;
}
#endif
