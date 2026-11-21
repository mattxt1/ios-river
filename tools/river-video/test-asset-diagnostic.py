#!/usr/bin/env python3
"""Exercise the real host media paths and own-process exception diagnostics."""
from pathlib import Path
import argparse,json,os,re,signal,subprocess,time
p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('mp4',type=Path);p.add_argument('fixture',type=Path);p.add_argument('output',type=Path);args=p.parse_args()
build=args.build.resolve();args.output.mkdir()
base=dict(os.environ);base.pop('DYLD_INSERT_LIBRARIES',None)
traced=dict(base) # Recorder is linked and explicitly installed in this process.
def run(name,command,env):
 with (args.output/(name+'.txt')).open('xb') as f:
  result=subprocess.run(command,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,timeout=40)
 return result.returncode,(args.output/(name+'.txt')).read_text(errors='replace')
results={};logs={}
for mode in ['compressed','vt-bgra','reader-bgra','reader-nv12']:
 rc,text=run(mode,[str(build/'river-video-asset-diagnostic'),str(args.mp4.resolve()),str(args.fixture.resolve()),mode],traced)
 assert rc==0,(mode,rc,text)
 assert 'own_process_exception_trace=armed mechanism=runtime-preprocessor' in text and 'originating_objc_throw' not in text
 assert f'summary mode={mode} inputs=96' in text and 'bad_timing=0' in text and 'reader_status=2' in text
 if mode in ['compressed','vt-bgra']:assert 'matches=96' in text and 'parameter_sets_match=1' in text
 if mode!='compressed':assert 'outputs=96 changing=96 bad=0' in text
 results[mode]=rc;logs[mode]=text
rc,control=run('elementary-default',[str(build/'river-video-elementary'),str(args.fixture.resolve()),'default'],base)
assert rc==0 and 'inputs=96 outputs=96 changing=96 bad=0' in control
hashes=lambda text:re.findall(r'frame=(\d+).*hash=([0-9a-f]+)',text)
assert hashes(control)==hashes(logs['vt-bgra'])==hashes(logs['reader-bgra'])
for mode,expected in [('--selftest-caught',65),('--selftest-dispatch',-signal.SIGABRT)]:
 rc,text=run(mode[2:],[str(build/'river-video-asset-diagnostic'),mode],traced)
 assert rc==expected,(mode,rc,text)
 assert text.count('originating_objc_throw')==1 and 'throw_frame=0' in text
 assert ('exception_kind=caught-own-process' if expected==65 else 'exception_kind=uncaught-own-process') in text
 results[mode]=rc
# Verify the independent signal hard exit even when diagnostic writes cannot drain.
start=time.monotonic()
blocked=subprocess.Popen([str(build/'river-video-asset-diagnostic'),'--selftest-blocked-output'],env=traced,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
try:
 rc=blocked.wait(timeout=26);elapsed=time.monotonic()-start
 assert rc==124 and 20<=elapsed<=25,(rc,elapsed)
 (args.output/'blocked-output-prefix.txt').write_bytes(blocked.stderr.read())
 results['blockedOutputSeconds']=elapsed
finally:
 if blocked.poll() is None:blocked.kill();blocked.wait(timeout=3)
 blocked.stderr.close()
(args.output/'results.json').write_text(json.dumps(results,indent=2))
print('Four real AVAssetReader/VT modes passed, all96 compressed packets matched, and sampled BGRA pixels matched the default elementary control.')
print('Caught and asynchronous exceptions were recorded once with original behavior preserved; blocked diagnostic output stopped at the22s hard deadline.')
