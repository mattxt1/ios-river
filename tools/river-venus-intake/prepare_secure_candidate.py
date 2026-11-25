#!/usr/bin/env python3
from pathlib import Path
import argparse,difflib,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('base_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent;repo=here.parent.parent
old=a.base_source.read_text();needle='#include "river_adsp_probe.h"\n';assert old.count(needle)==1
new=old.replace(needle,needle+'#include "river_venus_secure_native.h"\n')
patch=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/bsd/dev/sweet_keys.c',tofile='b/bsd/dev/sweet_keys.c'))
names=['smmu_secure_lifecycle.h','floor_borrow.h','river_venus_secure_native.h']
for name in names:patch+=''.join(difflib.unified_diff([], (here/name).read_text().splitlines(True),fromfile='/dev/null',tofile='b/bsd/dev/'+name))
target=repo/'xnu/candidates/river-venus-secure-prerequisites.patch';target.write_text(patch)
root=a.output/'patchcheck';(root/'bsd/dev').mkdir(parents=True);(root/'bsd/dev/sweet_keys.c').write_text(old)
for args in [['--check'],[]]:subprocess.run(['git','apply',*args,str(target.resolve())],cwd=root,check=True)
assert (root/'bsd/dev/sweet_keys.c').read_text()==new
for name in names:assert (root/'bsd/dev'/name).read_bytes()==(here/name).read_bytes()
(a.output/'report.json').write_text(json.dumps({'passed':True,'base_source':str(a.base_source.resolve()),'base_sha256':hashlib.sha256(old.encode()).hexdigest(),'patch':str(target.resolve()),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'delta':'one inactive include after existing ADSP probe plus three private headers','new_entrypoint':False,'bootargs_changed':False,'native_build':False,'hardware_access':False},indent=2)+'\n');print('Dormant secure/floor patch check/application and byte identity PASS')
