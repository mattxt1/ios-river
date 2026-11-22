/* SPDX-License-Identifier: MIT */
/* Checked linear 8-bit NV12 CPU-plane view. No color conversion or BO import.
 * Included by the candidate eagl.c and executed unchanged by host regressions.
 * Caller holds an IOSurface read lock for layout inspection and row copying. */
#ifndef RIVER_NV12_PLANE_COPY_H
#define RIVER_NV12_PLANE_COPY_H
#define SGL_NV12_COPY_MAX (16u << 20)
struct sgl_nv12_plane {
 size_t width,height,pitch,bpe,offset,bytes;
};
struct sgl_nv12_layout {
 uintptr_t base;
 size_t allocation;
 uint32_t fourcc;
 struct sgl_nv12_plane planes[2];
};
static bool
sgl_nv12_read_layout(IOSurfaceRef s,uint32_t plane,GLenum format,GLenum type,struct sgl_nv12_layout *out)
{
 memset(out,0,sizeof(*out));
 if(!s || plane>1 || type!=GL_UNSIGNED_BYTE ||
    (plane==0 ? format!=GL_RED && format!=GL_LUMINANCE : format!=GL_RG && format!=GL_LUMINANCE_ALPHA))return false;
 out->fourcc=IOSurfaceGetPixelFormat(s);
 if((out->fourcc!=0x34323076 && out->fourcc!=0x34323066) || IOSurfaceGetPlaneCount(s)!=2)return false;
 size_t w=IOSurfaceGetWidth(s),h=IOSurfaceGetHeight(s);
 out->base=(uintptr_t)IOSurfaceGetBaseAddress(s);out->allocation=IOSurfaceGetAllocSize(s);
 if(!w || !h || w>16384 || h>16384 || (w&1) || (h&1) || !out->base ||
    !out->allocation || out->allocation>UINTPTR_MAX-out->base)return false;
 for(unsigned i=0;i<2;i++){
  struct sgl_nv12_plane *p=&out->planes[i];uintptr_t at=(uintptr_t)IOSurfaceGetBaseAddressOfPlane(s,i);
  p->width=IOSurfaceGetWidthOfPlane(s,i);p->height=IOSurfaceGetHeightOfPlane(s,i);
  p->pitch=IOSurfaceGetBytesPerRowOfPlane(s,i);p->bpe=IOSurfaceGetBytesPerElementOfPlane(s,i);
  if(!at || at<out->base || p->width!=(i?w/2:w) || p->height!=(i?h/2:h) || p->bpe!=(i?2:1) ||
     IOSurfaceGetElementWidthOfPlane(s,i)!=1 || IOSurfaceGetElementHeightOfPlane(s,i)!=1)return false;
  p->offset=at-out->base;size_t row=p->width*p->bpe;
  if(!p->pitch || p->pitch<row || p->offset>out->allocation || p->height>(out->allocation-p->offset)/p->pitch ||
     p->height>SGL_NV12_COPY_MAX/row)return false;
  p->bytes=row*p->height;
 }
 const struct sgl_nv12_plane *y=&out->planes[0],*uv=&out->planes[1];
 if(y->offset+y->height*y->pitch>uv->offset)return false;
 return true;
}
static bool
sgl_nv12_layout_equal(const struct sgl_nv12_layout *a,const struct sgl_nv12_layout *b)
{
 if(a->base!=b->base || a->allocation!=b->allocation || a->fourcc!=b->fourcc)return false;
 for(unsigned i=0;i<2;i++){
  const struct sgl_nv12_plane *x=&a->planes[i],*y=&b->planes[i];
  if(x->width!=y->width || x->height!=y->height || x->pitch!=y->pitch || x->bpe!=y->bpe || x->offset!=y->offset || x->bytes!=y->bytes)return false;
 }
 return true;
}
static bool
sgl_nv12_copy_rows(const struct sgl_nv12_layout *s,uint32_t plane,uint8_t *dst,size_t size)
{
 if(plane>1 || !dst || !s->base || s->allocation>UINTPTR_MAX-s->base)return false;
 const struct sgl_nv12_plane *p=&s->planes[plane];
 if(!p->width || !p->height || !p->bpe || p->width>SIZE_MAX/p->bpe)return false;
 size_t row=p->width*p->bpe;
 if(!p->pitch || p->pitch<row || p->offset>s->allocation || p->height>(s->allocation-p->offset)/p->pitch ||
    p->height>SGL_NV12_COPY_MAX/row || size<row*p->height)return false;
 for(size_t y=0;y<p->height;y++)memcpy(dst+y*row,(const void *)(s->base+p->offset+y*p->pitch),row);
 return true;
}
#endif
