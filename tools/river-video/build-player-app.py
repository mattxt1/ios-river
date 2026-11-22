#!/usr/bin/env python3
"""Build a separate normal AVPlayerLayer app without modifying the software demo."""
from pathlib import Path
import argparse,hashlib,json,os,plistlib,secrets,subprocess,tarfile
p=argparse.ArgumentParser();p.add_argument('original_mp4',type=Path);p.add_argument('new_output',type=Path);args=p.parse_args()
sha=lambda b:hashlib.sha256(b).hexdigest()
clip=args.original_mp4.read_bytes();assert sha(clip)=='7e86aba09a5b7574be53d0bce14f99d166b3e5f3747564bc6d54adbb0c442fb1'
os.umask(0o077);args.new_output.mkdir();out=args.new_output.resolve();bundle=out/'RiverPlayer.app';bundle.mkdir();token=secrets.token_hex(8)
here=Path(__file__).resolve().parent;source=here.parent.parent/'phone-tools/river-player-app'
common=['xcrun','--sdk','iphoneos','clang','-arch','arm64','-mios-version-min=16.0','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-fobjc-arc','-fno-omit-frame-pointer',f'-DRIVER_PLAYER_TOKEN="{token}"']
subprocess.run(common+['-framework','UIKit','-framework','AVFoundation','-framework','QuartzCore','-framework','CoreMedia','-framework','Foundation',str(source/'App.m'),'-o',str(bundle/'RiverPlayer')],check=True)
subprocess.run(common+['-framework','Foundation',str(source/'Control.m'),'-o',str(out/'river-player-control')],check=True)
(bundle/'clip.mp4').write_bytes(clip)
info={'CFBundleIdentifier':'org.codex.river.player','CFBundleExecutable':'RiverPlayer','CFBundleName':'River Player','CFBundlePackageType':'APPL','CFBundleVersion':'1','CFBundleShortVersionString':'1.0','MinimumOSVersion':'16.0','UIDeviceFamily':[1],'UILaunchScreen':{},'UISupportedInterfaceOrientations':['UIInterfaceOrientationPortrait'],'UIRequiresFullScreen':True,'RiverPlaybackToken':token}
(bundle/'Info.plist').write_bytes(plistlib.dumps(info,fmt=plistlib.FMT_XML))
for target in [bundle,out/'river-player-control']:
 subprocess.run(['codesign','-s','-','-f',str(target)],check=True);subprocess.run(['codesign','--verify','--strict',str(target)],check=True)
# appinstall preserves modes and creates root-owned files; mobile must traverse/read them.
for path in [bundle,*bundle.rglob('*')]:
 path.chmod(0o755 if path.is_dir() or path.name=='RiverPlayer' else 0o644)
(out/'river-player-control').chmod(0o755)
subprocess.run(['codesign','--verify','--strict',str(bundle)],check=True)
with tarfile.open(out/'RiverPlayer.tar','w') as archive:archive.add(bundle,arcname=bundle.name,recursive=True)
with tarfile.open(out/'RiverPlayer.tar') as archive:
 for member in archive.getmembers():
  assert member.mode==(0o755 if member.isdir() or member.name=='RiverPlayer.app/RiverPlayer' else 0o644)
metadata=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=codec_name,codec_tag_string,profile,level,width,height,pix_fmt,r_frame_rate,nb_frames','-of','json',str(args.original_mp4)]))
manifest={'backend':'normal AVPlayer/AVPlayerLayer','custom_decoder':False,'token':token,'app_bundle':str(bundle),'archive_sha256':sha((out/'RiverPlayer.tar').read_bytes()),'executable_sha256':sha((bundle/'RiverPlayer').read_bytes()),'control_sha256':sha((out/'river-player-control').read_bytes()),'clip_sha256':sha(clip),'codec_evidence':metadata,'paths':{ext:f'/private/var/tmp/RiverPlayer-{token}.{ext}' for ext in ['ready','go','log']},'startup_seconds':25,'playback_seconds':15,'app_hard_seconds':60}
(out/'manifest.json').write_text(json.dumps(manifest,indent=2))
print(json.dumps(manifest,indent=2))
