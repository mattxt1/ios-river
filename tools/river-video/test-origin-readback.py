#!/usr/bin/env python3
"""Use real files to verify time-window/exception-only transfer boundaries."""
from pathlib import Path
import argparse,json,subprocess,tempfile,os,time
p=argparse.ArgumentParser();p.add_argument('host_probe',type=Path);p.add_argument('scratch',type=Path);args=p.parse_args();args.scratch.mkdir(parents=True,exist_ok=True)
probe=str(args.host_probe.resolve())
def run(*arguments):return subprocess.run([probe,*map(str,arguments)],capture_output=True,text=True,timeout=7)
with tempfile.TemporaryDirectory(prefix='origin-readback-',dir=args.scratch) as tmp:
 path=Path(tmp)/'river-mediaserverd-origin-1234567890abcdef.log'
 path.write_text('PRIVATE_STARTUP_SENTINEL\n')
 before=json.loads(run('meta',path).stdout)
 with path.open('a') as f:
  f.write('UNRELATED_TEST_WINDOW_SENTINEL\n')
  f.write("*** Terminating app due to uncaught exception 'Fixture', reason: 'synthetic origin'\n*** First throw call stack:\n(\n")
  for i in range(40):f.write(f'  {i} CoreFoundation 0x12345678 synthetic_symbol + 12\n')
  f.write(')\nlibc++abi: terminating due to uncaught exception of type NSException\n')
 after=json.loads(run('meta',path).stdout)
 with path.open('a') as f:f.write("AFTER_WINDOW_SENTINEL\n*** Terminating app due to uncaught exception 'DoNotCollect'\n")
 result=run('window',path,before['size'],after['size'],before['device'],before['inode'],before['sha256'])
 assert result.returncode==0 and 'synthetic origin' in result.stdout
 assert all(word not in result.stdout for word in ['PRIVATE_STARTUP','UNRELATED_TEST_WINDOW','AFTER_WINDOW','DoNotCollect'])
 assert result.stdout.count('origin_frame:')==16 and len(result.stdout)<40*1024
 # Compact iOS first-throw arrays transfer addresses only, at most16.
 compact=Path(tmp)/'river-mediaserverd-origin-9999999999999999.log';compact.write_text('START_PRIVATE\n')
 cb=json.loads(run('meta',compact).stdout)
 with compact.open('a') as f:f.write('*** First throw call stack:\n('+ ' '.join('0x1234%04x'%i for i in range(30))+')\nUNRELATED_COMPACT_SECRET\n')
 ca=json.loads(run('meta',compact).stdout)
 cr=run('window',compact,cb['size'],ca['size'],cb['device'],cb['inode'],cb['sha256'])
 assert cr.returncode==0 and cr.stdout.count('origin_frame: pc=')==16 and 'UNRELATED_COMPACT_SECRET' not in cr.stdout and 'START_PRIVATE' not in cr.stdout
 only=run('stack-window',path,before['size'],after['size'],before['device'],before['inode'],before['sha256'])
 assert only.returncode==0 and only.stdout.count('origin_frame: pc=')==16 and 'origin:' not in only.stdout and 'synthetic origin' not in only.stdout and 'PRIVATE' not in only.stdout
 # Rewrites/truncation of the original prefix fail closed.
 path.write_text('changed prefix\n')
 assert run('window',path,before['size'],after['size'],before['device'],before['inode'],before['sha256']).returncode!=0
 other=Path(tmp)/'other';other.write_text('private');link=Path(tmp)/'river-mediaserverd-origin-fedcba0987654321.log';link.symlink_to(other)
 assert run('meta',link).returncode!=0
 path.write_bytes(b'x'*(1024*1024+1));assert run('meta',path).returncode!=0
 path.write_bytes(b'')
 b=json.loads(run('meta',path).stdout)
 path.write_bytes(b'UNRELATED_LARGE_SENTINEL\n'+b'x'*(200*1024)+b'\nASSERTION FAILURE synthetic only\n')
 a=json.loads(run('meta',path).stdout)
 result=run('window',path,0,a['size'],b['device'],b['inode'],b['sha256'])
 assert result.returncode==0 and 'ASSERTION FAILURE synthetic only' in result.stdout and 'UNRELATED_LARGE_SENTINEL' not in result.stdout
 assert 'scanned_bytes=131072' in result.stdout
 # A regular-file check cannot precede open; the independent alarm must still bound a blocked open.
 fifo=Path(tmp)/'river-mediaserverd-origin-0000000000000000.log';os.mkfifo(fifo)
 start=time.monotonic();blocked=run('meta',fifo);elapsed=time.monotonic()-start
 assert blocked.returncode==124 and 4.5<=elapsed<=6.5
print('Passed exact-window exception-only transfer, startup/unrelated/post-window exclusion,16-frame cap,128KiB scan cap, truncation/symlink/oversize rejection.')
