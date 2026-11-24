#!/usr/bin/env python3
"""Offline temporary wake-readiness image on exact device-verified0377."""
from pathlib import Path
import argparse,ast,hashlib,json,struct,subprocess,sys,uuid
p=argparse.ArgumentParser();p.add_argument('build_manifest',type=Path);p.add_argument('output',type=Path);a=p.parse_args();repo=Path(__file__).resolve().parents[2];sys.path.insert(0,str(repo/'tools'));import adt,mkpayload
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();build=json.loads(a.build_manifest.read_text());assert build['exit']==0 and build['source_commit']=='523c0d16a10d1466eba6168c76d1b1c72a35262d';assert set(build['new_patches'])=={'0374-river-readonly-wake-readiness.patch'};kernel=Path(build['kernel']);assert sha(kernel)==build['kernel_sha256'];root=kernel.parents[4];seed=Path(build['seed'])/'dxb';out=a.output.resolve();assert not out.exists();out.mkdir(parents=True)
base=repo.parents[1]/'outputs/river-dark-idle-0377/river-dark-idle-0377.img';base_sha='7d1d76f1abc47a8e2cdab7aafaa956a84a44fc7f3b4cbf7c751211af4a31da65';assert sha(base)==base_sha
# Exact same tested scheduling, reset and shutdown implementation.
for name in ['iokit/Kernel/arm/SweetFramebuffer.cpp','iokit/Kernel/arm/river_dark_idle.h','bsd/dev/river_fastboot.h','bsd/kern/kern_shutdown.c','iokit/Kernel/arm/SweetPlatformExpert.cpp']:
 assert sha(root/'xnu'/name)==sha(seed/'xnu'/name),name
old=(seed/'xnu/bsd/dev/sweet_keys.c').read_text();new=(root/'xnu/bsd/dev/sweet_keys.c').read_text();assert new==old.replace('#include "river_fastboot.h"','#include "river_fastboot.h"\n#include "river_wake_readiness.h"');assert sha(root/'xnu/bsd/dev/river_wake_readiness.h')==sha(repo/'tools/river-wake-readiness/river-wake-readiness.h')
helper=repo.parents[1]/'outputs/river-wake-readiness';assert sha(helper)=='6d1365084d403e3c529806c18deecdb81562ef69987bcc44f9da967a5518918d';subprocess.run(['codesign','--verify','--strict',str(helper)],check=True)
image=out/'river-wake-readiness-test.img';r=subprocess.run([sys.executable,str(repo/'tools/river-repack-audio.py'),'--base',str(base),'--base-sha256',base_sha,'--kernel',str(kernel),'--clock-helper','/Users/matttyson/Developer/Codex/2026-11-20/river-video-milestone/work/clock-0370','--output',str(image)],capture_output=True,text=True,check=True);pack=json.loads(r.stdout)
# Reuse only independently auditable pure decoders from previous package tool.
src=ast.parse((repo/'tools/river-dark-idle/package-0377.py').read_text());ns={'struct':struct,'adt':adt};functions=[n for n in src.body if isinstance(n,ast.FunctionDef) and n.name in ['unpack','blobs_and_tree']];assert len(functions)==2;exec(compile(ast.Module(body=functions,type_ignores=[]),'<payload-decoders>','exec'),ns)
original=base.read_bytes();candidate=image.read_bytes();page,ks,off,payload=ns['unpack'](candidate);bp,bks,bo,bpayload=ns['unpack'](original);blobs,tree=ns['blobs_and_tree'](payload);before,btree=ns['blobs_and_tree'](bpayload);assert blobs==before and tree==btree and candidate[page:page+ks]==original[bp:bp+bks];args=payload[0x48:0x2a8].split(b'\0')[0];assert args==bpayload[0x48:0x2a8].split(b'\0')[0] and len(args)==607 and args.split().count(b'rdi=1')==1 and args.split().count(b'rfast=1')==1
kdata=bytearray(kernel.read_bytes());macho=mkpayload.parse_macho(kdata);mkpayload.apply_chained_fixups(kdata,macho);segments={struct.unpack_from('<4Q',payload,0x2a8+i*32)[0]:struct.unpack_from('<4Q',payload,0x2a8+i*32) for i in range(struct.unpack_from('<I',payload,12)[0])}
for seg in macho['segs']:
 if seg['vmsize']:
  va,vs,offset,length=segments[seg['vmaddr']];assert length==seg['filesize'] and payload[offset:offset+length]==kdata[seg['fileoff']:seg['fileoff']+length]
nm=subprocess.check_output(['xcrun','nm',str(kernel)],text=True);required=['river_wake_readiness_sysctl','river_fastboot_prepare','river_fastboot_reset','wakeVsyncLocked'];assert all(name in nm for name in required)
objects=list((root/'build/xnu.obj').rglob('sweet_keys.o'));assert len(objects)==1;dis=subprocess.check_output(['xcrun','llvm-objdump','--disassemble','--demangle',str(objects[0])],text=True);assert 'river_wake_readiness_sysctl' in dis and 'river_fastboot_reset' in dis;(out/'input-object-disassembly.txt').write_text(dis)
uuid_result=subprocess.check_output(['xcrun','dwarfdump','--uuid',str(kernel)],text=True);(out/'kernel-uuid.txt').write_text(uuid_result);ident=uuid_result.split()[1];uuid.UUID(ident)
helper_copy=out/'river-wake-readiness';helper_copy.write_bytes(helper.read_bytes());helper_copy.chmod(0o700);assert sha(helper_copy)==sha(helper)
manifest=dict(pack,image=str(image),kernel_uuid=ident,build_manifest=str(a.build_manifest.resolve()),source_commit=build['source_commit'],base_image=str(base),rollback_image=str(base),rollback_sha256=base_sha,boot_arguments=args.decode(),same_bootargs_as_0377=True,unrelated_payload_exact=True,riverfiles_exact=True,firmware_exact=True,shim_exact=True,adt_configuration_exact=True,final_kernel_segments_exact=True,dark_idle_sources_exact_0377=True,reset_sources_exact_0377=True,compiled_symbols_verified=required,helper=str(helper_copy),helper_sha256=sha(helper_copy),helper_native_seconds=3,host_seconds=5,output_cap_bytes=4096,device_access=False,device_validated=False,new_hardware_writes=False,actual_suspend=False,fit_copy_included=False,bluetooth_candidate_included=False,package_source_sha256=sha(Path(__file__)),input_object_sha256=sha(objects[0]))

for source,name in [(repo/'tools/river-wake-readiness/PAIRING.md','PAIRING.md'),(repo/'tools/river-wake-readiness/analyze.py','analyze.py')]:
 (out/name).write_bytes(source.read_bytes())
manifest['paired_procedure_sha256']=sha(out/'PAIRING.md');manifest['analyzer_sha256']=sha(out/'analyze.py')
(out/'candidate-manifest.json').write_text(json.dumps(manifest,indent=2));print(json.dumps(manifest,indent=2))
