#!/usr/bin/env python3
"""Execute the real serialized lock-result code against the iOS 16 getter ABI."""
from pathlib import Path
import re
import subprocess
import tempfile

repo = Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory(prefix='plane-layout-',dir=repo.parents[1]) as folder:
    root = Path(folder)
    path = 'iokit/Kernel/arm/SweetSurface.cpp'
    (root/path).parent.mkdir(parents=True)
    for patch in sorted((repo/'xnu/patches').glob('*.patch')):
        text = patch.read_text(errors='replace')
        sections = re.findall(r'(?ms)^--- [^\n]+\n\+\+\+ b/'+re.escape(path)+r'\n.*?(?=^diff --git |^--- |\Z)',text)
        if sections:
            subprocess.run(['patch','--batch','--silent','--fuzz=0','-p1','-d',str(root)],
                input=''.join(sections).encode(),check=True)
    source = (root/path).read_text()
    start = source.index('static void\nsweet_surface_fill_result(')
    end = source.index('\nstatic IOReturn\nsweet_struct_out',start)
    actual = source[start:end]
    assert actual.count('put32(p, 0x10, pl->bytesPerRow);') == 1
    legacy = actual.replace('sweet_surface_fill_result','legacy_fill_result').replace(
        'put32(p, 0x10, pl->bytesPerRow);','put32(p, 0x08, pl->bytesPerRow);')
    prelude = r'''
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <array>
#define SWEET_SURFACE_RESULT_SIZE 0xa68
#define SWEET_SURFACE_TIMESTAMPS 0x800
struct sweet_surface_plane {
 uint32_t width,height,bytesPerRow,offset,size;
 uint16_t bytesPerElement;
 uint8_t elementWidth,elementHeight;
};
struct SweetSurface {
 uint32_t id,width,height,bytesPerRow,offset,pixelFormat,allocSize;
 uint16_t bytesPerElement;
 uint8_t elementWidth,elementHeight;
 uint32_t cacheMode,planeCount,parentID,wrapDelta;
 sweet_surface_plane planes[20];
};
struct Mapping { uint64_t address; uint64_t getAddress(){return address;} };
struct SweetSurfaceRef { Mapping *data,*state; };
static void put32(uint8_t *p,unsigned at,uint32_t value){memcpy(p+at,&value,4);}
static void put64(uint8_t *p,unsigned at,uint64_t value){memcpy(p+at,&value,8);}
static uint32_t get32(const uint8_t *p,unsigned at){uint32_t value;memcpy(&value,p+at,4);return value;}
// Actual iOS 16.7 getter offsets relative to the framework client. The
// supplied buffer is the lock result copied to client+0x68.
static uint32_t framework_stride(const uint8_t *out,unsigned plane) {
 return get32(out,0xe0-0x68+plane*0x80);
}
'''
    tests = r'''
int main() {
 Mapping pixels{0x100000000},state{0x200000000};SweetSurfaceRef ref{&pixels,&state};
 SweetSurface surface{};surface.id=27;surface.width=320;surface.height=180;
 surface.bytesPerRow=1280;surface.pixelFormat=0x42475241;surface.allocSize=245760;
 surface.bytesPerElement=4;surface.elementWidth=surface.elementHeight=1;
 std::array<uint8_t,SWEET_SURFACE_RESULT_SIZE> out,old;
 sweet_surface_fill_result(&surface,&ref,out.data());legacy_fill_result(&surface,&ref,old.data());
 assert(out==old); // Every nonplanar output byte is preserved.
 // A packed BGRA may carry one explicit IOSurface plane even when
 // CoreVideo exposes a nonplanar view. Serialize that plane intact.
 surface.planeCount=1;
 surface.planes[0]={320,180,1280,0,1280*180,4,1,1};
 sweet_surface_fill_result(&surface,&ref,out.data());
 assert(get32(out.data(),0x38)==1 && framework_stride(out.data(),0)==1280);
 assert(get32(out.data(),0x68)==320 && get32(out.data(),0x6c)==180);
 assert(get32(out.data(),0x74)==0 && get32(out.data(),0x7c)==1280*180);
 for (unsigned count : {1u,2u,3u,20u}) {
  surface.planeCount=count;
  for(unsigned i=0;i<count;++i) {
   auto &p=surface.planes[i];p.width=320/(i?2:1);p.height=180/(i?2:1);
   p.bytesPerRow=384+i*64;p.offset=16384+i*98304;p.size=p.bytesPerRow*p.height;
   p.bytesPerElement=i==1?2:1;p.elementWidth=p.elementHeight=1;
  }
  sweet_surface_fill_result(&surface,&ref,out.data());legacy_fill_result(&surface,&ref,old.data());
  assert(!memcmp(out.data(),old.data(),0x68)); // Shared header is untouched.
  for(unsigned i=0;i<count;++i) {
   const auto &p=surface.planes[i];unsigned base=0x68+i*0x80;
   assert(framework_stride(out.data(),i)==p.bytesPerRow);
   assert(framework_stride(old.data(),i)==0); // Prior ABI fails reconstruction.
   assert(get32(out.data(),base)==p.width && get32(out.data(),base+4)==p.height);
   assert(get32(out.data(),base+0xc)==p.offset && get32(out.data(),base+0x14)==p.size);
   assert(!memcmp(out.data()+base+0x18,old.data()+base+0x18,0x68));
   assert(get32(out.data(),base+8)==0);
  }
 }
 puts("PASS actual plane serializer: iOS16 stride getter, legacy zero-stride failure, packed BGRA plane1 and 1/2/3/20 planes, preserved nonplanar/header/base/size/element fields");
}
'''
    (root/'test.cpp').write_text(prelude+actual+legacy+tests)
    subprocess.run(['xcrun','clang++','-std=c++17','-Wall','-Wextra','-Werror',
        '-fsanitize=address,undefined',str(root/'test.cpp'),'-o',str(root/'test')],check=True)
    subprocess.run([str(root/'test')],check=True)
