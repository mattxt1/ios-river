#!/usr/bin/env python3
"""Compile the actual candidate adapter bodies under ASan/UBSan with boundary mocks."""
from pathlib import Path
import argparse,hashlib,re,subprocess,tempfile
p=argparse.ArgumentParser();p.add_argument('candidate_mesa',type=Path);args=p.parse_args()
repo=Path(__file__).resolve().parent.parent;path='src/gallium/drivers/freedreno/sweetgl/eagl.c'
source=(args.candidate_mesa/path).read_text();header=args.candidate_mesa/Path(path).with_name('river_nv12_plane_copy.h')
assert header.read_bytes()==(repo/'mesa/candidates/river-nv12-plane-copy.h').read_bytes()
def function(name,prefix='static bool'):
    start=source.index(prefix+'\n'+name+'(');end=source.index('\n}\n',start)+3
    return source[start:end]+'\n'
struct=source[source.index('struct copied {'):source.index('static struct copied copies[')]
actual='#include "river_nv12_plane_copy.h"\n'+struct+'static struct copied copies[TEXSZ_MAX];\n'
for name,prefix in [('copy_forget','static void'),('sgl_DeleteTextures','void'),('copy_nv12_plane','static bool'),
                    ('copy_surface','static bool'),('copy_refresh','static void'),('bind_surface','static bool')]:
    actual+=function(name,prefix)
# Confirm the packed implementation differs from the pinned baseline only by
# the new cache-kind flag, and bind_surface only by the early NV12 dispatch.
base_patch=(repo/'mesa/candidates/river-0339-full.patch').read_text()
section=re.search(r'(?ms)^diff --git a/'+re.escape(path)+r' b/[^\n]+\n(.*?)(?=^diff --git |\Z)',base_patch)[1]
baseline='\n'.join(x[1:] for x in section.splitlines() if x.startswith('+') and not x.startswith('+++'))+'\n'
with tempfile.TemporaryDirectory(prefix='nv12-renderer-test-',dir=repo.parents[1]) as folder:
    root=Path(folder);(root/'candidate-functions.h').write_text(actual)
    (root/'river_nv12_plane_copy.h').write_bytes(header.read_bytes())
    baseline_file=root/path;baseline_file.parent.mkdir(parents=True);baseline_file.write_text(baseline)
    subprocess.run(['patch','--batch','--silent','--fuzz=0','-p1','-d',str(root)],input=(repo/'mesa/candidates/river-0340-profile-report.patch').read_bytes(),check=True)
    baseline=baseline_file.read_text();assert hashlib.sha256(baseline.encode()).hexdigest()=='0720209c17788dc30ee4659f499af22a0529030cda571945eeda893f4a4a362a'
    def base_function(name):
        start=baseline.index('static bool\n'+name+'(');return baseline[start:baseline.index('\n}\n',start)+3]+'\n'
    assert function('copy_surface').replace('\t\tc->nv12 = false;\n','')==base_function('copy_surface')
    dispatch='''\tif (fourcc == 0x34323076 || fourcc == 0x34323066) {
\t\treturn strcmp(why, "texImageIOSurface") == 0 &&
\t\t    copy_nv12_plane(s, target, format, type, plane, false);
\t}
'''
    assert function('bind_surface').replace(dispatch,'')==base_function('bind_surface')
    subprocess.run(['xcrun','clang','-std=c11','-O1','-Wall','-Wextra','-Werror',
        '-Wno-unused-function','-Wno-unused-variable','-Wno-unused-but-set-variable','-Wno-unused-parameter','-fsanitize=address,undefined',
        '-I',str(root),str(repo/'tools/river-video/nv12-copy-host.c'),'-o',str(root/'test')],check=True)
    subprocess.run([str(root/'test')],check=True)
print('Tested candidate source SHA256',hashlib.sha256((args.candidate_mesa/path).read_bytes()).hexdigest())
