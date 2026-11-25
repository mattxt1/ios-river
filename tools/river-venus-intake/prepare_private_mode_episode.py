#!/usr/bin/env python3
"""Package two inactive headers and test patch application in a tiny fixture."""
import hashlib,json,pathlib,subprocess,sys
here=pathlib.Path(__file__).resolve().parent;out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False)
headers=[here/'vidc_noc_provider.h',here/'river_venus_private_mode_episode.h']
patch=here.parents[1]/'xnu/candidates/river-venus-private-mode-episode.patch'
parts=[]
for header in headers:
 lines=header.read_text().splitlines();name=header.name
 parts.append(f'diff --git a/bsd/dev/{name} b/bsd/dev/{name}\nnew file mode 100644\n--- /dev/null\n+++ b/bsd/dev/{name}\n@@ -0,0 +1,{len(lines)} @@\n'+'\n'.join('+'+x for x in lines)+'\n')
patch.write_text(''.join(parts));fixture=out/'fixture';fixture.mkdir()
subprocess.run(['git','apply','--no-index','--check',str(patch)],cwd=fixture,check=True)
subprocess.run(['git','apply','--no-index',str(patch)],cwd=fixture,check=True)
for h in headers:assert (fixture/'bsd/dev'/h.name).read_bytes()==h.read_bytes()
r={'passed':True,'patch':str(patch),'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'header_sha256':{h.name:hashlib.sha256(h.read_bytes()).hexdigest() for h in headers},'delta':'two inactive headers; no include, trigger or ownership binder','native_tree_changed':False,'hardware_access':False,'bootargs_changed':False}
(out/'report.json').write_text(json.dumps(r,indent=2)+'\n');print('Two-header inactive patch application + exact bytes PASS')
