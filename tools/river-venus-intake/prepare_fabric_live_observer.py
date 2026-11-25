#!/usr/bin/env python3
"""Create/check an isolated header-only candidate; never edits a native tree."""
import hashlib,json,pathlib,subprocess,sys
here=pathlib.Path(__file__).resolve().parent;out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False)
header=here/'river_venus_fabric_live_observer.h';lines=header.read_text().splitlines();patch=here.parents[1]/'xnu/candidates/river-venus-fabric-live-observer.patch'
text='diff --git a/bsd/dev/river_venus_fabric_live_observer.h b/bsd/dev/river_venus_fabric_live_observer.h\nnew file mode 100644\n--- /dev/null\n+++ b/bsd/dev/river_venus_fabric_live_observer.h\n@@ -0,0 +1,'+str(len(lines))+' @@\n'+'\n'.join('+'+x for x in lines)+'\n';patch.write_text(text)
fixture=out/'fixture';fixture.mkdir();subprocess.run(['git','apply','--no-index','--check',str(patch)],cwd=fixture,check=True);subprocess.run(['git','apply','--no-index',str(patch)],cwd=fixture,check=True);assert (fixture/'bsd/dev/river_venus_fabric_live_observer.h').read_bytes()==header.read_bytes()
r={'passed':True,'patch':str(patch),'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'header_sha256':hashlib.sha256(header.read_bytes()).hexdigest(),'delta':'one private header; no include/capture trigger; coordinator integrates after its exact dedicated hold','bootargs_changed':False,'native_source_tree_changed':False,'hardware_access':False};(out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
