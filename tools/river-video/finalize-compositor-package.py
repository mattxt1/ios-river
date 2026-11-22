#!/usr/bin/env python3
"""Verify exact offline compositor integration and write a new pinned handoff."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,subprocess,tarfile
p=argparse.ArgumentParser();p.add_argument('work',type=Path);a=p.parse_args();w=a.work.resolve();repo=w/'ios-river';folder=w/'renderer-nv12-v1/onscreen-v1';sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
image=json.loads((folder/'manifest.json').read_text());app=json.loads((folder/'player/manifest.json').read_text());rx=json.loads((w/'renderer-nv12-v1/receiver-v1/manifest.json').read_text());candidate=json.loads((w/'renderer-nv12-v1/artifacts/manifest.json').read_text());report=json.loads((folder/'host-tests/report.json').read_text())
spec=importlib.util.spec_from_file_location('image_builder',Path(__file__).with_name('prepare-compositor-image.py'));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
expected,_=module.prepare(Path(image['rollback_image']).read_bytes());assert expected==Path(image['image']).read_bytes()
assert image['image_sha256']=='42460cf432017f35ae92472feeca56073b96c3d4e586159dcd151af87d4c8489' and sha(image['image'])==image['image_sha256']
assert report['actual_image_exact_delta'] and report['phase_order_replay_panel_expiry_identity_gates_passed'] and len(report['access_cases'])==6 and report['actual_UUID_parser_cases']==5 and not report['device_access']
phase_reports=[]
for name,fault in [('phase-tests','none'),('phase-corrupt','corrupt-receive'),('phase-loaded-failure','loaded-identity')]:
 path=folder/name/'report.json';phase=json.loads(path.read_text());assert phase['fault']==fault and not phase['device_access'] and all(x['passed'] for x in phase['phases'])
 assert phase['guard_sha256']==sha(repo/'tools/river-video/compositor-slot.py') and phase['test_sha256']==sha(repo/'tools/river-video/test-compositor-phases.py')
 phase_reports.append(path)

assert sha(candidate['path'])==image['renderer_sha256']=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
assert sha(w/'native-app-final/RiverVideo.tar')=='55b0e4119d5da702831804b94f07c167ff688e8e148d68bb0f89721b7144d1e5'
assert sha(folder/'player/RiverPlayer.tar')==app['archive_sha256'] and sha(folder/'player/RiverPlayer.app/RiverPlayer')==app['executable_sha256'] and sha(folder/'player/river-player-control')==app['control_sha256']
with tarfile.open(folder/'player/RiverPlayer.tar') as archive:
 for member in archive.getmembers():assert member.name.startswith('RiverPlayer.app') and not member.issym() and not member.islnk() and '..' not in member.name.split('/')
signed=[folder/'river-video-candidate-access',folder/'river-video-compositor-identity',folder/'player/RiverPlayer.app',folder/'player/river-player-control',Path(candidate['path']),Path(candidate['rollback_path']),Path(rx['path'])]
for binary in signed:subprocess.run(['codesign','--verify','--strict',str(binary)],check=True)
source_names=['compositor-slot.py','prepare-compositor-image.py','finalize-compositor-package.py','test-compositor-integration.py','test-compositor-phases.py','build-player-app.py','capture-player-ready.py','test-capture-player-ready.py']
files=[*phase_reports,folder/'manifest.json',folder/'host-tests/report.json',Path(image['image']),Path(image['rollback_image']),folder/'river-video-candidate-access',folder/'river-video-compositor-identity',folder/'player/RiverPlayer.tar',folder/'player/river-player-control',folder/'player/manifest.json',*list((folder/'player/RiverPlayer.app').rglob('*')),Path(candidate['path']),Path(candidate['rollback_path']),Path(rx['path']),Path(rx['compressed_path']),w/'renderer-nv12-v1/receiver-v1/manifest.json',w/'native-app-final/RiverVideo.tar',w/'river-video-sampler',w/'river-video-display-contract',w/'river-video-baseline-0358',*[repo/'tools/river-video'/name for name in source_names],repo/'phone-tools/river-video-candidate-access.c',repo/'phone-tools/river-video-compositor-identity.c',repo/'phone-tools/pstack-ents.plist',*[repo/'phone-tools/river-player-app'/name for name in ['App.m','Control.m','State.h']]]
files=[path for path in files if path.is_file()]
m={'files':{str(path):{'sha256':sha(path),'bytes':path.stat().st_size} for path in files},'signed_paths':[str(path) for path in signed],'guard_sha256':sha(repo/'tools/river-video/compositor-slot.py'),'scope':'Temporary boot selects candidate in backboardd for all CoreAnimation composition, not app-only','candidate_image_sha256':image['image_sha256'],'rollback_image_sha256':image['rollback_sha256'],'app_token':app['token'],'panel_corroboration_required':True,'CPU_sampler_not_visibility_proof':True,'reservation_retained_until_original0370_loaded_identity_and_cleanup':True,'device_access':False,'device_qualification_pending':True}
with (folder/'ready-manifest.json').open('x') as f:json.dump(m,f,indent=2)
print('Candidate image',image['image_sha256']);print('Access helper',sha(folder/'river-video-candidate-access'));print('Loaded-identity helper',sha(folder/'river-video-compositor-identity'));print('Ready manifest',sha(folder/'ready-manifest.json'))
