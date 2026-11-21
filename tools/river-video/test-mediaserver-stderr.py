#!/usr/bin/env python3
"""Verify exact job isolation and capture real default exception stderr on host."""
from pathlib import Path
import argparse,copy,importlib.util,os,plistlib,signal,subprocess,sys
p=argparse.ArgumentParser();p.add_argument('original',type=Path);p.add_argument('output',type=Path);args=p.parse_args();args.output.mkdir()
here=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('patch',here/'prepare-mediaserver-stderr.py');patch=importlib.util.module_from_spec(spec);spec.loader.exec_module(patch)
original=args.original.read_bytes();changed,m=patch.prepare(original,'1234567890abcdef')
sys.path.insert(0,str(here.parent))
rspec=importlib.util.spec_from_file_location('repacker',here.parent/'river-repack-audio-diagnostics.py');repacker=importlib.util.module_from_spec(rspec);rspec.loader.exec_module(repacker)
assert repacker.validate_mediaserver_stderr(original,changed)==m['stderr_path']
for alter in ['program','path']:
    bad=plistlib.loads(changed)
    if alter=='program':bad['LaunchDaemons'][patch.JOB]['ProgramArguments']=['/wrong/program']
    else:bad['LaunchDaemons'][patch.JOB]['StandardErrorPath']='/tmp/wrong.log'
    try:repacker.validate_mediaserver_stderr(original,plistlib.dumps(bad))
    except ValueError:pass
    else:raise AssertionError('Repacker accepted unrelated change')
a,b=plistlib.loads(original),plistlib.loads(changed)
assert b['LaunchDaemons'][patch.JOB].pop('StandardErrorPath')==m['stderr_path'] and a==b
for bad in [original+b'x',plistlib.dumps({'LaunchDaemons':{}})]:
 try:patch.prepare(bad,'1234567890abcdef')
 except ValueError:pass
 else:raise AssertionError('Changed base accepted')
try:patch.prepare(original,'../invalid')
except ValueError:pass
else:raise AssertionError('Invalid log path token accepted')
fixture=args.output/'uncaught-stderr-fixture'
subprocess.run(['clang','-fobjc-arc','-framework','Foundation',str(here/'tests/uncaught-stderr.m'),'-o',str(fixture)],check=True)
env=dict(os.environ);env.pop('DYLD_INSERT_LIBRARIES',None)
with (args.output/'stderr.txt').open('xb') as f:
 result=subprocess.run([str(fixture.resolve())],env=env,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=f,timeout=5)
text=(args.output/'stderr.txt').read_text()
assert result.returncode==-signal.SIGABRT and 'RiverOriginFixture' in text and 'synthetic original exception reason' in text and 'First throw call stack' in text
assert 'uncaught exception of type NSException' in text
print('Exact-base job isolation and changed-base rejection passed; unmodified host exception runtime emitted name/reason/first-throw stack to stderr before SIGABRT.')
