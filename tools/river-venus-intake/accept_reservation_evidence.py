#!/usr/bin/env python3
"""Validate saved coordinator evidence only; no transport or device I/O."""
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('evidence',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
f=a.evidence;rs=(f/'reservation.txt').read_text().strip();raw=(f/'prereq.txt').read_bytes();replay=(f/'prereq-replay.txt').read_bytes();assert raw==replay
fields=dict(re.findall(r'(\w+)=([^\s]+)',rs));expected={'base':0x80000000,'bytes':8388608,'pages':512,'valid':0,'excluded':512,'before_valid':1,'after_valid':1}
assert {k:int(v,0) for k,v in fields.items()}==expected
clocks={k:int(v,0) for k,v in re.findall(r'(\w+)=([^\s]+)',raw.decode())};assert clocks['protocol']==1 and clocks['brackets_unchanged']==1 and clocks['result_cached']==1
assert all(clocks[k]==0 for k in ['ownership_verified','bus_verified','reset_verified','atomic_snapshot'])
assert all(clocks[k]&0x80000000 for k in ['v_core','v_core0','v_ahb','v_axi'])
assert clocks['c_vote']&7==7 and clocks['c_cfg']==0x113
files=[f/'reservation.txt',f/'prereq.txt',f/'prereq-replay.txt',f/'accepted.json',f/'reservation-cleanup.txt',f/'prereq-cleanup.txt',f/'returned-to-fastboot.txt']
a.output.write_text(json.dumps({'passed':True,'scope':'saved coordinator capture; no new observation','coordinator_reported_kernel_UUID':'E81A518A-2782-3723-A081-6C69639A09F8','reservation':expected,'clocks':clocks,'PAS9_ready':False,'source_sha256':{str(x):hashlib.sha256(x.read_bytes()).hexdigest() for x in files}},indent=2)+'\n');print('Saved reservation and byte-identical GCC replay evidence PASS')
