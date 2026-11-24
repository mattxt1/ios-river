#!/usr/bin/env python3
from pathlib import Path
import argparse,difflib,hashlib,json,subprocess
p=argparse.ArgumentParser();p.add_argument('base_source',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False);here=Path(__file__).resolve().parent;repo=here.parent.parent
old=a.base_source.read_text();needle='static void\nri_wr(vm_offset_t base, unsigned off, uint32_t v)';assert old.count(needle)==1
new=old.replace(needle,'#include "river_venus_prereq_observe.h"\n\n'+needle)
header=(here/'river_venus_prereq_observe.h').read_text()
patch=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='a/bsd/dev/sweet_keys.c',tofile='b/bsd/dev/sweet_keys.c'))
patch+=''.join(difflib.unified_diff([],header.splitlines(True),fromfile='/dev/null',tofile='b/bsd/dev/river_venus_prereq_observe.h'))
target=repo/'xnu/candidates/river-venus-prereq-observe.patch';target.write_text(patch)
root=a.output/'patchcheck';(root/'bsd/dev').mkdir(parents=True);(root/'bsd/dev/sweet_keys.c').write_text(old)
for args in [['--check'],[]]:subprocess.run(['git','apply',*args,str(target.resolve())],cwd=root,check=True)
assert (root/'bsd/dev/sweet_keys.c').read_text()==new
assert (root/'bsd/dev/river_venus_prereq_observe.h').read_text()==header
(a.output/'report.json').write_text(json.dumps({'passed':True,'base_source':str(a.base_source.resolve()),'base_sha256':hashlib.sha256(old.encode()).hexdigest(),'patch':str(target.resolve()),'patch_sha256':hashlib.sha256(patch.encode()).hexdigest(),'delta':'one include after ri_rd plus one new private header','bootargs_changed':False,'native_build':False,'hardware_access':False},indent=2)+'\n');print('Isolated patch check/application and byte-exact header PASS')
