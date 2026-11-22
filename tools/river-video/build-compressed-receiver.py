#!/usr/bin/env python3
"""Offline only: use successful host qualification, then build/sign exact receiver."""
from pathlib import Path
import argparse,gzip,hashlib,json,os,subprocess
p=argparse.ArgumentParser();p.add_argument('artifact',type=Path);p.add_argument('host_report',type=Path);p.add_argument('new_output',type=Path);a=p.parse_args();os.umask(0o077)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
repo=Path(__file__).resolve().parents[2];source=repo/'phone-tools/river-video-compressed-receiver.c';guard=Path(__file__).with_name('candidate-nv12-slot.py');test=Path(__file__).with_name('test-compressed-receiver.py')
assert sha(a.artifact)=='68caaa22a8f1aaf10be90a68391f3aea53334ef168e86290c46b0bea435c7715'
report=json.loads(a.host_report.read_text());assert report['source_sha256']==sha(source) and report['artifact_sha256']==sha(a.artifact) and len(report['cases'])>=25 and all(x['passed'] for x in report['cases']) and not report['device_access']
a.new_output.mkdir();out=a.new_output.resolve();packed=out/'sweetgl-video-nv12-v1.dylib.gz';packed.write_bytes(gzip.compress(a.artifact.read_bytes(),compresslevel=6,mtime=0));assert sha(packed)=='f739aa132cceed88eb0e0813987fa47fad0b342276472e842e8952f739a26b18'
binary=out/'river-video-compressed-receiver'
command=['xcrun','--sdk','iphoneos','clang','-arch','arm64','-mios-version-min=16.0','-O2','-Wall','-Wextra','-Werror','-Wno-deprecated-declarations',str(source),'-lz','-o',str(binary)]
subprocess.run(command,check=True);binary.chmod(0o700);subprocess.run(['codesign','-s','-','-f',str(binary)],check=True);subprocess.run(['codesign','--verify','--strict',str(binary)],check=True)
# Test-only environment/fault paths must be compiled out of the device artifact.
assert b'RIVER_RX_FAULT' not in binary.read_bytes()
m={'path':str(binary),'sha256':sha(binary),'bytes':binary.stat().st_size,'source_sha256':sha(source),'guard_sha256':sha(guard),'host_test_source_sha256':sha(test),'host_report_path':str(a.host_report.resolve()),'host_report_sha256':sha(a.host_report),'compressed_path':str(packed),'compressed_sha256':sha(packed),'compressed_bytes':packed.stat().st_size,'output_sha256':sha(a.artifact),'output_bytes':a.artifact.stat().st_size,'native_deadline_seconds':90,'host_deadline_seconds':105,'temp_suffix':'.rvz','native_arch':'arm64','minimum_ios':'16.0','build_command':command,'device_executed':False,'signature_verified':True}
(out/'manifest.json').write_text(json.dumps(m,indent=2));print(json.dumps(m,indent=2))
