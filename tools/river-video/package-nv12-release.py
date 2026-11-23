#!/usr/bin/env python3
"""Offline source/artifact handoff. Does not deploy or generate a persistent image."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('output',type=Path);a=p.parse_args();w=a.work.resolve();out=a.output.resolve();repo=Path(__file__).resolve().parents[2];root=w/'renderer-nv12-v1';src=root/'mesa';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();baseline=json.loads((root/'baseline-inputs.json').read_text());artifact=json.loads((root/'artifacts/manifest.json').read_text());closed=json.loads((root/'onscreen-v2/continuation-v1/closed-report.json').read_text());runner=json.loads((root/'runner-v2-host-final/report.json').read_text())
assert closed['cleanup_complete'] and closed['reservation_released'] and runner['passed'] and not runner['device_access']
assert runner['source_sha256']==sha(repo/'tools/river-video/capture-player-ready-v2.py') and runner['test_sha256']==sha(repo/'tools/river-video/test-capture-player-ready-v2.py')
eagl='src/gallium/drivers/freedreno/sweetgl/eagl.c';header=str(Path(eagl).with_name('river_nv12_plane_copy.h'));patch=repo/'mesa/candidates/river-video-nv12-v1.patch'
assert sha(patch)==artifact['patch_sha256'] and sha(src/eagl)==artifact['candidate_eagl_sha256'] and sha(src/header)==artifact['candidate_header_sha256']
for name,digest in baseline['preserved_files'].items():assert sha(src/name)==(artifact['candidate_eagl_sha256'] if name==eagl else digest),name
# Reverse to exact p0340 and reapply with no fuzz, proving handoff patch equivalence.
with tempfile.TemporaryDirectory(prefix='release-patch-',dir=w) as tmp:
 temp=Path(tmp)
 for name in [eagl,header]:
  target=temp/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src/name,target)
 subprocess.run(['patch','--batch','--silent','--fuzz=0','-R','-p1','-d',str(temp)],input=patch.read_bytes(),check=True)
 assert sha(temp/eagl)==artifact['baseline_source_sha256'] and not (temp/header).exists()
 subprocess.run(['patch','--batch','--silent','--fuzz=0','-p1','-d',str(temp)],input=patch.read_bytes(),check=True)
 assert sha(temp/eagl)==sha(src/eagl) and sha(temp/header)==sha(src/header)
assert not out.exists();out.mkdir(parents=True)
def copy(source,name):
 target=out/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,target)
for name in [*baseline['preserved_files'],header]:copy(src/name,'source-overlay/'+name)
for name in ['river-0339-full.patch','river-0340-profile-report.patch','river-video-nv12-v1.patch']:copy(repo/'mesa/candidates'/name,'patches/'+name)
copy(src/'docs/license.rst','source-overlay/docs/license.rst');copy(repo/'mesa/ios-arm64.cross','build/ios-arm64.cross');copy(root/'build/meson-info/intro-buildoptions.json','build/intro-buildoptions.json')
for source,name,digest in [(Path(artifact['path']),'artifacts/sweetgl-video-nv12-v1.dylib',artifact['sha256']),(Path(artifact['rollback_path']),'artifacts/sweetgl-p0340-original.dylib',artifact['rollback_sha256']),(w/'river-video-alignment-0370.img','artifacts/original0370.img','6654635aedfcee57fb0251ff41c03554c0e622d805dd5fc7fba8fae54725d787'),(root/'onscreen-v1/river-video-nv12-compositor.img','artifacts/temporary-candidate.img','42460cf432017f35ae92472feeca56073b96c3d4e586159dcd151af87d4c8489')]:
 assert sha(source)==digest;subprocess.run(['codesign','--verify','--strict',str(source)],check=True) if source.suffix=='.dylib' else None;copy(source,name)
for name in ['capture-player-ready-v2.py','test-capture-player-ready-v2.py','run-bounded-probe.py','package-nv12-release.py']:copy(repo/'tools/river-video'/name,'runner/'+name)
for source,name in [(root/'runner-v2-host-final/report.json','evidence/runner-v2-host.json'),(root/'baseline-inputs.json','evidence/baseline-inputs.json'),(root/'artifacts/manifest.json','evidence/original-candidate-build-manifest.json'),(root/'onscreen-v2/continuation-v1/closed-report.json','evidence/closed-report.json'),(root/'onscreen-v2/continuation-v1/video-observation-and-runner-issue.json','evidence/video-observation-and-runner-issue.json')]:copy(source,name)
copy(root/'onscreen-v2/continuation-v1/evidence-20261123T040200543456Z/app-log.txt','evidence/saved-river-app-log.txt')
copy(repo/'mesa/candidates/river-video-release-handoff.md','README.md')
m={'schema':1,'device_access':False,'deployment_authorized':False,'persistent_image_built':False,'mesa_base_commit':baseline['mesa_base_commit'],'patch_order':['river-0339-full.patch','river-0340-profile-report.patch','river-video-nv12-v1.patch'],'source_overlay_files':len(baseline['preserved_files'])+1,'patch_reverse_and_forward_exact':True,'renderer':artifact,'renderer_manifest_is_build_time_historical':True,'observed_visible_local_h264':True,'complete_three_pass_session_verified':False,'hardware_decode_verified':False,'safari_verified':False,'restored_original0370':True,'reservation_released':True,'temporary_candidate_requires_prestage':True,'runner_host_cases':len(runner['cases']),'files':{str(path.relative_to(out)):{'sha256':sha(path),'bytes':path.stat().st_size} for path in sorted(out.rglob('*')) if path.is_file()}}
(out/'manifest.json').write_text(json.dumps(m,indent=2));print(out/'manifest.json');print('sha256',sha(out/'manifest.json'))
