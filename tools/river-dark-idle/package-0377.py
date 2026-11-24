#!/usr/bin/env python3
"""Package isolated0377 offline from exact0372; never accesses a device."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,struct,subprocess,sys
p=argparse.ArgumentParser();p.add_argument('build_manifest',type=Path);p.add_argument('output',type=Path);a=p.parse_args();repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'tools'));import adt,mkpayload
sha=lambda data:hashlib.sha256(data).hexdigest();file_sha=lambda p:sha(p.read_bytes());build=json.loads(a.build_manifest.read_text());assert build['exit']==0 and build['source_commit']=='1e35632bc8f3caea00e981e7a018d156e511233d';assert set(build['new_patches'])=={'0373-river-dark-vsync-idle.patch'}
root=Path(build['kernel']).parents[4];src=root/'xnu';seed=Path(build['seed'])/'dxb/xnu';kernel=Path(build['kernel']);assert file_sha(kernel)==build['kernel_sha256'];assert not a.output.exists();a.output.mkdir(parents=True)
base=Path('/Users/matttyson/Developer/Codex/2026-11-20/river-performance-milestone/outputs/river-fastboot-0372/river-fastboot-0372.img');rollback='3f635c85bafdf1a5f25f30c65ed5003683fa2578d9f25fa09f52e42c9ba9f1a4';assert file_sha(base)==rollback
for name in ['bsd/dev/river_fastboot.h','bsd/kern/kern_shutdown.c','iokit/Kernel/arm/SweetPlatformExpert.cpp','bsd/dev/sweet_keys.c']:
 assert file_sha(src/name)==file_sha(seed/name),name
# Actual XNU numeric parser, compiled with ASan/UBSan.
parser=(src/'pexpert/gen/bootargs.c').read_text()
def extract(start):
 i=parser.index(start);j=parser.index('\n}\n',i)+3;return parser[i:j]
code='#include <assert.h>\n#include <stdio.h>\ntypedef int boolean_t;\n#define TRUE 1\n#define FALSE 0\n#define NUM 0\n#define STR 1\ntypedef boolean_t (*argsep_func_t)(char);\n'+extract('static boolean_t\nisargsep(char c)')+extract('getval(\n\tchar *s,').join(['static int\n',''])+'\nint main(){long long a,b;assert(getval("=1048576",&a,isargsep,FALSE)==NUM);assert(getval("=1M",&b,isargsep,FALSE)==NUM && a==b && b==1048576);assert(getval("=0xc",&a,isargsep,FALSE)==NUM);assert(getval("=12",&b,isargsep,FALSE)==NUM && a==b && b==12);puts("Exact XNU getval numeric equivalence PASS");}\n'
(a.output/'bootargs-host.c').write_text(code);subprocess.run(['xcrun','clang','-O1','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',str(a.output/'bootargs-host.c'),'-o',str(a.output/'bootargs-host')],check=True);r=subprocess.run([str(a.output/'bootargs-host')],capture_output=True,text=True,check=True);(a.output/'bootargs-test.txt').write_text(r.stdout)
# Existing reviewed repacker independently verifies every rebased kernel segment.
image=a.output/'river-dark-idle-0377.img';clock=Path('/Users/matttyson/Developer/Codex/2026-11-20/river-video-milestone/work/clock-0370');r=subprocess.run([sys.executable,str(repo/'tools/river-repack-audio.py'),'--base',str(base),'--base-sha256',rollback,'--kernel',str(kernel),'--clock-helper',str(clock),'--output',str(image)],check=True,capture_output=True,text=True);pack=json.loads(r.stdout)
def unpack(data):
 ks=struct.unpack_from('<I',data,8)[0];rs=struct.unpack_from('<I',data,16)[0];page=struct.unpack_from('<I',data,36)[0];off=page+(ks+page-1)//page*page;payload=data[off:off+rs];assert payload[:8]==b'SWEETXNU';return page,ks,off,payload
original=base.read_bytes();data=bytearray(image.read_bytes());page,ks,offset,payload=unpack(data);_,bks,boff,bpayload=unpack(original);old=payload[0x48:0x2a8].split(b'\0')[0];assert old==bpayload[0x48:0x2a8].split(b'\0')[0] and len(old)==607
assert old.split().count(b'msgbuf=1048576')==1 and old.split().count(b'debug=0xc')==1 and old.split().count(b'rfast=1')==1 and not any(t.startswith(b'rdi=') for t in old.split())
new=old.replace(b'msgbuf=1048576',b'msgbuf=1M').replace(b'debug=0xc',b'debug=12')+b' rdi=1';assert len(new)==607 and len(new)<608
payload=bytearray(payload);payload[0x48:0x2a8]=new.ljust(608,b'\0');data[offset:offset+len(payload)]=payload;digest=hashlib.sha1()
for part in [data[page:page+ks],payload,b'',b'']:digest.update(part);digest.update(struct.pack('<I',len(part)))
data[576:608]=digest.digest().ljust(32,b'\0');image.write_bytes(data)
def blobs_and_tree(payload):
 n=struct.unpack_from('<I',payload,12)[0];virt=struct.unpack_from('<Q',payload,16)[0];phys=struct.unpack_from('<Q',payload,56)[0];dt,dl=struct.unpack_from('<2Q',payload,32);tree,_=adt.parse(payload[dt:dt+dl]);chosen=next(c for c in tree.children if c.name=='chosen');mmap=next(c for c in chosen.children if c.name=='memory-map');blobs={}
 for name,flags,value in mmap.props:
  if name.startswith('River'):
   addr,size=struct.unpack('<2Q',value);va=addr-phys+virt
   for i in range(n):
    sva,vs,off,length=struct.unpack_from('<4Q',payload,0x2a8+i*32)
    if sva<=va and va+size<=sva+length:blobs[name]=bytes(payload[off+va-sva:off+va-sva+size]);break
   else:raise AssertionError(name)
 mmap.props=[p for p in mmap.props if p[0] not in blobs];return blobs,adt.serialize(tree)
blobs,tree=blobs_and_tree(payload);before,btree=blobs_and_tree(bpayload);assert blobs==before and tree==btree and data[page:page+ks]==original[page:page+bks];assert len(data)<38000000
# Final packaged kernel segments remain exact after command-line mutation.
kdata=bytearray(kernel.read_bytes());macho=mkpayload.parse_macho(kdata);mkpayload.apply_chained_fixups(kdata,macho);packed={struct.unpack_from('<4Q',payload,0x2a8+i*32)[0]:struct.unpack_from('<4Q',payload,0x2a8+i*32) for i in range(struct.unpack_from('<I',payload,12)[0])}
for seg in macho['segs']:
 if seg['vmsize']:
  va,vs,off,length=packed[seg['vmaddr']];assert length==seg['filesize'] and payload[off:off+length]==kdata[seg['fileoff']:seg['fileoff']+length]
# Native object symbols/disassembly show both reset and dark code compiled.
objects=list((root/'build/xnu.obj').rglob('SweetFramebuffer.cpo'))+list((root/'build/xnu.obj').rglob('sweet_keys.o'));assert len(objects)==2
nm=subprocess.check_output(['xcrun','nm',str(kernel)],text=True);required=['wakeVsyncLocked','river_fastboot_reset','river_fastboot_prepare'];assert all(x in nm for x in required)
dis=subprocess.check_output(['xcrun','llvm-objdump','--disassemble','--demangle',str(objects[0])],text=True);assert 'wakeVsyncLocked' in dis and 'armVsync' in dis;(a.output/'framebuffer-disassembly.txt').write_text(dis)
strings=subprocess.check_output(['strings',str(kernel)],text=True);assert 'RIVER FB IDLE: wake' in strings and 'RIVER FB IDLE: enter' in strings and 'river_fastboot_detail' in strings
subprocess.run(['xcrun','dwarfdump','--uuid',str(kernel)],check=True,stdout=(a.output/'kernel-uuid.txt').open('w'))
manifest=dict(pack,image=str(image.resolve()),image_sha256=file_sha(image),image_bytes=len(data),cmdline_bytes=len(new),boot_arguments=new.decode(),rollback_image=str(base),rollback_sha256=rollback,build_manifest=str(a.build_manifest.resolve()),source_commit=build['source_commit'],device_access=False,device_validated=False,fit_copy_optimization_included=False,bluetooth_candidate_included=False,unrelated_payload_blobs_exact=True,riverfiles_exact=True,shim_exact=True,adt_configuration_exact=True,final_kernel_segments_exact=True,reset_sources_exact_0372=True,compiled_symbols_verified=required,numeric_bootargs_equivalence=True,opt_in='rdi=1',reset_opt_in='rfast=1',native_objects={str(p):file_sha(p) for p in objects},payload_blob_sha256={k:sha(v) for k,v in blobs.items()},package_source_sha256=file_sha(Path(__file__)))
(a.output/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest,indent=2))
