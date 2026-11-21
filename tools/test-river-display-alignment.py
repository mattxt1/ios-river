#!/usr/bin/env python3
"""Compile actual publication; exercise the matching CF dictionary contracts."""
from pathlib import Path
import re,subprocess,tempfile
repo=Path(__file__).resolve().parent.parent
with tempfile.TemporaryDirectory(prefix='display-align-',dir=repo.parents[1]) as directory:
 root=Path(directory);path='iokit/Kernel/arm/SweetFramebuffer.cpp';(root/path).parent.mkdir(parents=True)
 for patch in sorted((repo/'xnu/patches').glob('*.patch')):
  parts=re.findall(r'(?ms)^--- [^\n]+\n\+\+\+ b/'+re.escape(path)+r'\n.*?(?=^diff --git |^--- |\Z)',patch.read_text(errors='replace'))
  if parts:subprocess.run(['patch','--batch','--silent','--fuzz=0','-p1','-d',str(root)],input=''.join(parts).encode(),check=True)
 source=(root/path).read_text();start=source.index('\tsetProperty(kIOUserClientClassKey,');end=source.index('\n\tregisterService();',start);actual=source[start:end]
 assert 'DisplayPipeStrideRequirements' not in actual
 prelude=r'''
#import <Foundation/Foundation.h>
#include <cassert>
#include <cstdint>
#include <map>
#include <string>
static int live;
static bool fail_dict,fail_number,fail_member,fail_registry;
struct OSObject { int refs=1;OSObject(){++live;}virtual ~OSObject(){--live;}void retain(){++refs;}void release(){if(!--refs)delete this;}virtual id cf()=0; };
struct OSNumber:OSObject {uint64_t value;unsigned bits;OSNumber(uint64_t v,unsigned b):value(v),bits(b){}static OSNumber *withNumber(uint64_t v,unsigned b){return fail_number?nullptr:new OSNumber(v,b);}id cf() override{return @(value);} };
struct OSString:OSObject {std::string value;OSString(const char *v):value(v){}id cf() override{return @(value.c_str());}};
struct OSBoolean:OSObject {bool value;OSBoolean(bool v):value(v){}id cf() override{return @(value);}};
struct OSDictionary:OSObject {
 std::map<std::string,OSObject *> values;
 static OSDictionary *withCapacity(unsigned n){assert(n==1);return fail_dict?nullptr:new OSDictionary;}
 bool setObject(const char *key,OSObject *value){if(fail_member)return false;assert(value);value->retain();values[key]=value;return true;}
 ~OSDictionary(){for(auto &p:values)p.second->release();}
 id cf() override{NSMutableDictionary *dict=[NSMutableDictionary dictionary];for(auto &p:values)dict[@(p.first.c_str())]=p.second->cf();return dict;}
};
#define OSSafeReleaseNULL(p) do{if(p){(p)->release();(p)=nullptr;}}while(0)
#ifndef kIOUserClientClassKey
#define kIOUserClientClassKey "IOUserClientClass"
#endif
struct Framebuffer {
 std::map<std::string,OSObject *> properties;
 ~Framebuffer(){for(auto &p:properties)p.second->release();}
 bool setProperty(const char *key,OSObject *value){if(fail_registry && !strcmp(key,"DisplayPipePlaneBaseAlignment"))return false;assert(value);value->retain();properties[key]=value;return true;}
 void setProperty(const char *key,const char *value){auto *v=new OSString(value);setProperty(key,v);v->release();}
 void setProperty(const char *key,bool value){auto *v=new OSBoolean(value);setProperty(key,v);v->release();}
 void setProperty(const char *key,uint64_t value,unsigned bits){auto *v=OSNumber::withNumber(value,bits);assert(v);setProperty(key,v);v->release();}
 id get(const char *key){auto it=properties.find(key);return it==properties.end()?nil:it->second->cf();}
 void publish(){
'''
 tests=r'''
 }
};
// The matching iOS16 helper starts at64, gets the dictionary's named number,
// type-checks the inner value, then passes its byte count onward unchanged.
static uint32_t alignment(id property,NSString *key) {
 uint32_t bytes=64;
 if(property){CFTypeRef value=CFDictionaryGetValue((__bridge CFDictionaryRef)property,(__bridge const void *)key);
  if(value && CFGetTypeID(value)==CFNumberGetTypeID()){int64_t n=64;assert(CFNumberGetValue((CFNumberRef)value,kCFNumberSInt64Type,&n));bytes=(uint32_t)n;}}
 return bytes;
}
static uint32_t align_up(uint32_t value,uint32_t bytes){return (value+bytes-1)/bytes*bytes;}
int main(){@autoreleasepool {
 BOOL scalar_threw=NO;@try{(void)alignment(@64,@"PlaneBaseAlignmentLinear");}@catch(NSException *e){scalar_threw=[e.name isEqual:@"NSInvalidArgumentException"] && [e.reason containsString:@"objectForKey:"];}
 assert(scalar_threw); // Reproduce the actual old failure through Foundation.
 for(int failure=0;failure<5;++failure){
  fail_dict=failure==1;fail_number=failure==2;fail_member=failure==3;fail_registry=failure==4;
  {Framebuffer fb;fb.publish();
   assert([fb.get("IOUserClientClass") isEqual:@"IOMobileFramebufferUserClient"]);
   assert([fb.get("external") isEqual:@NO]);
#if defined(RIVER)
   id plane=fb.get("DisplayPipePlaneBaseAlignment");
   if(failure==0){assert([plane isKindOfClass:NSDictionary.class]);auto *dict=dynamic_cast<OSDictionary *>(fb.properties.at("DisplayPipePlaneBaseAlignment"));assert(dict && dict->values.size()==1);auto *number=dynamic_cast<OSNumber *>(dict->values.at("PlaneBaseAlignmentLinear"));assert(number && number->value==64 && number->bits==32);}
   else assert(plane==nil);
   assert(alignment(plane,@"PlaneBaseAlignmentLinear")==64);
#else
   assert(failure==0);assert([fb.get("DisplayPipePlaneBaseAlignment") isEqual:@64]);
#endif
   // No new stride property: retain its independently verified64-byte fallback.
   assert(fb.get("DisplayPipeStrideRequirements")==nil);
   assert(alignment(nil,@"StrideLinearHorizontal")==64);
   assert(alignment(@{@"StrideLinearHorizontal":@128},@"StrideLinearHorizontal")==128);
   assert(alignment(@{@"PlaneBaseAlignmentLinear":@128},@"PlaneBaseAlignmentLinear")==128);
   assert(alignment(@{@"StrideLinearHorizontal":@"not-number"},@"StrideLinearHorizontal")==64);
   assert(align_up(1281,64)==1344 && align_up(65,64)==128); // Bytes, never mask63 or exponent6.
  }assert(live==0);
#if !defined(RIVER)
  break;
#endif
 }
 puts("PASS actual framebuffer publication, old NSNumber/CFDictionary exception, plane/stride dictionary byte units, absent stride fallback, retained ownership/failure paths and unchanged other-board behavior");
}}
'''
 (root/'test.mm').write_text(prelude+actual+tests)
 for board in ['river','other']:
  command=['xcrun','clang++','-std=c++17','-fobjc-arc','-Wall','-Wextra','-Werror','-fsanitize=address,undefined','-framework','Foundation']
  if board=='river':command+=['-DRIVER=1']
  subprocess.run(command+[str(root/'test.mm'),'-o',str(root/board)],check=True)
  subprocess.run([str(root/board)],check=True)
