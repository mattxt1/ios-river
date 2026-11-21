#!/usr/bin/env python3
"""Prepare one exact-base mediaserverd stderr-only launch configuration offline."""
from pathlib import Path
import argparse,copy,hashlib,json,os,plistlib,re,secrets
BASE_LAUNCHD='f2e46cb65913ce39fbfca1d93b780f4212334d49d970a49c150bb98e5b42e0b0'
JOB='/System/Library/LaunchDaemons/com.apple.mediaserverd.plist'

def sha(data):return hashlib.sha256(data).hexdigest()

def prepare(original,token):
    if sha(original)!=BASE_LAUNCHD:raise ValueError('Requires exact original0367 launchd configuration')
    if not re.fullmatch('[0-9a-f]{16}',token):raise ValueError('Invalid unique diagnostic token')
    config=plistlib.loads(original);before=copy.deepcopy(config)
    job=config['LaunchDaemons'][JOB]
    if job.get('Label')!='com.apple.mediaserverd' or job.get('ProgramArguments')!=['/usr/sbin/mediaserverd'] or job.get('UserName')!='mobile' or job.get('KeepAlive') is not True:
        raise ValueError('Unexpected media-service identity or lifecycle')
    if 'StandardErrorPath' in job:raise ValueError('Existing stderr destination requires separate review')
    target='/private/var/tmp/river-mediaserverd-origin-'+token+'.log'
    job['StandardErrorPath']=target
    output=plistlib.dumps(config,fmt=plistlib.FMT_BINARY,sort_keys=False)
    verify=plistlib.loads(output);actual=verify['LaunchDaemons'][JOB].pop('StandardErrorPath')
    if actual!=target or verify!=before:raise ValueError('Unexpected launch configuration change')
    return output,{'base_launchd_sha256':sha(original),'launchd_sha256':sha(output),'job':JOB,'stderr_path':target,'only_change':'com.apple.mediaserverd StandardErrorPath','no_environment_or_program_change':True}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('original',type=Path);p.add_argument('new_directory',type=Path);args=p.parse_args()
    original=args.original.read_bytes();changed,manifest=prepare(original,secrets.token_hex(8))
    os.umask(0o077);args.new_directory.mkdir()
    (args.new_directory/'launchd-original.plist').write_bytes(original)
    (args.new_directory/'launchd-stderr.plist').write_bytes(changed)
    (args.new_directory/'manifest.json').write_text(json.dumps(manifest,indent=2))
    print(json.dumps(manifest,indent=2))
if __name__=='__main__':main()
