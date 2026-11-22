/* Isolated offscreen discriminator. Fixed selected renderer, no display/app/decoder. */
#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>
#import <IOSurface/IOSurfaceRef.h>
#import <OpenGLES/EAGL.h>
#import <OpenGLES/ES3/gl.h>
#import <objc/runtime.h>
#include <CommonCrypto/CommonDigest.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <mach-o/loader.h>
#include <signal.h>
#include <sys/stat.h>
#include <unistd.h>
#include "river-video-plane-pattern.h"
#include "river-video-plane-geometry.h"
#include "river-video-plane-json.h"
#ifndef RIVER_PLANE_TOKEN
#error RIVER_PLANE_TOKEN required
#endif
#ifndef RIVER_PLANE_RENDERER_PATH
#define RIVER_PLANE_RENDERER_PATH "/usr/local/lib/sweetgl-p0340.dylib"
#define RIVER_PLANE_RENDERER_SHA "e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc"
#define RIVER_PLANE_RENDERER_BYTES 20074720
#endif
static const char *rendererPath=RIVER_PLANE_RENDERER_PATH;
static const char *rendererSHA=RIVER_PLANE_RENDERER_SHA;
@interface EAGLContext (RiverPlanePrivate)
- (void *)getMacroContextPrivate;
- (BOOL)texImageIOSurface:(IOSurfaceRef)surface target:(NSUInteger)target internalFormat:(NSUInteger)internal
 width:(uint32_t)width height:(uint32_t)height format:(NSUInteger)format type:(NSUInteger)type
 plane:(uint32_t)plane invert:(BOOL)invert;
@end
#define GL_FUNCTIONS(X) \
 X(glGetString) X(glGetError) X(glGenTextures) X(glTexImage2D) X(glTexParameteri) \
 X(glGenFramebuffers) X(glBindFramebuffer) X(glGenRenderbuffers) X(glBindRenderbuffer) \
 X(glRenderbufferStorage) X(glFramebufferRenderbuffer) X(glCheckFramebufferStatus) \
 X(glCreateShader) X(glShaderSource) X(glCompileShader) X(glGetShaderiv) X(glDeleteShader) \
 X(glCreateProgram) X(glAttachShader) X(glBindAttribLocation) X(glLinkProgram) X(glGetProgramiv) \
 X(glDeleteProgram) X(glUseProgram) X(glGetUniformLocation) X(glUniform1i) \
 X(glGenVertexArrays) X(glBindVertexArray) X(glGenBuffers) X(glBindBuffer) X(glBufferData) \
 X(glVertexAttribPointer) X(glEnableVertexAttribArray) X(glViewport) X(glDisable) \
 X(glActiveTexture) X(glPixelStorei) X(glFinish) X(glReadPixels) \
 X(glDeleteBuffers) X(glDeleteVertexArrays) X(glDeleteFramebuffers) X(glDeleteRenderbuffers)
static struct {
#define MEMBER(name) __typeof__(&name) name;
 GL_FUNCTIONS(MEMBER)
#undef MEMBER
} g;
/* Hash-pinned p0340 macro ABI. Use its binding/draw/delete wrappers so texture
 * shadows and copy seed refresh match the actual CA import path. Other GL
 * calls resolve explicitly in the same library, never Apple's GL exports. */
struct Macro {void *rctx;void *dispatch[1036];};
static struct Macro *macro;
static void bindTexture(GLuint tex){((void(*)(void *,GLenum,GLuint))macro->dispatch[5])(macro->rctx,GL_TEXTURE_2D,tex);}
static void deleteTextures(GLsizei n,const GLuint *tex){((void(*)(void *,GLsizei,const GLuint *))macro->dispatch[59])(macro->rctx,n,tex);}
static void draw(void){((void(*)(void *,GLenum,GLint,GLsizei))macro->dispatch[65])(macro->rctx,GL_TRIANGLE_STRIP,0,4);}
static unsigned outputBytes;
static bool cleanupFailed;
static const char *stage="startup";
static void emit(NSDictionary *fields) {
 NSMutableDictionary *record=[fields mutableCopy];record[@"token"]=@RIVER_PLANE_TOKEN;
 NSData *data=[NSJSONSerialization dataWithJSONObject:record options:NSJSONWritingSortedKeys error:nil];
 if(!data || data.length>4096 || outputBytes+data.length+1>32768)_exit(RVP_INDETERMINATE);
 outputBytes+=(unsigned)data.length+1;fwrite(data.bytes,1,data.length,stdout);putchar('\n');
}
static void deadline(int sig){(void)sig;static const char line[]="{\"event\":\"deadline\",\"result\":\"indeterminate\",\"exit\":124}\n";write(STDOUT_FILENO,line,sizeof(line)-1);_exit(124);}
static bool owner(const void *address){Dl_info info={0};return address && dladdr(address,&info) && info.dli_fname && !strcmp(info.dli_fname,rendererPath);}
static NSString *loadedUUID(const void *address) {
 Dl_info info={0};if(!owner(address) || !dladdr(address,&info))return nil;
 const struct mach_header_64 *h=info.dli_fbase;if(!h || h->magic!=MH_MAGIC_64 || h->sizeofcmds>65536 || h->ncmds>1024)return nil;
 const uint8_t *at=(const uint8_t *)(h+1),*end=at+h->sizeofcmds;
 for(unsigned i=0;i<h->ncmds;i++){
  if((size_t)(end-at)<sizeof(struct load_command))return nil;
  const struct load_command *c=(const void *)at;if(c->cmdsize<sizeof(*c) || c->cmdsize>(size_t)(end-at))return nil;
  if(c->cmd==LC_UUID && c->cmdsize==sizeof(struct uuid_command))return [[NSUUID alloc] initWithUUIDBytes:((const struct uuid_command *)c)->uuid].UUIDString;
  at+=c->cmdsize;
 }return nil;
}
static bool hashRenderer(void) {
 int fd=open(rendererPath,O_RDONLY|O_NOFOLLOW);if(fd<0)return false;
 struct stat st;bool ok=!fstat(fd,&st) && S_ISREG(st.st_mode) && st.st_size==RIVER_PLANE_RENDERER_BYTES;
 CC_SHA256_CTX ctx;CC_SHA256_Init(&ctx);uint8_t bytes[16384],digest[32];ssize_t count;
 size_t total=0;count=0;
 while(ok && (count=read(fd,bytes,sizeof(bytes)))>0){total+=(size_t)count;if(total>RIVER_PLANE_RENDERER_BYTES){ok=false;break;}CC_SHA256_Update(&ctx,bytes,(CC_LONG)count);}
 close(fd);CC_SHA256_Final(digest,&ctx);char hex[65];
 for(unsigned i=0;i<32;i++)snprintf(hex+2*i,3,"%02x",digest[i]);
 return ok && count==0 && total==RIVER_PLANE_RENDERER_BYTES && !strcmp(hex,rendererSHA);
}
static GLuint shader(GLenum kind,const char *text) {
 GLuint s=g.glCreateShader(kind);g.glShaderSource(s,1,&text,NULL);g.glCompileShader(s);
 GLint ok=0;g.glGetShaderiv(s,GL_COMPILE_STATUS,&ok);if(!ok){g.glDeleteShader(s);return 0;}return s;
}
static GLuint program(unsigned mode) {
 const char *vs="#version 300 es\nin vec2 position;out vec2 uv;void main(){uv=(position+1.0)*0.5;gl_Position=vec4(position,0,1);}";
 const char *fs[]={
  "#version 300 es\nprecision highp float;uniform sampler2D texture0;in vec2 uv;out vec4 color;void main(){color=texture(texture0,uv);}",
  "#version 300 es\nprecision highp float;uniform sampler2D texture0;in vec2 uv;out vec4 color;void main(){color=vec4(texture(texture0,uv).r,0,0,1);}",
  "#version 300 es\nprecision highp float;uniform sampler2D texture0;in vec2 uv;out vec4 color;void main(){vec4 v=texture(texture0,uv);color=vec4(v.r,v.a,0,1);}",
  "#version 300 es\nprecision highp float;uniform sampler2D texture0;in vec2 uv;out vec4 color;void main(){vec4 v=texture(texture0,uv);color=vec4(v.r,v.g,0,1);}"};
 GLuint v=shader(GL_VERTEX_SHADER,vs),f=shader(GL_FRAGMENT_SHADER,fs[mode]);
 if(!v || !f){if(v)g.glDeleteShader(v);if(f)g.glDeleteShader(f);return 0;}
 GLuint p=g.glCreateProgram();g.glAttachShader(p,v);g.glAttachShader(p,f);g.glBindAttribLocation(p,0,"position");g.glLinkProgram(p);
 GLint ok=0;g.glGetProgramiv(p,GL_LINK_STATUS,&ok);g.glDeleteShader(v);g.glDeleteShader(f);
 if(!ok){g.glDeleteProgram(p);return 0;}return p;
}
static bool textureParameters(void) {
 g.glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_NEAREST);g.glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_NEAREST);
 g.glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,GL_CLAMP_TO_EDGE);g.glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,GL_CLAMP_TO_EDGE);
 return g.glGetError()==GL_NO_ERROR;
}
static bool readSamples(GLuint p,bool bgra,unsigned plane,unsigned phase,NSString *label) {
 g.glUseProgram(p);g.glUniform1i(g.glGetUniformLocation(p,"texture0"),0);draw();g.glFinish();
 uint8_t pixels[16*16*4],samples[4][4];memset(pixels,0xa5,sizeof(pixels));
 g.glReadPixels(0,0,16,16,GL_RGBA,GL_UNSIGNED_BYTE,pixels);GLenum error=g.glGetError();
 NSMutableArray *actual=[NSMutableArray array],*expected=[NSMutableArray array];
 for(unsigned q=0;q<4;q++){
  unsigned x=(q&1)?12:4,y=(q&2)?12:4;memcpy(samples[q],pixels+4*(y*16+x),4);uint8_t want[4];rvp_expected(bgra,plane,phase,q,want);
  [actual addObject:@[@(samples[q][0]),@(samples[q][1]),@(samples[q][2]),@(samples[q][3])]];
  [expected addObject:@[@(want[0]),@(want[1]),@(want[2]),@(want[3])]];
 }
 unsigned wrong=rvp_mismatches(samples,bgra,plane,phase);
 emit(@{@"event":@"readback",@"case":label,@"phase":@(phase),@"plane":@(plane),@"gl_error":@(error),@"mismatches":@(wrong),@"actual":actual,@"expected":expected,@"pass":rvp_json_bool(!error && !wrong)});
 return !error && !wrong;
}
static void geometryRecord(const struct rvp_geometry *s,bool bgra) {
 unsigned failures=rvp_geometry_failures(s,bgra);NSString *label=bgra?@"bgra":@"nv12";
 emit(@{@"event":@"geometry_allocation",@"case":label,@"buffer_available":rvp_json_bool(s->buffer_available),
  @"surface_available":rvp_json_bool(s->surface_available),@"base_available":rvp_json_bool(s->base_available),
  @"cv_planar":rvp_json_bool(s->cv_planar),@"cv_planes":@(s->cv_planes),@"surface_planes":@(s->surface_planes),
  @"cv_width":@(s->cv_width),@"cv_height":@(s->cv_height),@"surface_width":@(s->surface_width),@"surface_height":@(s->surface_height),
  @"cv_format":@(s->cv_format),@"surface_format":@(s->surface_format),@"allocation":@(s->allocation),
  @"root_stride":@(s->root_stride),@"root_bpe":@(s->root_bpe),@"root_element_width":@(s->root_element_width),@"root_element_height":@(s->root_element_height),
  @"lock_status":@(s->lock_status),@"unlock_status":@(s->unlock_status),@"layout_failures":@(failures),@"layout_valid":rvp_json_bool(!failures)});
 for(unsigned i=0;i<(bgra?1:2);i++){
  const struct rvp_plane_geometry *p=&s->planes[i];
  emit(@{@"event":@"geometry",@"case":label,@"format":@(s->surface_format),@"plane":@(i),
   @"width":@(p->width),@"height":@(p->height),@"stride":@(p->stride),@"bpe":@(p->bpe),
   @"element_width":@(p->element_width),@"element_height":@(p->element_height),
   @"cv_width":@(p->cv_width),@"cv_height":@(p->cv_height),@"cv_stride":@(p->cv_stride),
   @"base_available":rvp_json_bool(p->base_available),@"base_matches":rvp_json_bool(p->base_matches),
   @"offset_valid":rvp_json_bool(p->offset_valid),@"offset":@(p->offset),@"allocation":@(s->allocation)});
 }
}
static bool fill(CVPixelBufferRef buffer,bool bgra,unsigned phase) {
 if(CVPixelBufferLockBaseAddress(buffer,0))return false;bool ok=true;
 IOSurfaceRef s=CVPixelBufferGetIOSurface(buffer);uintptr_t root=(uintptr_t)IOSurfaceGetBaseAddress(s);size_t alloc=IOSurfaceGetAllocSize(s);
 for(unsigned i=0;i<(bgra?1:2);i++){
  uint8_t *base=bgra?CVPixelBufferGetBaseAddress(buffer):CVPixelBufferGetBaseAddressOfPlane(buffer,i);
  size_t stride=bgra?CVPixelBufferGetBytesPerRow(buffer):CVPixelBufferGetBytesPerRowOfPlane(buffer,i);
  size_t w=bgra?RVP_WIDTH:CVPixelBufferGetWidthOfPlane(buffer,i),h=bgra?RVP_HEIGHT:CVPixelBufferGetHeightOfPlane(buffer,i);
  size_t offset=(uintptr_t)base-root;unsigned bpe=bgra?4:i?2:1;
  ok=offset<=alloc && rvp_fill(base,alloc-offset,stride,w,h,bpe,phase,bgra,i) && ok;
  // Independent memory readback of all visible bytes before GL, including
  // both asymmetric UV components; padding is deliberately not sampled.
  for(size_t y=0;ok && y<h;y++)for(size_t x=0;x<w;x++){
   unsigned q=rvp_quadrant(x,y,w,h);uint8_t want[4];rvp_expected(bgra,i,phase,q,want);uint8_t *pixel=base+y*stride+x*bpe;
   if(bgra){if(pixel[0]!=want[2] || pixel[1]!=want[1] || pixel[2]!=want[0] || pixel[3]!=255)ok=false;}
   else if(pixel[0]!=want[0] || (i && pixel[1]!=want[1]))ok=false;
  }
 }
 if(CVPixelBufferUnlockBaseAddress(buffer,0))ok=false;
 emit(@{@"event":@"cpu_pattern",@"format":@(CVPixelBufferGetPixelFormatType(buffer)),@"phase":@(phase),@"seed":@(IOSurfaceGetSeed(s)),@"pass":rvp_json_bool(ok)});return ok;
}
static unsigned importPlane(EAGLContext *ctx,CVPixelBufferRef buffer,GLuint tex,bool bgra,unsigned plane,GLenum format,NSString *label,unsigned phase) {
 bindTexture(tex);if(!textureParameters()){emit(@{@"event":@"indeterminate",@"reason":@"texture_parameters",@"case":label,@"phase":@(phase),@"plane":@(plane)});return 3;}
 size_t w=bgra?RVP_WIDTH:CVPixelBufferGetWidthOfPlane(buffer,plane),h=bgra?RVP_HEIGHT:CVPixelBufferGetHeightOfPlane(buffer,plane);
 BOOL accepted=[ctx texImageIOSurface:CVPixelBufferGetIOSurface(buffer) target:GL_TEXTURE_2D internalFormat:format==0x80e1?GL_RGBA:format
  width:(uint32_t)w height:(uint32_t)h format:format type:GL_UNSIGNED_BYTE plane:plane invert:NO];
 GLenum error=g.glGetError();
 emit(@{@"event":@"import",@"case":label,@"phase":@(phase),@"plane":@(plane),@"gl_format":@(format),@"accepted":rvp_json_bool(accepted),@"gl_error":@(error)});
 return error?3:accepted?1:2;
}
static int execute(EAGLContext *ctx) {
 GLuint fbo=0,rbo=0,vao=0,vbo=0,tex[5]={0},programs[4]={0};CVPixelBufferRef bgra=NULL,nv12=NULL;
 bool uploadOK=false,bgraOK=false;unsigned pair[2]={0,0};int result=RVP_INDETERMINATE;
 @try {
  g.glGenFramebuffers(1,&fbo);g.glBindFramebuffer(GL_FRAMEBUFFER,fbo);g.glGenRenderbuffers(1,&rbo);g.glBindRenderbuffer(GL_RENDERBUFFER,rbo);
  g.glRenderbufferStorage(GL_RENDERBUFFER,GL_RGBA8,16,16);g.glFramebufferRenderbuffer(GL_FRAMEBUFFER,GL_COLOR_ATTACHMENT0,GL_RENDERBUFFER,rbo);
  if(g.glCheckFramebufferStatus(GL_FRAMEBUFFER)!=GL_FRAMEBUFFER_COMPLETE)return result;
  g.glGenVertexArrays(1,&vao);g.glBindVertexArray(vao);g.glGenBuffers(1,&vbo);g.glBindBuffer(GL_ARRAY_BUFFER,vbo);
  const GLfloat positions[]={-1,-1,1,-1,-1,1,1,1};g.glBufferData(GL_ARRAY_BUFFER,sizeof(positions),positions,GL_STATIC_DRAW);
  g.glVertexAttribPointer(0,2,GL_FLOAT,GL_FALSE,0,0);g.glEnableVertexAttribArray(0);g.glViewport(0,0,16,16);
  g.glDisable(GL_BLEND);g.glDisable(GL_DITHER);g.glDisable(GL_DEPTH_TEST);g.glDisable(GL_SCISSOR_TEST);
  g.glActiveTexture(GL_TEXTURE0);g.glPixelStorei(GL_PACK_ALIGNMENT,1);g.glPixelStorei(GL_UNPACK_ALIGNMENT,1);
  for(unsigned i=0;i<4;i++){programs[i]=program(i);if(!programs[i])return result;}
  g.glGenTextures(5,tex);bindTexture(tex[0]);if(!textureParameters())return result;
  uint8_t rgba[16];for(unsigned q=0;q<4;q++)rvp_rgb(q,rgba+q*4);
  g.glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA,2,2,0,GL_RGBA,GL_UNSIGNED_BYTE,rgba);
  uploadOK=readSamples(programs[0],true,0,0,@"direct_rgba_control");if(!uploadOK)return result;
  NSDictionary *attrs=@{(id)kCVPixelBufferIOSurfacePropertiesKey:@{}};
  CVReturn a=CVPixelBufferCreate(NULL,RVP_WIDTH,RVP_HEIGHT,kCVPixelFormatType_32BGRA,(__bridge CFDictionaryRef)attrs,&bgra);
  CVReturn b=CVPixelBufferCreate(NULL,RVP_WIDTH,RVP_HEIGHT,kCVPixelFormatType_420YpCbCr8BiPlanarVideoRange,(__bridge CFDictionaryRef)attrs,&nv12);
  emit(@{@"event":@"allocation",@"bgra_status":@(a),@"nv12_status":@(b)});
  struct rvp_geometry packedGeometry,planarGeometry;
  rvp_geometry_snapshot(bgra,true,&packedGeometry);rvp_geometry_snapshot(nv12,false,&planarGeometry);
  // Report BOTH read-only snapshots before either layout can gate execution.
  geometryRecord(&packedGeometry,true);geometryRecord(&planarGeometry,false);
  if(a || b || rvp_geometry_failures(&packedGeometry,true) || rvp_geometry_failures(&planarGeometry,false) || !fill(bgra,true,0))return result;
  bgraOK=importPlane(ctx,bgra,tex[0],true,0,0x80e1,@"bgra_iosurface_control",0)==1 && readSamples(programs[0],true,0,0,@"bgra_iosurface_control");
  if(!bgraOK)return result;
  const GLenum formats[2][2]={{GL_LUMINANCE,GL_LUMINANCE_ALPHA},{GL_RED,GL_RG}};
  for(unsigned mapping=0;mapping<2;mapping++){
   NSString *label=mapping?@"red_rg":@"luminance_alpha";GLuint *textures=tex+1+mapping*2;
   uint32_t lastSeed=0;
   for(unsigned phase=0;phase<3;phase++){
    if(!fill(nv12,false,phase)){pair[mapping]=3;break;}
    uint32_t seed=IOSurfaceGetSeed(CVPixelBufferGetIOSurface(nv12));
    if(phase && seed==lastSeed){pair[mapping]=3;emit(@{@"event":@"indeterminate",@"reason":@"seed_did_not_advance",@"case":label});break;}lastSeed=seed;
    if(!phase){
     unsigned accepted[2];for(unsigned plane=0;plane<2;plane++)accepted[plane]=importPlane(ctx,nv12,textures[plane],false,plane,formats[mapping][plane],label,phase);
     if(accepted[0]!=1 || accepted[1]!=1){pair[mapping]=accepted[0]==3 || accepted[1]==3?3:2;emit(@{@"event":@"mapping",@"case":label,@"result":pair[mapping]==2?@"rejected":@"indeterminate",@"updates":@"not_run_due_initial_import_failure"});break;}
    }
    // Reuse the same imported textures across CPU writes. Never reimport to
    // hide a stale copy/seed refresh bug. GLI draw exercises copy_refresh.
    bool pass=true;
    for(unsigned plane=0;plane<2;plane++){bindTexture(textures[plane]);bool one=readSamples(programs[plane?(mapping?3:2):1],false,plane,phase,label);pass=one && pass;}
    if(!pass){pair[mapping]=3;break;}pair[mapping]=1;
   }
  }
  result=rvp_classify(uploadOK,bgraOK,pair[0],pair[1]);return result;
 } @finally {
  if(tex[0])deleteTextures(5,tex);for(unsigned i=0;i<4;i++)if(programs[i])g.glDeleteProgram(programs[i]);
  if(vbo)g.glDeleteBuffers(1,&vbo);if(vao)g.glDeleteVertexArrays(1,&vao);if(fbo)g.glDeleteFramebuffers(1,&fbo);if(rbo)g.glDeleteRenderbuffers(1,&rbo);
  if(bgra)CFRelease(bgra);if(nv12)CFRelease(nv12);
  GLenum cleanupError=g.glGetError();cleanupFailed=cleanupError!=GL_NO_ERROR;
  emit(@{@"event":@"resource_cleanup",@"gl_error":@(cleanupError)});
  emit(@{@"event":@"controls",@"direct_rgba":rvp_json_bool(uploadOK),@"bgra_iosurface":rvp_json_bool(bgraOK),@"legacy_mapping":@(pair[0]),@"rg_mapping":@(pair[1])});
 }
}
int main(int argc,char **argv){@autoreleasepool{
 if(argc!=2 || strcmp(argv[1],"--run"))return 2;
 setvbuf(stdout,NULL,_IOLBF,0);signal(SIGALRM,deadline);alarm(12);
 int result=RVP_INDETERMINATE;EAGLContext *ctx=nil;
 @try {
  NSString *uuid=nil;
  // No inherited tracing/selftest/profiling, and no broad renderer logs.
  for(const char **name=(const char *[]){"SWEETGL_TEST","SWEETGL_TRACE","SWEETGL_PROFILE","SWEETGL_GLERR","SWEETGL_LOG",NULL};*name;name++)unsetenv(*name);
  stage="renderer_file";bool hashed=hashRenderer();emit(@{@"event":@"renderer_identity",@"path":@(rendererPath),@"expected_sha256":@(rendererSHA),@"file_hash_matches":rvp_json_bool(hashed)});
  if(!hashed)goto finished;
  stage="renderer_load";
  void *lib=dlopen(rendererPath,RTLD_NOW|RTLD_LOCAL);if(!lib)goto finished;
  stage="GL_symbol_owners";
#define LOAD(name) g.name=dlsym(lib,#name);if(!owner((const void *)g.name))goto finished;
  GL_FUNCTIONS(LOAD)
#undef LOAD
  SEL method=@selector(texImageIOSurface:target:internalFormat:width:height:format:type:plane:invert:);
  stage="EAGL_method_owner";
  Method m=class_getInstanceMethod(EAGLContext.class,method);
  if(!m || !owner((const void *)method_getImplementation(m)))goto finished;
  uuid=loadedUUID((const void *)method_getImplementation(m));
  stage="loaded_image_UUID";
  bool uuidOK=[uuid isEqualToString:@RIVER_PLANE_RENDERER_UUID];
  emit(@{@"event":@"loaded_image",@"uuid":uuid?:@"unavailable",@"uuid_matches":rvp_json_bool(uuidOK)});if(!uuidOK)goto finished;
  stage="EAGL_context";ctx=[[EAGLContext alloc] initWithAPI:kEAGLRenderingAPIOpenGLES3];
  if(!ctx || ![EAGLContext setCurrentContext:ctx])goto finished;
  stage="GLI_dispatch_owners";macro=[ctx getMacroContextPrivate];if(!macro || macro->rctx!=macro)goto finished;
  for(unsigned i=0;i<3;i++)if(!owner(macro->dispatch[((unsigned[]){5,59,65})[i]]))goto finished;
  stage="GL_renderer";const char *renderer=(const char *)g.glGetString(GL_RENDERER),*vendor=(const char *)g.glGetString(GL_VENDOR);
  bool expected=renderer && strstr(renderer,"FD506");
  emit(@{@"event":@"loaded_renderer",@"method_owner_matches":@YES,@"dispatch_owner_matches":@YES,@"gl_symbols_owner_matches":@YES,
   @"renderer":renderer?[[NSString alloc] initWithBytes:renderer length:strnlen(renderer,256) encoding:NSUTF8StringEncoding]:@"unavailable",
   @"vendor":vendor?[[NSString alloc] initWithBytes:vendor length:strnlen(vendor,128) encoding:NSUTF8StringEncoding]:@"unavailable",@"expected_gpu":rvp_json_bool(expected)});
  if(expected){stage="offscreen_cases";result=execute(ctx);if(cleanupFailed)result=RVP_INDETERMINATE;}
 finished:;
 } @catch(NSException *e){emit(@{@"event":@"exception",@"name":[e.name substringToIndex:MIN(e.name.length,128)],@"result":@"indeterminate"});result=RVP_INDETERMINATE;}
 @finally{if(ctx)[EAGLContext setCurrentContext:nil];ctx=nil;}
 emit(@{@"event":@"summary",@"exit":@(result),@"last_stage":@(stage),@"result":result==RVP_PASS?@"pass":result==RVP_REJECTED?@"rejected":@"indeterminate",@"scope":@"self-created offscreen component samples; no display or decode"});return result;
}}
