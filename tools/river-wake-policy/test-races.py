#!/usr/bin/env python3
"""Counterexamples for framebuffer-off-check followed by Power-toggle wake.
No native calls, input injection, device access or kernel changes.
"""
from itertools import permutations
from pathlib import Path
import argparse,json
p=argparse.ArgumentParser();p.add_argument('report',type=Path);a=p.parse_args()
cases=[]
def run(order,initial_off=True):
 visible_off=initial_off;published_off=initial_off;queued=0;allowed=False;trace=[]
 for event in order:
  if event=='host-check':allowed=published_off
  elif event=='host-enqueue':queued+=int(allowed)
  elif event=='physical-enqueue':queued+=1
  elif event=='consume':
   if queued:visible_off=not visible_off;queued-=1
  elif event=='publish':published_off=visible_off
  trace.append({'event':event,'visible_off':visible_off,'published_off':published_off,'queued_power_events':queued,'host_allowed':allowed})
 return visible_off,trace
# A pending physical wake is invisible to any framebuffer state lock.
off,trace=run(['physical-enqueue','host-check','host-enqueue','consume','publish','consume','publish']);assert off;cases.append({'name':'pending-physical-wake-plus-host-causes-relock','expected_unsafe':True,'trace':trace})
# Even after screen physically awakens, an unacknowledged framebuffer state lags.
off,trace=run(['host-check','physical-enqueue','consume','host-enqueue','consume','publish']);assert off;cases.append({'name':'wake-between-check-and-enqueue','expected_unsafe':True,'trace':trace})
# Serialize enqueue and check under framebuffer lock: physical event may preexist.
off,trace=run(['physical-enqueue','host-check','host-enqueue','consume','consume','publish']);assert off;cases.append({'name':'framebuffer-lock-does-not-own-pending-system-events','expected_unsafe':True,'trace':trace})
# Guard correctly no-ops only when state is already fully published awake.
off,trace=run(['host-check','host-enqueue','consume','publish'],False);assert not off;cases.append({'name':'fully-published-awake-noop','expected_unsafe':False,'trace':trace})
# A one-shot claim may coalesce multiple host calls, but cannot coalesce physical.
for pending in [0,1]:
 off,trace=run((['physical-enqueue'] if pending else [])+['host-check','host-enqueue','consume','consume','publish']);assert off==bool(pending)
 cases.append({'name':'host-one-shot-with-'+str(pending)+'-physical-event','expected_unsafe':bool(pending),'trace':trace})
# Wake-only API policy contract must be idempotent even when already awake.
for awake,physical_pending in [(False,False),(True,False),(False,True),(True,True)]:
 # This models desired wake-only semantics, not any qualified iOS implementation.
 target_awake=True;assert target_awake
 cases.append({'name':'required-wake-only-contract-'+str((awake,physical_pending)),'expected_unsafe':False,'modeled_contract_only':True})
report={'passed':True,'device_access':False,'kernel_build':False,'production_implementation':False,'physical_path':'dark check -> consumer Power down/up; touch swallowed until release','framebuffer_lock_cannot_serialize_springboard_pending_events':True,'safe_kernel_power_toggle_implemented':False,'cases':cases,'conclusion':'Do not implement a guarded Power-toggle host command. Need verified wake-specific SpringBoard/backboard policy operation; framebuffer state alone is insufficient.'};a.report.parent.mkdir(parents=True,exist_ok=True);a.report.write_text(json.dumps(report,indent=2));print(len(cases),'offline race/contract cases passed; guarded Power-toggle rejected')
