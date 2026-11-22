/* Actual candidate functions are injected below; mocks end at IOSurface/GL. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
typedef unsigned GLenum;typedef unsigned GLuint;typedef int GLint;typedef int GLsizei;typedef void *GLeglImageOES;
enum {GL_UNSIGNED_BYTE=0x1401,GL_HALF_FLOAT=0x140b,GL_RGBA=0x1908,GL_BGRA_EXT=0x80e1,
 GL_RED=0x1903,GL_RG=0x8227,GL_LUMINANCE=0x1909,GL_LUMINANCE_ALPHA=0x190a,
 GL_R8=0x8229,GL_RG8=0x822b,GL_RGBA16F=0x881a,GL_TEXTURE_2D=0xde1,GL_TEXTURE0=0x84c0,
 GL_UNPACK_ROW_LENGTH=1,GL_UNPACK_ALIGNMENT=2,GL_UNPACK_SKIP_ROWS=3,GL_UNPACK_SKIP_PIXELS=4,
 GL_PIXEL_UNPACK_BUFFER_BINDING=5,GL_PIXEL_UNPACK_BUFFER=6,GL_TEXTURE_BINDING_2D=7,GL_NO_ERROR=0,
 kIOSurfaceLockReadOnly=1,PIPE_TEXTURE_2D=1,PIPE_BIND_SAMPLER_VIEW=1,PIPE_BIND_RENDER_TARGET=2,
 PIPE_BIND_SHARED=4,WINSYS_HANDLE_TYPE_KMS=1,DRM_FORMAT_MOD_LINEAR=0,PIPE_HANDLE_USAGE_FRAMEBUFFER_WRITE=1};
#define TEXSZ_MAX 16
#define UNITS 16
struct fake_plane {size_t w,h,pitch,bpe,offset,ew,eh;};
struct fake_surface {unsigned count,fourcc,refs,seed,locks,unlocks;size_t w,h,alloc,pitch,bpe;uint8_t *data;struct fake_plane p[2];};
typedef struct fake_surface *IOSurfaceRef;
static bool lock_failure,unlock_failure,seed_race,malloc_failure,upload_failure;
static unsigned active,uploads,imports,attachments,texture_deletes,owned_mallocs,owned_frees,destroyed;
static GLuint unit_held[UNITS],unit_2d[UNITS],unit_rect[UNITS];static uint8_t tex_argb[TEXSZ_MAX];
static void *sgl_current=(void *)1;
static _Atomic uint64_t prof_refresh_t,prof_refresh_n;
static int trace_left;static uintptr_t vm_page_mask=16383;
static GLuint active_unit(void){return active;}
static uint64_t mach_absolute_time(void){static uint64_t ticks;return ++ticks;}
static unsigned IOSurfaceGetPixelFormat(IOSurfaceRef s){return s?s->fourcc:0;}
static unsigned IOSurfaceGetPlaneCount(IOSurfaceRef s){return s->count;}
static size_t IOSurfaceGetWidth(IOSurfaceRef s){return s->w;}
static size_t IOSurfaceGetHeight(IOSurfaceRef s){return s->h;}
static size_t IOSurfaceGetAllocSize(IOSurfaceRef s){return s->alloc;}
static size_t IOSurfaceGetBytesPerRow(IOSurfaceRef s){return s->pitch;}
static size_t IOSurfaceGetBytesPerElement(IOSurfaceRef s){return s->bpe;}
static size_t IOSurfaceGetWidthOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].w;}
static size_t IOSurfaceGetHeightOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].h;}
static size_t IOSurfaceGetBytesPerRowOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].pitch;}
static size_t IOSurfaceGetBytesPerElementOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].bpe;}
static size_t IOSurfaceGetElementWidthOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].ew;}
static size_t IOSurfaceGetElementHeightOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->p[p].eh;}
static void *IOSurfaceGetBaseAddress(IOSurfaceRef s){return s->data;}
static void *IOSurfaceGetBaseAddressOfPlane(IOSurfaceRef s,unsigned p){assert(p<2);return s->data?(void *)((uintptr_t)s->data+s->p[p].offset):NULL;}
static unsigned IOSurfaceGetID(IOSurfaceRef s){(void)s;return 41;}
static uint32_t IOSurfaceGetSeed(IOSurfaceRef s){if(seed_race){seed_race=false;s->seed++;}return s->seed;}
static int IOSurfaceLock(IOSurfaceRef s,unsigned options,uint32_t *seed){assert(options==1);if(lock_failure)return 1;s->locks++;*seed=s->seed;return 0;}
static int IOSurfaceUnlock(IOSurfaceRef s,unsigned options,void *seed){(void)seed;assert(options==1);s->unlocks++;return unlock_failure?1:0;}
static void CFRetain(IOSurfaceRef s){assert(s->refs);s->refs++;}
static void CFRelease(IOSurfaceRef s){assert(s->refs);if(!--s->refs){free(s->data);s->data=NULL;destroyed++;}}
struct texture {uint8_t *data;size_t size,w,h;GLenum format;GLint internal;};
static struct texture textures[TEXSZ_MAX];
static size_t tested_width=128,tested_height=256;
static GLint unpack[6]={0,5,8,2,3,9};static GLenum gl_error;
static void glGetIntegerv(GLenum name,GLint *out){*out=name==GL_TEXTURE_BINDING_2D?(GLint)unit_held[active]:unpack[name];}
static void glPixelStorei(GLenum name,GLint value){unpack[name]=value;}
static void glBindBuffer(GLenum target,GLuint value){assert(target==GL_PIXEL_UNPACK_BUFFER);unpack[5]=(GLint)value;}
static void glActiveTexture(GLenum unit){active=unit-GL_TEXTURE0;assert(active<UNITS);}
static void glTexImage2D(GLenum target,int level,GLint internal,GLsizei w,GLsizei h,int border,GLenum format,GLenum type,const void *data){
 assert(target==GL_TEXTURE_2D && !level && !border && type==GL_UNSIGNED_BYTE && data && !unpack[5]);
 unsigned bpe=format==GL_RED||format==GL_LUMINANCE?1:format==GL_RG||format==GL_LUMINANCE_ALPHA?2:4;
 assert(w>0 && h>0 && !unpack[3] && !unpack[4]);size_t row=(size_t)w*bpe,pitch=(unpack[1]?unpack[1]:(size_t)w)*bpe;
 GLuint tex=unit_held[active];assert(tex && tex<TEXSZ_MAX);struct texture *t=&textures[tex];
 free(t->data);t->data=malloc(row*(size_t)h);assert(t->data);t->size=row*(size_t)h;t->w=w;t->h=h;t->format=format;t->internal=internal;
 for(int y=0;y<h;y++)memcpy(t->data+(size_t)y*row,(const uint8_t *)data+(size_t)y*pitch,row);
 uploads++;if(upload_failure)gl_error=0x502;
}
static GLenum glGetError(void){GLenum e=gl_error;gl_error=0;return e;}
static void tex_size_bound(GLenum target,unsigned level,GLsizei w,GLsizei h){assert(target==GL_TEXTURE_2D && !level && w && h);}
static void set_swizzle(GLenum target,bool argb){assert(target==GL_TEXTURE_2D);tex_argb[unit_held[active]]=argb;}
static void glDeleteTextures(GLsizei n,const GLuint *ids){for(int i=0;i<n;i++){assert(ids[i]<TEXSZ_MAX);free(textures[ids[i]].data);memset(&textures[ids[i]],0,sizeof(textures[ids[i]]));texture_deletes++;}}
static void *host_malloc(size_t size){if(malloc_failure)return NULL;owned_mallocs++;return malloc(size);}
static void host_free(void *p){if(p)owned_frees++;free(p);}
enum pipe_format {PIPE_FORMAT_NONE,PACKED};
struct pipe_resource {unsigned target;enum pipe_format format;unsigned width0,height0,depth0,array_size,bind;};
struct winsys_handle {unsigned type,handle,stride,offset;enum pipe_format format;uint64_t modifier;};
struct sgl_image {struct pipe_resource *res;enum pipe_format format;unsigned internalformat;};
struct surf_res {unsigned id,w,h,pitch;enum pipe_format format;uintptr_t base;};
struct pipe_screen {struct pipe_resource *(*resource_from_handle)(struct pipe_screen *,const struct pipe_resource *,struct winsys_handle *,unsigned);};
static enum pipe_format gl_format(GLenum f,GLenum t,unsigned *internal){(void)t;*internal=f;return PACKED;}
static enum pipe_format surface_format(unsigned f,size_t b,unsigned *internal){(void)f;(void)b;*internal=GL_RGBA;return PACKED;}
static void upload_format(unsigned f,size_t b,GLenum *format,GLenum *type){(void)f;(void)b;*format=GL_BGRA_EXT;*type=GL_UNSIGNED_BYTE;}
static struct pipe_resource *surf_res_get(const struct surf_res *k){(void)k;return NULL;}
static void surf_res_put(const struct surf_res *k,struct pipe_resource *r){(void)k;(void)r;}
static int sweet_drm_import_iosurface(unsigned id,uint64_t base,unsigned *handle,uint64_t *size){assert(id && base);imports++;*handle=3;*size=147456;return 0;}
static struct pipe_resource *from_handle(struct pipe_screen *s,const struct pipe_resource *t,struct winsys_handle *h,unsigned usage){(void)s;(void)h;(void)usage;static struct pipe_resource r;r=*t;return &r;}
static struct pipe_screen *sweetgl_screen(void){static struct pipe_screen s={from_handle};return &s;}
static void sweet_drm_mark_render_target(struct pipe_resource *r){assert(r);}
static void _mesa_EGLImageTargetTexture2DOES(GLenum t,GLeglImageOES img){assert(t==GL_TEXTURE_2D && ((struct sgl_image *)img)->res);attachments++;}
static void pipe_resource_reference(struct pipe_resource **p,struct pipe_resource *value){*p=value;}
#define SGL_CUR(r) ((void)(r))
#define SGL_POST(r) ((void)(r))
#define sweet_drm_log(...) ((void)0)
#define sgl_log(...) ((void)0)
#define TRACE(...) ((void)0)
#define malloc host_malloc
#define free host_free
#include "candidate-functions.h"
#undef malloc
#undef free
static void bind(unsigned unit,unsigned tex){active=unit;unit_held[unit]=unit_2d[unit]=unit_rect[unit]=tex;}
static struct fake_surface fixture(bool padded){
 struct fake_surface s={.count=2,.fourcc=0x34323076,.refs=1,.seed=1,.w=128,.h=256,.alloc=65536,.pitch=196,.bpe=1};
 s.p[0]=(struct fake_plane){128,256,padded?144:128,1,64,1,1};
 s.p[1]=(struct fake_plane){64,128,padded?145:128,2,padded?36928:32832,1,1};
 s.data=malloc(s.alloc+32);assert(s.data);memset(s.data,0xa5,s.alloc+32);return s;
}
static void fill(struct fake_surface *s,unsigned phase){
 for(unsigned plane=0;plane<2;plane++){struct fake_plane *p=&s->p[plane];for(size_t y=0;y<p->h;y++)for(size_t x=0;x<p->w;x++){
  unsigned q=(x>=p->w/2)+2*(y>=p->h/2);uint8_t *at=s->data+p->offset+y*p->pitch+x*p->bpe;
  if(!plane)at[0]=(uint8_t)(phase?64+q*40:32+q*40);
  else {at[0]=(uint8_t)(phase==2?216-q*32:40+q*32);at[1]=(uint8_t)(phase==2?56+q*32:200-q*32);}
 }}s->seed++;
}
static void check(unsigned tex,unsigned plane,unsigned phase,GLenum format){
 struct texture *t=&textures[tex];assert(t->w==(plane?tested_width/2:tested_width) && t->h==(plane?tested_height/2:tested_height));assert(t->format==format);
 assert(t->internal==(format==GL_RED?GL_R8:format==GL_RG?GL_RG8:(GLint)format));
 unsigned bpe=plane?2:1;
 for(size_t y=0;y<t->h;y++)for(size_t x=0;x<t->w;x++){
  unsigned q=(x>=t->w/2)+2*(y>=t->h/2);uint8_t *at=t->data+(y*t->w+x)*bpe;
  if(!plane)assert(at[0]==(phase?64+q*40:32+q*40));
  else {assert(at[0]==(phase==2?216-q*32:40+q*32));assert(at[1]==(phase==2?56+q*32:200-q*32));}
 }
}
static void restore_state(void){unpack[1]=5;unpack[2]=8;unpack[3]=2;unpack[4]=3;unpack[5]=9;}
static void assert_state(void){assert(unpack[1]==5 && unpack[2]==8 && unpack[3]==2 && unpack[4]==3 && unpack[5]==9);}
static void forget_pair(struct fake_surface *s){GLuint ids[]={1,2};sgl_DeleteTextures(sgl_current,2,ids);assert(s->refs==1 && !copies[1].surface && !copies[2].surface);assert(s->locks==s->unlocks);}
static void refresh_pair(void){int previous=-1;copy_refresh(0,&previous);copy_refresh(1,&previous);if(previous>=0)glActiveTexture(GL_TEXTURE0+previous);}
static void rejection(struct fake_surface *s,unsigned plane,GLenum format,GLenum type){
 unsigned before=uploads,refs=s->refs;bind(0,1);assert(!bind_surface(s,GL_TEXTURE_2D,format,type,plane,"texImageIOSurface"));
 assert(uploads==before && s->refs==refs && s->locks==s->unlocks);assert_state();
}
int main(void){
 const GLenum formats[2][2]={{GL_LUMINANCE,GL_LUMINANCE_ALPHA},{GL_RED,GL_RG}};
 for(unsigned padded=0;padded<2;padded++)for(unsigned f=0;f<2;f++){
  struct fake_surface s=fixture(padded);fill(&s,0);uint8_t *original=malloc(s.alloc+32);memcpy(original,s.data,s.alloc+32);
  restore_state();unsigned oldImports=imports;
  for(unsigned plane=0;plane<2;plane++){bind(plane,plane+1);assert(bind_surface(&s,GL_TEXTURE_2D,formats[f][plane],GL_UNSIGNED_BYTE,plane,"texImageIOSurface"));check(plane+1,plane,0,formats[f][plane]);assert_state();}
  assert(imports==oldImports && s.refs==3 && !memcmp(original,s.data,s.alloc+32));free(original);
  active=0;unsigned n=uploads;refresh_pair();assert(uploads==n); // unchanged seed: no upload
  fill(&s,1);refresh_pair();check(1,0,1,formats[f][0]);check(2,1,1,formats[f][1]);assert_state();
  fill(&s,2);refresh_pair();check(1,0,2,formats[f][0]);check(2,1,2,formats[f][1]);assert_state();assert(s.refs==3);
  for(unsigned i=0;i<32;i++)assert(s.data[s.alloc+i]==0xa5);
  // Layout changes never reuse old plane storage; actual refresh/delete chain drops hold and texture.
  s.alloc-=1;s.seed++;int previous=-1;copy_refresh(0,&previous);assert(!copies[1].surface && !textures[1].data && s.refs==2);s.alloc++;
  forget_pair(&s);free(s.data);
 }
 struct fake_surface s=fixture(false);fill(&s,0);restore_state();
 for(unsigned bad=0;bad<15;bad++){
  struct fake_surface x=s;
  switch(bad){case 0:x.p[0].pitch=127;break;case 1:x.p[1].pitch=127;break;case 2:x.alloc=49215;break;
   case 3:x.p[1].offset=32831;break;case 4:x.p[1].bpe=1;break;case 5:x.p[0].ew=2;break;case 6:x.w=127;break;
   case 7:x.count=1;break;case 8:x.count=3;break;case 9:x.p[1].w=65;break;case 10:x.p[1].eh=2;break;
   case 11:x.data=NULL;break;case 12:x.p[1].offset=SIZE_MAX;break;case 13:x.p[0].pitch=SIZE_MAX;break;case 14:x.h=0;break;}
  rejection(&x,1,GL_RG,GL_UNSIGNED_BYTE);
 }
 rejection(&s,2,GL_RG,GL_UNSIGNED_BYTE);rejection(&s,0,GL_RG,GL_UNSIGNED_BYTE);rejection(&s,1,GL_RED,GL_UNSIGNED_BYTE);rejection(&s,0,GL_RED,GL_HALF_FLOAT);
 rejection(&s,0,0,GL_UNSIGNED_BYTE);
 assert(!bind_surface(&s,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"attachImage"));
 bind(0,0);assert(!bind_surface(&s,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));
 bind(0,TEXSZ_MAX);assert(!bind_surface(&s,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));bind(0,1);
 malloc_failure=true;rejection(&s,0,GL_RED,GL_UNSIGNED_BYTE);malloc_failure=false;
 lock_failure=true;rejection(&s,0,GL_RED,GL_UNSIGNED_BYTE);lock_failure=false;
 unlock_failure=true;rejection(&s,0,GL_RED,GL_UNSIGNED_BYTE);unlock_failure=false;
 seed_race=true;rejection(&s,0,GL_RED,GL_UNSIGNED_BYTE);
 upload_failure=true;bind(0,1);assert(!bind_surface(&s,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));upload_failure=false;assert(s.refs==1 && !copies[1].surface);assert_state();
 // Full-range NV12 has the same plane bytes; no implicit color conversion.
 s.fourcc=0x34323066;bind(0,1);assert(bind_surface(&s,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));check(1,0,0,GL_RED);
 GLuint one=1;sgl_DeleteTextures(sgl_current,1,&one);assert(s.refs==1);free(s.data);
 struct fake_surface owner=fixture(false);fill(&owner,0);bind(0,1);
 assert(bind_surface(&owner,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));assert(owner.refs==2);
 CFRelease(&owner);assert(owner.refs==1 && owner.data);fill(&owner,1);int held=-1;copy_refresh(0,&held);check(1,0,1,GL_RED);
 unsigned dead=destroyed;sgl_DeleteTextures(sgl_current,1,&one);assert(!owner.refs && !owner.data && destroyed==dead+1);
 struct fake_surface failed=fixture(false);fill(&failed,0);bind(0,1);
 assert(bind_surface(&failed,GL_TEXTURE_2D,GL_RED,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));fill(&failed,1);
 upload_failure=true;held=-1;copy_refresh(0,&held);upload_failure=false;
 assert(!copies[1].surface && !textures[1].data && failed.refs==1);assert_state();free(failed.data);
 // Synthetic layout at the original movie's dimensions; full offsets exceed
 // pages here too. This is a host fixture, not additional measured metadata.
 for(unsigned f=0;f<2;f++){
  struct fake_surface movie={.count=2,.fourcc=0x34323076,.refs=1,.seed=1,.w=320,.h=180,.alloc=98304,.pitch=492,.bpe=1};
  movie.p[0]=(struct fake_plane){320,180,320,1,64,1,1};movie.p[1]=(struct fake_plane){160,90,320,2,57664,1,1};
  movie.data=malloc(movie.alloc+32);memset(movie.data,0xa5,movie.alloc+32);tested_width=320;tested_height=180;fill(&movie,0);
  for(unsigned plane=0;plane<2;plane++){bind(plane,plane+1);assert(bind_surface(&movie,GL_TEXTURE_2D,formats[f][plane],GL_UNSIGNED_BYTE,plane,"texImageIOSurface"));check(plane+1,plane,0,formats[f][plane]);}
  active=0;fill(&movie,1);refresh_pair();check(1,0,1,formats[f][0]);check(2,1,1,formats[f][1]);
  fill(&movie,2);refresh_pair();check(1,0,2,formats[f][0]);check(2,1,2,formats[f][1]);forget_pair(&movie);free(movie.data);
 }
 tested_width=128;tested_height=256;
 // Match the native discriminator too: Y and UV textures alternate on ONE
 // sampler unit; each texture must keep its own plane and refresh geometry.
 struct fake_surface alternating=fixture(false);fill(&alternating,0);
 for(unsigned plane=0;plane<2;plane++){bind(0,plane+1);assert(bind_surface(&alternating,GL_TEXTURE_2D,formats[1][plane],GL_UNSIGNED_BYTE,plane,"texImageIOSurface"));}
 for(unsigned phase=0;phase<3;phase++){if(phase)fill(&alternating,phase);for(unsigned plane=0;plane<2;plane++){
  bind(0,plane+1);int previous=-1;copy_refresh(0,&previous);check(plane+1,plane,phase,formats[1][plane]);assert_state();
 }}forget_pair(&alternating);free(alternating.data);
 struct fake_surface huge=fixture(false);huge.w=huge.h=16384;huge.alloc=402653248;
 huge.p[0]=(struct fake_plane){16384,16384,16384,1,64,1,1};huge.p[1]=(struct fake_plane){8192,8192,16384,2,268435520,1,1};
 rejection(&huge,0,GL_RED,GL_UNSIGNED_BYTE);free(huge.data);
 // Packed fast import and unaligned-row copy execute the original bodies.
 struct fake_surface packed={.count=0,.fourcc=0x42475241,.refs=1,.seed=1,.w=128,.h=256,.alloc=147456,.pitch=512,.bpe=4};
 packed.p[0]=(struct fake_plane){128,256,512,4,0,1,1};packed.data=malloc(packed.alloc);memset(packed.data,0x55,packed.alloc);
 bind(0,3);unsigned before=imports;assert(bind_surface(&packed,GL_TEXTURE_2D,GL_BGRA_EXT,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));assert(imports==before+1 && attachments);
 packed.pitch=packed.p[0].pitch=516;unpack[5]=0;bind(0,3);assert(bind_surface(&packed,GL_TEXTURE_2D,GL_BGRA_EXT,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));assert(!copies[3].nv12 && copies[3].surface==&packed);
 packed.seed++;int previous=-1;copy_refresh(0,&previous);assert(!copies[3].nv12 && textures[3].w==128 && textures[3].h==256);
 GLuint id=3;sgl_DeleteTextures(sgl_current,1,&id);assert(packed.refs==1);free(packed.data);
 for(unsigned i=0;i<TEXSZ_MAX;i++)free(textures[i].data);
 assert(owned_mallocs==owned_frees);
 puts("PASS actual candidate bind/copy/refresh/delete: River64/32832 planes, LA/RG formats, Y-only/UV-only changes, odd/padded pitches, full bounds/rejections, GL state/PBO, locks/retains/seeds, failure invalidation and packed controls");
}
