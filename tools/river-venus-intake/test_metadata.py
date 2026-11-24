#!/usr/bin/env python3
from pathlib import Path
import argparse,copy,hashlib,importlib.util,json,struct,sys,subprocess
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
f=Path(__file__).resolve().parent;spec=importlib.util.spec_from_file_location('venus_mdt',f/'metadata.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
loader=(a.stock/'peripheral-loader.c').read_text();trusted=(a.stock/'subsys-pil-tz.c').read_text();dts=(a.stock/'msm8953.dtsi').read_text()
assert hashlib.sha256((a.stock/'peripheral-loader.c').read_bytes()).hexdigest()=='c9fd963697ca5ca07eb946335cb41041bb9a745c3912707c3da78b540be239ff'
assert hashlib.sha256((a.stock/'subsys-pil-tz.c').read_bytes()).hexdigest()=='a67fd250c746632eae5f8e97bfcfd816f5ed67561bcd84c3a39f5bd037d047b7'
for token in ['struct elf32_phdr phdr[]','!!(p->p_flags & BIT(27))','((0x7', 'fw->size != seg->filesz']:
 if token!='((0x7':assert token in loader
assert '#define segment_is_hash(flag) (((flag) & (0x7 << 24)) == (0x2 << 24))' in loader
assert '"%s.b%02d"' in loader and 'int num = seg->num;' in loader
assert 'qcom,pas-id = <9>' in dts and 'size = <0 0x0800000>' in dts
assert 'pil_init_image_trusted' in trusted and 'PAS_INIT_IMAGE_CMD' in trusted and 'pil_auth_and_reset' in trusted
assert loader.index('trace_pil_event("before_init_image"')<loader.index('trace_pil_event("before_mem_setup"')<loader.index('trace_pil_event("before_load_seg"')<loader.index('trace_pil_event("before_auth_reset"')
# Synthetic ELF only. No real firmware or signature fixture is invented.
ident=b'\x7fELF\x01\x01\x01'+b'\0'*9
base_header=[ident,2,40,1,0x1000,52,0,0,52,32,4,0,0,0]
ph=[[0,0,0,0,0,0,0,0],[1,0,0,0,8,8,2<<24,0],[1,0,0,0x1000,8,16,1<<27,4096],[1,0,0,0x2000,0,4096,1<<27,4096]]
def fixture(h=None,ps=None,tail=b'opaque synthetic not a signature'):
 return m.E.pack(*(h or base_header))+b''.join(m.P.pack(*x) for x in (ps or ph))+tail
cases=0
result=m.check_bundle(fixture(),{'venus.b02':b'12345678'});assert result['intake_complete'] and not result['signature_verified'] and not result['qualified_for_load'];assert result['segments'][1]['file'] is None;cases+=1
assert result['segments'][0]['zero_fill_bytes']==8 and result['page_rounded_span']==8192;cases+=1
for index in range(len(fixture())):
 try:m.layout(fixture()[:index])
 except ValueError:pass
 else:assert index>52+4*32 # An opaque trailer's format/auth is intentionally not parsed.
 cases+=1
for field,value in [(0,b'\x7fELF\x02\x01\x01'+b'\0'*9),(0,b'\x7fELF\x01\x02\x01'+b'\0'*9),(3,2),(4,0x9000),(5,64),(8,64),(9,56),(10,0),(10,129)]:
 h=base_header.copy();h[field]=value
 try:m.layout(fixture(h));raise AssertionError('accepted invalid header')
 except ValueError:cases+=1
for seg_index,field,value in [(2,4,17),(2,3,0xfffffff0),(2,6,0),(2,7,3),(2,7,0x800000),(3,3,0x1008),(3,5,0x900000),(1,6,0),(2,5,0)]:
 ps=copy.deepcopy(ph);ps[seg_index][field]=value
 try:m.layout(fixture(ps=ps));raise AssertionError('accepted unsupported/invalid segments')
 except ValueError:cases+=1
for blobs in [{},{'venus.b00':b'12345678'},{'venus.b02':b'x'*7},{'venus.b02':b'x'*9},{'venus.b02':b'12345678','venus.b01':b'ignored'}]:
 try:m.check_bundle(fixture(),blobs);raise AssertionError('accepted invalid bundle')
 except ValueError:cases+=1
# Original program index drives filename even with many skipped/nonload headers.
for index in range(2,128):
 ps=[ph[0]]*index+[ph[2]];ps[1]=ph[1];h=base_header.copy();h[10]=len(ps)
 r=m.layout(fixture(h,ps));assert r['segments'][0]['file']==f'venus.b{index:02d}';assert not r['signature_verified'];cases+=1
# Differential flags against the exact stock classification functions.
def function(signature):
 start=loader.index(signature);b=loader.index('{',start);depth=0
 for i in range(b,len(loader)):
  depth+=(loader[i]=='{')-(loader[i]=='}')
  if depth==0:return loader[start:i+1]
c="""#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#define BIT(x) (1u<<(x))
#define PT_LOAD 1
#define segment_is_hash(flag) (((flag) & (0x7 << 24)) == (0x2 << 24))
struct elf32_phdr {uint32_t p_type,p_offset,p_vaddr,p_paddr,p_filesz,p_memsz,p_flags,p_align;};
"""+function('static bool segment_is_relocatable(')+'\n'+function('static int segment_is_loadable(')+"""
int main(void){for(unsigned i=0;i<256;i++){struct elf32_phdr p={1,0,0,0x1000,8,16,i<<24,4096};printf("%u %d %d\\n",i,segment_is_loadable(&p),segment_is_relocatable(&p));}return 0;}
"""
(a.output/'segment-oracle.c').write_text(c)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-fsanitize=address,undefined',str(a.output/'segment-oracle.c'),'-o',str(a.output/'segment-oracle')],check=True)
oracle=subprocess.run([str(a.output/'segment-oracle')],capture_output=True,text=True,check=True)
for line in oracle.stdout.splitlines():
 flags,load,reloc=map(int,line.split());ps=copy.deepcopy(ph);ps[2][6]=flags<<24
 try:r=m.layout(fixture(ps=ps))
 except ValueError:assert not (load and reloc)
 else:assert load and reloc and r['segments'][0]['program_index']==2
 cases+=1
# Explicit observed stock-container mode; no generic ignored extras.
ps=copy.deepcopy(ph);ps[0][4]=52+4*32;ps[1][4]=40+32*4
prefix=fixture(ps=ps,tail=b'')
tail=bytearray(40+32*4);tail[40:72]=hashlib.sha256(prefix).digest();tail[104:136]=hashlib.sha256(b'12345678').digest()
mdt=prefix+bytes(tail);containers={'venus.b00':prefix,'venus.b01':bytes(tail),'venus.b02':b'12345678'}
assert m.check_stock_bundle(mdt,containers)['container_duplicates_proven'];cases+=1
plan=m.staging_plan(mdt,containers)['relative_staging_plan'];assert plan['physical_base'] is None and not plan['execution_enabled'] and plan['PAS_id']==9 and plan['metadata_copy_before_init']['bytes']==len(mdt);cases+=1
for bad in [dict(containers,**{'venus.b00':b'x'+mdt[1:180]}),dict(containers,**{'venus.b01':mdt[180:]+b'x'}),{'venus.b02':b'12345678'},dict(containers,**{'venus.b09':b'x'})]:
 try:m.check_stock_bundle(mdt,bad);raise AssertionError('accepted wrong containers')
 except ValueError:cases+=1
bad=dict(containers,**{'venus.b02':b'87654321'})
try:m.check_stock_bundle(mdt,bad);raise AssertionError('accepted corrupt split digest')
except ValueError:cases+=1
bad_tail=bytearray(tail);bad_tail[104]^=1;bad=dict(containers,**{'venus.b01':bytes(bad_tail)})
try:m.check_stock_bundle(prefix+bytes(bad_tail),bad);raise AssertionError('accepted corrupt embedded digest')
except ValueError:cases+=1
(a.output/'synthetic-layout.json').write_text(json.dumps(result,indent=2)+'\n')
report={'passed':True,'cases':cases,'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','stock_C_flag_cases':256,'oracle_sanitizers':['address','undefined'],'real_firmware_tested':False,'signature_verified':False,'device_access':False,'native_build':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in [f/'metadata.py',Path(__file__),a.stock/'peripheral-loader.c',a.stock/'peripheral-loader.h',a.stock/'subsys-pil-tz.c',a.stock/'msm8953.dtsi']}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps({'passed':True,'cases':cases}))
