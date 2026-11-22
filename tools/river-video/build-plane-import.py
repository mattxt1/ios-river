#!/usr/bin/env python3
"""Build/sign only; never connects to River or loads the iOS renderer on host."""
from pathlib import Path
import argparse,hashlib,json,os,re,secrets,struct,subprocess,uuid
p=argparse.ArgumentParser();p.add_argument('preserved_renderer',type=Path);p.add_argument('new_output',type=Path);p.add_argument('--candidate-manifest',type=Path);args=p.parse_args()
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
candidate=None;renderer_path='/usr/local/lib/sweetgl-p0340.dylib'
if args.candidate_manifest:
 candidate=json.loads(args.candidate_manifest.read_text());assert args.preserved_renderer.resolve()==Path(candidate['path']).resolve()
 assert sha(args.preserved_renderer)==candidate['sha256'] and candidate['native_build_passed'] and candidate['host_actual_functions_sanitizers_passed']
 assert candidate['rollback_sha256']=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc' and sha(Path(candidate['rollback_path']))==candidate['rollback_sha256']
 renderer_path=candidate['renderer_path'];assert re.fullmatch(r'/private/var/tmp/river-video-nv12-v[0-9]+\.dylib',renderer_path)
else:assert sha(args.preserved_renderer)=='e920bc040f8f72b3dd42b1f57a54476cdd543a3d20fbaf00420f9644ed5055dc'
data=args.preserved_renderer.read_bytes();assert struct.unpack_from('<I',data)[0]==0xfeedfacf
at=32;ident=None
for _ in range(struct.unpack_from('<I',data,16)[0]):
 command,size=struct.unpack_from('<II',data,at);assert size>=8
 if command==0x1b:ident=str(uuid.UUID(bytes=data[at+8:at+24])).upper()
 at+=size
assert ident
os.umask(0o077);args.new_output.mkdir();out=args.new_output.resolve();token=secrets.token_hex(8)
here=Path(__file__).resolve().parent;source=here.parent.parent/'phone-tools/river-video-plane-import.m';header=source.with_name('river-video-plane-pattern.h');binary=out/'river-video-plane-import'
command=['xcrun','--sdk','iphoneos','clang','-arch','arm64','-mios-version-min=16.0','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fobjc-arc','-fno-omit-frame-pointer',f'-DRIVER_PLANE_TOKEN="{token}"',f'-DRIVER_PLANE_RENDERER_UUID="{ident}"','-framework','Foundation','-framework','CoreVideo','-framework','IOSurface','-framework','OpenGLES',str(source),'-o',str(binary)]
if candidate:command[4:4]=[f'-DRIVER_PLANE_RENDERER_PATH="{renderer_path}"',f'-DRIVER_PLANE_RENDERER_SHA="{sha(args.preserved_renderer)}"',f'-DRIVER_PLANE_RENDERER_BYTES={args.preserved_renderer.stat().st_size}']
subprocess.run(command,check=True);binary.chmod(0o700)
subprocess.run(['codesign','-s','-','-f',str(binary)],check=True);subprocess.run(['codesign','--verify','--strict',str(binary)],check=True)
m={'token':token,'path':str(binary),'sha256':sha(binary),'bytes':binary.stat().st_size,'source_sha256':sha(source),'pattern_header_sha256':sha(header),'headers_sha256':{name:sha(source.with_name(name)) for name in ['river-video-plane-pattern.h','river-video-plane-geometry.h','river-video-plane-json.h']},'renderer_path':renderer_path,'renderer_sha256':sha(args.preserved_renderer),'renderer_uuid':ident,'deadline_seconds':12,'json_output_max_bytes':32768,'exit_codes':{'0':'offscreen component tests passed','20':'both NV12 mappings rejected with passing RGBA/BGRA controls','21':'indeterminate identity/control/geometry/component/error','124':'deadline; indeterminate'},'device_executed':False,'isolated_candidate':bool(candidate)}
(out/'manifest.json').write_text(json.dumps(m,indent=2));print(json.dumps(m,indent=2))
