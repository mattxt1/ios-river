#!/usr/bin/env python3
"""Compile actual receiver with ASan/UBSan; test offline with exact signed payload."""
from pathlib import Path
import argparse,gzip,hashlib,json,os,signal,subprocess,tempfile,time
p=argparse.ArgumentParser();p.add_argument('artifact',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=True)
source=Path(__file__).resolve().parents[2]/'phone-tools/river-video-compressed-receiver.c'
data=a.artifact.read_bytes();assert len(data)==20091616 and hashlib.sha256(data).hexdigest()=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
packed=gzip.compress(data,compresslevel=6,mtime=0);assert len(packed)==4370433 and hashlib.sha256(packed).hexdigest()=='f739aa132cceed88eb0e0813987fa47fad0b342276472e842e8952f739a26b18'
binaries={}
for key,flags in [('normal',[]),('deadline',['-DRX_DEADLINE_SECONDS=1']),('wrong-output',['-DRX_OUTPUT_SHA="'+'0'*64+'"'])]:
 binary=a.output/('receiver-'+key)
 subprocess.run(['xcrun','clang','-O1','-g','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations','-DRX_HOST_TEST','-fsanitize=address,undefined',*flags,str(source),'-lz','-o',str(binary)],check=True)
 binaries[key]=binary.resolve()
results=[]
def case(name,payload=packed,variant='normal',fault=None,setup=None,expected=21,remain=False,foreign=False):
 with tempfile.TemporaryDirectory(prefix='case-',dir=a.output) as temp:
  target=Path(temp)/'renderer';side=Path(str(target)+'.rvz')
  if setup:setup(target,side)
  env=dict(os.environ)
  if fault:env['RIVER_RX_FAULT']=fault
  start=time.monotonic();run=subprocess.run([str(binaries[variant]),str(target)],input=payload,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=10)
  assert run.returncode==expected,(name,run.returncode,run.stderr)
  assert not run.stderr,(name,run.stderr)
  if expected==0:
   assert target.read_bytes()==data and target.stat().st_mode&0o777==0o700 and b'receiver_ok' in run.stdout
  elif not foreign:assert not target.exists() and not target.is_symlink(),name
  else:
   assert target.exists() or target.is_symlink()
   if target.is_file():assert target.read_bytes()==b'foreign'
  assert (side.exists() or side.is_symlink())==remain,(name,'temporary ownership')
  results.append({'case':name,'exit':run.returncode,'seconds':time.monotonic()-start,'passed':True})
case('exact-artifact-reconstruction',expected=0)
for count in [0,1,10,16384,len(packed)//2,len(packed)-1]:case('truncated-'+str(count),packed[:count])
corrupt=bytearray(packed);corrupt[4]^=1
case('compressed-hash-mismatch-valid-stream',bytes(corrupt))
case('corrupt-gzip',b'bad'+packed[3:])
case('output-hash-mismatch',variant='wrong-output')
case('trailing-byte',packed+b'x')
case('trailing-member',packed+gzip.compress(b'',mtime=0))
case('compressed-oversize',packed+b'x'*20000)
case('expansion-oversize',gzip.compress(b'\0'*(len(data)+1),mtime=0))
case('write-failure',fault='write')
case('fsync-failure',fault='fsync')
case('cleanup-failure-keeps-owned-temp',packed[:10],fault='cleanup',remain=True)
case('atomic-publication-collision',fault='collision',foreign=True)
case('existing-final',setup=lambda t,s:t.write_bytes(b'foreign'),foreign=True)
case('existing-temp',setup=lambda t,s:s.write_bytes(b'foreign'),remain=True)
case('dangling-final-symlink',setup=lambda t,s:t.symlink_to('missing'),foreign=True)
case('dangling-temp-symlink',setup=lambda t,s:s.symlink_to('missing'),remain=True)
case('deadline-before-publication',variant='deadline',fault='publish-wait',expected=124,remain=True)
for name,interrupt in [('slow-input-deadline',False),('interrupted-input',True)]:
 with tempfile.TemporaryDirectory(prefix='case-',dir=a.output) as temp:
  target=Path(temp)/'renderer';side=Path(str(target)+'.rvz');start=time.monotonic()
  run=subprocess.Popen([str(binaries['deadline']),str(target)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  if interrupt:
   run.stdin.write(packed[:16384]);run.stdin.flush()
   end=time.monotonic()+0.7
   while not side.exists() and time.monotonic()<end:time.sleep(0.005)
   run.send_signal(signal.SIGTERM)
  rc=run.wait(timeout=4);run.stdin.close();out=run.stdout.read();err=run.stderr.read()
  assert rc==(143 if interrupt else 124) and not target.exists() and side.is_file() and not out and not err,(name,rc,err)
  results.append({'case':name,'exit':rc,'seconds':time.monotonic()-start,'passed':True})
  # Explicit host cleanup only after process exit and owned inode identity check.
  st=side.lstat();assert side.lstat().st_ino==st.st_ino;side.unlink();assert not side.exists()
report={'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'artifact_sha256':hashlib.sha256(data).hexdigest(),'compressed_sha256':hashlib.sha256(packed).hexdigest(),'sanitizers':'address,undefined','cases':results,'device_access':False}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print(f'{len(results)} actual receiver cases passed, including signed artifact reconstruction; no device access')
