#!/usr/bin/env python3
"""Offline only: sign stage diagnostic after old/new actual-policy comparisons."""
from pathlib import Path
import argparse,hashlib,json,subprocess,os
p=argparse.ArgumentParser();p.add_argument('host_report',type=Path);p.add_argument('new_output',type=Path);a=p.parse_args();os.umask(0o077);repo=Path(__file__).resolve().parents[2];sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest();source=repo/'phone-tools/river-video-compositor-diagnostic.c';original=repo/'phone-tools/river-video-compositor-identity.c';test=Path(__file__).with_name('test-compositor-diagnostic.py');entitlements=repo/'phone-tools/pstack-ents.plist'
report=json.loads(a.host_report.read_text());assert report['original_source_sha256']==sha(original) and report['diagnostic_source_sha256']==sha(source) and report['test_source_sha256']==sha(test)
assert len(report['cases'])==44 and all(x['passed'] and x['old_exit']==x['diagnostic_exit'] for x in report['cases']) and not report['device_access']
a.new_output.mkdir();out=a.new_output.resolve();binary=out/'river-video-compositor-diagnostic'
command=['xcrun','--sdk','iphoneos','clang','-arch','arm64','-mios-version-min=16.0','-O2','-Wall','-Wextra','-Werror',str(source),'-o',str(binary)]
subprocess.run(command,check=True);binary.chmod(0o700);subprocess.run(['codesign','-s','-','-f','--entitlements',str(entitlements),str(binary)],check=True);subprocess.run(['codesign','--verify','--strict',str(binary)],check=True)
m={'path':str(binary),'sha256':sha(binary),'bytes':binary.stat().st_size,'source_sha256':sha(source),'original_source_sha256':sha(original),'test_source_sha256':sha(test),'build_source_sha256':sha(Path(__file__)),'host_report_path':str(a.host_report.resolve()),'host_report_sha256':sha(a.host_report),'entitlements_path':str(entitlements),'entitlements_sha256':sha(entitlements),'native_deadline_seconds':5,'host_cap_seconds':8,'output_max_bytes':1024,'image_limit':512,'read_budget_bytes':262144,'positive_checks_unchanged':True,'old_new_policy_cases':44,'native_arch':'arm64','minimum_ios':'16.0','build_command':command,'device_executed':False,'signature_verified':True,'fresh_authorization_required':True}
(out/'manifest.json').write_text(json.dumps(m,indent=2));print(json.dumps(m,indent=2))
