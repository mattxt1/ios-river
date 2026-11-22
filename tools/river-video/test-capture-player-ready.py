#!/usr/bin/env python3
"""Actual subprocess integration for startup/capture/one-shot arm ordering."""
from pathlib import Path
import argparse,importlib.util,subprocess,sys,tempfile,json
p=argparse.ArgumentParser();p.add_argument('scratch',type=Path);args=p.parse_args();args.scratch.mkdir(parents=True,exist_ok=True)
here=Path(__file__).resolve().parent;spec=importlib.util.spec_from_file_location('capture',here/'capture-player-ready.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
with tempfile.TemporaryDirectory(prefix='player-ready-',dir=args.scratch) as tmp:
 root=Path(tmp);ready=root/'ready';arm=root/'arm';captured=root/'captured'
 launch=[sys.executable,'-c',f"import time;from pathlib import Path;time.sleep(.5);Path({str(ready)!r}).write_text('ready');time.sleep(.5)"]
 check=[sys.executable,'-c',f"from pathlib import Path;raise SystemExit(0 if Path({str(ready)!r}).exists() else 1)"]
 capture=[sys.executable,'-c',f"import time;from pathlib import Path;Path({str(captured)!r}).write_text('readback');print('capture index=0 video_hash=123',flush=True);time.sleep(.7);print('capture_complete',flush=True)"]
 gate=[sys.executable,'-c',f"from pathlib import Path;assert Path({str(captured)!r}).exists();Path({str(arm)!r}).write_text('once')"]
 result=module.capture_player_ready(launch,check,capture,gate,root/'success',startup_budget=3,readback_budget=1,capture_budget=2)
 assert result['app_ready']>=result['launch_started']+.5 and result['capture_ready']>=result['app_ready'] and result['playback_armed']>=result['capture_ready'] and arm.read_text()=='once'
 arm.unlink();captured.unlink()
 for name,checkcommand,capturecommand in [('no-ready',[sys.executable,'-c','raise SystemExit(1)'],capture),('no-readback',check,[sys.executable,'-c','import time;time.sleep(1)'])]:
  try:module.capture_player_ready([sys.executable,'-c','import time;time.sleep(1)'],checkcommand,capturecommand,gate,root/name,startup_budget=.2,readback_budget=.2,capture_budget=1)
  except TimeoutError:pass
  else:raise AssertionError('Missing gate accepted')
  assert not arm.exists()
 with_callback=lambda: (_ for _ in ()).throw(RuntimeError('observer expired'))
 try:module.capture_player_ready([sys.executable,'-c','import time;time.sleep(1)'],check,capture,gate,root/'expired-observer',startup_budget=1,readback_budget=1,capture_budget=1,before_arm=with_callback)
 except RuntimeError as error:assert str(error)=='observer expired'
 else:raise AssertionError('Expired observer armed playback')
 assert not arm.exists()
print('Passed actual delayed-ready/capture-before-arm ordering; missing ready or readback never armed playback.')
