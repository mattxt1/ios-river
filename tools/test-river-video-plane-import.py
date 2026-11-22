#!/usr/bin/env python3
"""Execute actual sweetgl import code with IOSurface/Mesa boundary mocks.

This is an offline discriminator, not a rendering or hardware-success test.
It also demonstrates why removing the multi-plane format gate alone is unsafe.
"""
from pathlib import Path
import argparse
import re
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
p = argparse.ArgumentParser()
p.add_argument('--renderer-source', type=Path, help='Also test a preserved exact eagl.c')
args = p.parse_args()
patch = (repo/'mesa/patches/0001-freedreno-river-iokit-backend.patch').read_text()
section = re.search(r'(?ms)^diff --git a/(src/[^\n]+/sweetgl/eagl.c) b/[^\n]+\n(.*?)(?=^diff --git |\Z)', patch)[2]
source = '\n'.join(line[1:] for line in section.splitlines() if line.startswith('+') and not line.startswith('+++'))
sources = [('tracked export', source)]
if args.renderer_source:
    sources.append(('preserved renderer source', args.renderer_source.read_text()))

prelude = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef unsigned GLenum; typedef unsigned GLuint; typedef int GLint;
typedef int GLsizei; typedef void *GLeglImageOES;
enum pipe_format { PIPE_FORMAT_NONE, PACKED, LUMA, CHROMA };
enum { GL_UNSIGNED_BYTE=1, GL_RGBA=2, GL_BGRA_EXT=3, GL_RED=4, GL_RG=5,
 GL_LUMINANCE=6, GL_LUMINANCE_ALPHA=7, GL_TEXTURE_2D=8, GL_TEXTURE_BINDING_2D=9,
 GL_NO_ERROR=0, PIPE_TEXTURE_2D=10, PIPE_BIND_SAMPLER_VIEW=1,
 PIPE_BIND_RENDER_TARGET=2, PIPE_BIND_SHARED=4, WINSYS_HANDLE_TYPE_KMS=11,
 DRM_FORMAT_MOD_LINEAR=0, PIPE_HANDLE_USAGE_FRAMEBUFFER_WRITE=12 };
struct fake_surface { unsigned count; uintptr_t base; size_t offsets[3],w[3],h[3],pitch[3],bpe[3]; };
typedef struct fake_surface *IOSurfaceRef;
static unsigned IOSurfaceGetPixelFormat(IOSurfaceRef s){(void)s;return 0x34323076;}
static unsigned IOSurfaceGetID(IOSurfaceRef s){(void)s;return 51;}
static size_t IOSurfaceGetPlaneCount(IOSurfaceRef s){return s->count;}
static size_t IOSurfaceGetWidthOfPlane(IOSurfaceRef s,unsigned i){assert(i<3);return s->w[i];}
static size_t IOSurfaceGetHeightOfPlane(IOSurfaceRef s,unsigned i){assert(i<3);return s->h[i];}
static size_t IOSurfaceGetBytesPerRowOfPlane(IOSurfaceRef s,unsigned i){assert(i<3);return s->pitch[i];}
static size_t IOSurfaceGetBytesPerElementOfPlane(IOSurfaceRef s,unsigned i){assert(i<3);return s->bpe[i];}
static size_t IOSurfaceGetBytesPerElement(IOSurfaceRef s){return s->bpe[0];}
static void *IOSurfaceGetBaseAddress(IOSurfaceRef s){return (void *)s->base;}
static void *IOSurfaceGetBaseAddressOfPlane(IOSurfaceRef s,unsigned i){return (void *)(s->base+s->offsets[i]);}
struct pipe_resource { unsigned target; enum pipe_format format; unsigned width0,height0,depth0,array_size,bind; };
struct winsys_handle { unsigned type,handle,stride,offset; enum pipe_format format; uint64_t modifier; };
struct sgl_image { enum pipe_format format; unsigned internalformat; struct pipe_resource *res; };
struct surf_res { unsigned id,w,h,pitch; enum pipe_format format; uintptr_t base; };
struct pipe_screen { struct pipe_resource *(*resource_from_handle)(struct pipe_screen *,const struct pipe_resource *,struct winsys_handle *,unsigned); };
static unsigned imports,layouts,copies,attachments,marks,last_offset,last_w,last_h;
static unsigned unit_held[1]; static int trace_left; static uintptr_t vm_page_mask=16383;
static unsigned active_unit(void){return 0;}
static void reset(void){imports=layouts=copies=attachments=marks=last_offset=last_w=last_h=0;}
static enum pipe_format gl_format(GLenum f,GLenum t,unsigned *internal){(void)t;*internal=f;return f==GL_RED||f==GL_LUMINANCE?LUMA:f==GL_RG||f==GL_LUMINANCE_ALPHA?CHROMA:PACKED;}
static enum pipe_format surface_format(unsigned f,size_t b,unsigned *internal){(void)f;(void)b;*internal=GL_RGBA;return PACKED;}
static void set_swizzle(GLenum t,bool b){(void)t;(void)b;}
static void upload_format(unsigned f,size_t b,GLenum *fmt,GLenum *type){(void)f;(void)b;*fmt=GL_RGBA;*type=GL_UNSIGNED_BYTE;}
static bool copy_surface(IOSurfaceRef s,GLenum t,GLenum f,GLenum type,size_t w,size_t h,size_t pitch,const char *why){(void)s;(void)t;(void)f;(void)type;(void)w;(void)h;(void)pitch;(void)why;++copies;return true;}
static struct pipe_resource *surf_res_get(const struct surf_res *k){(void)k;return NULL;}
static void surf_res_put(const struct surf_res *k,struct pipe_resource *r){(void)k;(void)r;}
static int sweet_drm_import_iosurface(unsigned id,uint64_t base,unsigned *handle,uint64_t *size){assert(id==51 && base);++imports;*handle=7;*size=262144;return 0;}
static struct pipe_resource *from_handle(struct pipe_screen *s,const struct pipe_resource *t,struct winsys_handle *h,unsigned usage){(void)s;(void)usage;static struct pipe_resource res;++layouts;last_offset=h->offset;last_w=t->width0;last_h=t->height0;res=*t;return &res;}
static struct pipe_screen *sweetgl_screen(void){static struct pipe_screen s={from_handle};return &s;}
static void sweet_drm_mark_render_target(struct pipe_resource *r){assert(r);++marks;}
static void copy_forget(unsigned t){(void)t;}
static void _mesa_EGLImageTargetTexture2DOES(GLenum t,GLeglImageOES i){(void)t;assert(((struct sgl_image *)i)->res);++attachments;}
static GLenum glGetError(void){return GL_NO_ERROR;}
static void tex_size_bound(GLenum t,unsigned level,GLsizei w,GLsizei h){(void)t;(void)level;(void)w;(void)h;}
static void pipe_resource_reference(struct pipe_resource **r,struct pipe_resource *value){*r=value;}
static void glGetIntegerv(GLenum e,GLint *v){(void)e;*v=0;}
#define sweet_drm_log(...) ((void)0)
#define sgl_log(...) ((void)0)
#define TRACE(...) ((void)0)
'''
tests = r'''
static void check_reject(IOSurfaceRef s,unsigned plane,GLenum format){
 reset();assert(!bind_surface(s,GL_TEXTURE_2D,format,GL_UNSIGNED_BYTE,plane,"texImageIOSurface"));
 assert(!imports && !layouts && !copies && !attachments && !marks);
}
int main(void){
 struct fake_surface s={.count=0,.base=0x100000123ULL,
  .offsets={0,65536,131072},.w={320,160,160},.h={180,90,90},
  .pitch={1280,320,320},.bpe={4,2,2}};
 reset();assert(bind_surface(&s,GL_TEXTURE_2D,GL_BGRA_EXT,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));
 assert(imports==1 && layouts==1 && attachments==1 && !marks && last_offset==0x123 && last_w==320 && last_h==180);
 reset();s.pitch[0]=1281;assert(bind_surface(&s,GL_TEXTURE_2D,GL_BGRA_EXT,GL_UNSIGNED_BYTE,0,"texImageIOSurface"));
 assert(copies==1 && !imports);s.pitch[0]=1280;
 reset();assert(bind_surface(&s,GL_TEXTURE_2D,0,0,0,"attachImage"));assert(marks==1);
 s.count=2;s.pitch[0]=384;s.bpe[0]=1;
 for(unsigned plane=0;plane<2;++plane){
  check_reject(&s,plane,plane?GL_RG:GL_RED);
  check_reject(&s,plane,plane?GL_LUMINANCE_ALPHA:GL_LUMINANCE);
 }
 s.count=3;check_reject(&s,2,GL_RED);
 // A tempting format-gate-only edit still imports the whole BO, but loses
 // all whole pages of the chroma-plane displacement in winsys_handle.offset.
 s.count=2;reset();
 assert(format_gate_only_bind_surface(&s,GL_TEXTURE_2D,GL_RG,GL_UNSIGNED_BYTE,1,"texImageIOSurface"));
 assert(last_w==160 && last_h==90 && last_offset==0x123);
 assert(last_offset != 0x123+s.offsets[1]);
 // With an unaligned pitch that same edit has no per-plane copy fallback.
 s.pitch[1]=322;reset();
 assert(format_gate_only_bind_surface(&s,GL_TEXTURE_2D,GL_RG,GL_UNSIGNED_BYTE,1,"texImageIOSurface"));
 assert(!copies && imports==1);
 puts("PASS actual sweetgl: packed import/copy/render-target preserved; NV12 Y/UV both rejected before import; format-gate-only edit loses UV whole-page offset and omits unaligned-plane fallback");
}
'''
for label, text in sources:
    start = text.index('static bool\nbind_surface(')
    end = text.index('\n/* ---- EAGLContext ---- */', start)
    actual = text[start:end]
    gate = 'img.format = format && !multi ? gl_format(format, type, &img.internalformat) : PIPE_FORMAT_NONE;'
    assert actual.count(gate) == 1
    experiment = actual.replace('bind_surface(', 'format_gate_only_bind_surface(', 1).replace(
        gate, 'img.format = format ? gl_format(format, type, &img.internalformat) : PIPE_FORMAT_NONE;')
    with tempfile.TemporaryDirectory(prefix='video-plane-import-', dir=repo.parents[1]) as folder:
        root = Path(folder)
        (root/'test.c').write_text(prelude+actual+experiment+tests)
        subprocess.run(['xcrun','clang','-std=c11','-Wall','-Wextra','-Werror',
            '-Wno-unused-variable','-Wno-unused-but-set-variable','-fsanitize=address,undefined',
            str(root/'test.c'),'-o',str(root/'test')], check=True)
        print(label, flush=True)
        subprocess.run([str(root/'test')], check=True)
