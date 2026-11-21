#!/usr/bin/env python3
"""Guard checks only. Synthetic metadata never authorizes a device operation."""
from pathlib import Path
import copy,hashlib,importlib.util,tempfile,sys
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('guard',here/'shared-player-handoff.py');guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)
scratch=Path(sys.argv[1]);scratch.mkdir(parents=True,exist_ok=True)
with tempfile.TemporaryDirectory(prefix='handoff-guard-',dir=scratch) as tmp:
 p=Path(tmp)/'capture.log';p.write_text('# oslog active CT=10\n# oslog deadline CT=420\n')
 pin={'approved_reduced_overhead':True,'image_sha256':'1'*64,'manifest_sha256':'2'*64,'launchd_sha256':'3'*64,'helper_sha256':'4'*64,'base_image_sha256':guard.BASE_IMAGE,'profile_label':'synthetic-test-only'}
 boot={'accepted':True,'image_sha256':pin['image_sha256'],'started':1000.,'acceptedAt':1001.}
 capture={'image_sha256':pin['image_sha256'],'helper_sha256':pin['helper_sha256'],'exit_status':0,'complete':True,'cleanup_verified':True,'boot_seconds':1005,'capture_file':str(p),'capture_sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
 assert guard.verify_handoff(pin,boot,capture)['boot_seconds']==1005
 def rejected(f):
  try:f()
  except ValueError:return
  raise AssertionError('Unsafe handoff accepted')
 bad=copy.deepcopy(pin);bad['image_sha256']=guard.REJECTED_IMAGE;rejected(lambda:guard.approved_profile(bad))
 bad=copy.deepcopy(pin);bad['approved_reduced_overhead']=False;rejected(lambda:guard.approved_profile(bad))
 for key,value in [('exit_status',1),('exit_status',False),('cleanup_verified',False),('complete',False),('boot_seconds',2000),('image_sha256','5'*64),('helper_sha256','6'*64),('capture_sha256','7'*64)]:
  bad=copy.deepcopy(capture);bad[key]=value;rejected(lambda:guard.verify_handoff(pin,boot,bad))
 bad=copy.deepcopy(boot);bad['accepted']=False;rejected(lambda:guard.verify_handoff(pin,bad,capture))
 p.write_text('# oslog active CT=10\n# oslog ended reason=cpu-budget CT=20\n# oslog deadline CT=420\n');bad=copy.deepcopy(capture);bad['capture_sha256']=hashlib.sha256(p.read_bytes()).hexdigest();rejected(lambda:guard.verify_handoff(pin,boot,bad))
 identity={'boot_arguments':'a=1 rwt=1'}
 assert guard.verify_runtime(pin,'a=1 rwt=1',identity,'3'*64,'4'*64,'')
 rejected(lambda:guard.verify_runtime(pin,'a=1 rwt=1',identity,'3'*64,'4'*64,'123 river-wallpaper-log'))
 rejected(lambda:guard.verify_runtime(pin,'a=1',identity,'3'*64,'4'*64,''))
 rejected(lambda:guard.verify_runtime(pin,'a=1 rwt=1',identity,'8'*64,'4'*64,''))
print('Rejected old/unarmed image, failed/abnormal capture, wrong boot/hash, active logger and altered runtime identity; valid synthetic handoff passed.')
