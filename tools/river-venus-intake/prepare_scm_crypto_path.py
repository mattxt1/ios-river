#!/usr/bin/env python3
"""Package/check inactive fixed crypto qualifier; never edits a native tree."""
import hashlib,json,pathlib,subprocess,sys
here=pathlib.Path(__file__).resolve().parent;out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False)
headers=[here/'scm_crypto_path.h',here/'river_scm_crypto_path_xnu.h'];patch=here.parents[1]/'xnu/candidates/river-scm-crypto-path-qualifier.patch';parts=[]
for h in headers:
 lines=h.read_text().splitlines();parts.append(f'diff --git a/bsd/dev/{h.name} b/bsd/dev/{h.name}\nnew file mode 100644\n--- /dev/null\n+++ b/bsd/dev/{h.name}\n@@ -0,0 +1,{len(lines)} @@\n'+'\n'.join('+'+x for x in lines)+'\n')
patch.write_text(''.join(parts));fixture=out/'fixture';fixture.mkdir()
for args in [['--check'],[]]:subprocess.run(['git','apply','--no-index',*args,str(patch)],cwd=fixture,check=True)
for h in headers:assert (fixture/'bsd/dev'/h.name).read_bytes()==h.read_bytes()
(out/'report.json').write_text(json.dumps({'passed':True,'patch':str(patch),'patch_sha256':hashlib.sha256(patch.read_bytes()).hexdigest(),'delta':'two inactive headers; no include/trigger/sysctl/writes','native_tree_changed':False,'hardware_access':False},indent=2)+'\n');print('Inactive qualifier patch application/exact bytes PASS')
