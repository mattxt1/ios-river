#!/usr/bin/env python3
from pathlib import Path
import argparse,difflib,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('base_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent;repo=here.parent.parent
root=a.output/'patchcheck';(root/'bsd/dev').mkdir(parents=True);path=root/'bsd/dev/sweet_keys.c';path.write_bytes(a.base_source.read_bytes())
needle='#include "river_venus_rpm_native.h"\n';added_base=False
if needle not in path.read_text():
 subprocess.run(['git','apply',str(repo/'xnu/candidates/river-venus-rpm-native.patch')],cwd=root,check=True);added_base=True
old=path.read_text();assert old.count(needle)==1;new=old.replace(needle,needle+'#include "river_venus_fabric_observer.h"\n');header=(here/'river_venus_fabric_observer.h').read_text()
patch=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/bsd/dev/sweet_keys.c',tofile='b/bsd/dev/sweet_keys.c'))+''.join(difflib.unified_diff([],header.splitlines(True),fromfile='/dev/null',tofile='b/bsd/dev/river_venus_fabric_observer.h'))
target=repo/'xnu/candidates/river-venus-fabric-observer.patch';target.write_text(patch)
subprocess.run(['git','apply','--check',str(target)],cwd=root,check=True);subprocess.run(['git','apply',str(target)],cwd=root,check=True)
assert path.read_text()==new and (root/'bsd/dev/river_venus_fabric_observer.h').read_text()==header
(a.output/'report.json').write_text(json.dumps({'passed':True,'input_source':str(a.base_source.resolve()),'input_sha256':hashlib.sha256(a.base_source.read_bytes()).hexdigest(),'fixture_added_existing_RPM_adapter':added_base,'post_RPM_source_sha256':hashlib.sha256(old.encode()).hexdigest(),'patch':str(target),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'delta':'one include/private observer header; no controller trigger','readback_only_node':'debug.river_venus_fabric_observer','bootargs_changed':False,'hardware_access':False,'full_native_build':False},indent=2)+'\n');print('Fixed fabric observer patch application/byte identity PASS')
