#!/usr/bin/env python3
"""Real host child processes exercise ambiguous arm completion without device I/O."""
from pathlib import Path
import argparse,copy,hashlib,importlib.util,json,sys,time
p=argparse.ArgumentParser();p.add_argument('output',type=Path);p.add_argument('--saved-log',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
source=Path(__file__).with_name('capture-player-ready-v2.py');spec=importlib.util.spec_from_file_location('capture_v2',source);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
pid=748;token='0147f7f20c6550e6';events=[dict(event=k,pid=pid,token=token,**fields) for k,fields in [('launch',{}),('backend',{'presentation':'AVPlayerLayer','custom_decoder':False}),('ready',{'marker_written':True}),('play-start',{'pass':1}),('sample',{'pass':1,'position':.3,'rate':1,'layer_ready':True})]]
cmd=lambda code:[sys.executable,'-c',code]
def log_command(data=events):return cmd('print('+repr('\n'.join(json.dumps(e) for e in data))+')')
cases=[]
def arm_case(name,output=m.ARM_ACK,exitcode=0,hang=False,confirmation=None,reject=False):
 f=a.output/name;f.mkdir();counter=f/'invocations';command=cmd('from pathlib import Path;import sys,time;Path('+repr(str(counter))+').write_text("once");sys.stdout.buffer.write('+repr(output)+');sys.stdout.flush();'+('time.sleep(2);' if hang else '')+'raise SystemExit('+str(exitcode)+')')
 try:
  result=m.run_one_arm(command,confirmation,pid,token,f,arm_budget=.15,confirmation_budget=.2)
  assert not reject and result['accepted']
 except (RuntimeError,ValueError,json.JSONDecodeError):assert reject
 assert counter.read_text()=='once'
 # Same consumed attempt cannot invoke arm or confirmation again, even after failure.
 counter.unlink()
 try:m.run_one_arm(command,confirmation,pid,token,f,arm_budget=.15,confirmation_budget=.2)
 except FileExistsError:pass
 else:raise AssertionError('Duplicate arm accepted')
 assert not counter.exists();cases.append({'name':name,'passed':True})
arm_case('normal')
arm_case('ack-hung-ssh-confirmed',hang=True,confirmation=log_command())
arm_case('timeout-no-ack',output=b'',hang=True,confirmation=log_command(),reject=True)
arm_case('timeout-no-confirmation',hang=True,reject=True)
arm_case('ack-error-exit',exitcode=1,confirmation=log_command(),reject=True)
arm_case('duplicate-ack',output=m.ARM_ACK*2,reject=True)
arm_case('overflow',output=m.ARM_ACK+b'x'*1100,reject=True)
arm_case('confirmation-timeout',hang=True,confirmation=cmd('import time;time.sleep(2)'),reject=True)
arm_case('confirmation-error',hang=True,confirmation=cmd('raise SystemExit(1)'),reject=True)
arm_case('confirmation-overflow',hang=True,confirmation=cmd('print("x"*66000)'),reject=True)
for name,mutate in [('wrong-pid',lambda e:e[3].update(pid=749)),('wrong-token',lambda e:e[4].update(token='f'*16)),('missing-start',lambda e:e.pop(3)),('missing-sample',lambda e:e.pop()),('no-motion',lambda e:e[4].update(position=0)),('not-ready',lambda e:e[4].update(layer_ready=False)),('custom-decoder',lambda e:e[1].update(custom_decoder=True)),('duplicate-start',lambda e:e.append(copy.deepcopy(e[3]))),('wrong-order',lambda e:e.reverse())]:
 data=copy.deepcopy(events);mutate(data);arm_case(name,hang=True,confirmation=log_command(data),reject=True)
# Real saved River log must corroborate the acknowledged-but-timeout case.
saved=a.saved_log or source.resolve().parents[3]/'renderer-nv12-v1/onscreen-v2/continuation-v1/evidence-20261123T040200543456Z/app-log.txt';m.validate_arm_confirmation(saved.read_bytes(),pid,token);cases.append({'name':'actual-saved-river-log','passed':True})
# Full runner keeps capture alive after one confirmed hung arm, then returns normally.
f=a.output/'flow';launch=cmd('import time;time.sleep(.3)');ready=cmd('raise SystemExit(0)');capture=cmd("import time;print('capture index=0 video_hash=1',flush=True);time.sleep(.4);print('capture_complete',flush=True)");arm=cmd('import sys,time;sys.stdout.buffer.write('+repr(m.ARM_ACK)+');sys.stdout.flush();time.sleep(20)')
# Scale just the real arm deadline for the full-flow test, preserving runner ordering.
original=m.run_one_arm
def scaled(*args,**kwargs):return original(*args,**kwargs,arm_budget=.15,confirmation_budget=.2)
m.run_one_arm=scaled
result=m.capture_player_ready(launch,ready,capture,arm,f,startup_budget=1,readback_budget=1,capture_budget=1,before_arm=lambda:{'pid':pid,'token':token},confirmation_command=log_command())
assert result['arm_result']['accepted'] and result['capture_exit']==0 and result['launch_exit']==0
try:m.capture_player_ready(launch,ready,capture,arm,f,before_arm=lambda:None)
except RuntimeError as e:assert 'already consumed' in str(e)
else:raise AssertionError('Consumed flow relaunched')
cases.append({'name':'complete-flow-no-rearm','passed':True})
report={'passed':True,'device_access':False,'source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),'test_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'cases':cases,'saved_live_evidence_used_read_only':True}
(a.output/'report.json').write_text(json.dumps(report,indent=2));print(len(cases),'actual subprocess/saved evidence cases passed')
