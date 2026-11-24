#!/usr/bin/env python3
"""Offline decoding of exact River observation rules; no controls or safety approval."""
import argparse,json
from pathlib import Path
REQUIRED={'voltage_mv','amperage_ma','external','charging','full','soc','capable','path','state','error','temp_status','modes','command'}
def decode(line):
 fields={}
 for token in line.split():
  key,value=token.split('=',1);assert key not in fields;fields[key]=int(value,0)
 assert REQUIRED<=fields.keys() and set(fields)<=REQUIRED|{'estimated'}
 for key in ['path','error','temp_status','modes','command']:assert 0<=fields[key]<=255
 assert 0<=fields['state']<=7 and 0<=fields['soc']<=100 and 2800<=fields['voltage_mv']<=4600
 path=fields['path'];error=fields['error'];temperature=fields['temp_status'];command=fields['command'];modes=fields['modes'];state=fields['state'];external=bool(path&1 and path&0x18);usable=bool(path&8 or (path&0x10 and not path&0x40));blocked=bool(error&2 or temperature&15);capable=external and usable and not blocked and bool(command&1);charging=capable and bool(modes&7) and 1<=state<=4;full=external and not blocked and state==5
 expected={'external':external,'capable':capable,'charging':charging,'full':full};assert all(fields[k]==int(v) for k,v in expected.items()),'Reported flags do not match exact River rules'
 return {'raw':fields,'river_rules':expected,'source_valid':bool(path&1),'usb_in_use':bool(path&0x10),'dc_in_use':bool(path&8),'usb_suspended':bool(path&0x40),'charge_enable_command':bool(command&1),'active_charge_modes':modes&7,'mode_bits_outside_defined_charge_modes':modes&~7,'state_name':['INHIBIT','TRICKLE','PRE','FULLON','TAPER','TERMINATE','PAUSE','DISABLE'][state],'defined_battery_overvoltage_bit':bool(error&2),'undefined_error_bits_in_available_header':error&~2,'hard_temperature_flags':temperature&15,'soft_temperature_flags':temperature&0x30,'reason_capable_false':[k for k,v in {'external_missing':not external,'input_unusable':not usable,'known_hard_blocker':blocked,'enable_command_clear':not(command&1)}.items() if v],'disable_actor_attributed':False,'charging_safe_to_enable':False,'interpretation':'Observation only: a clear enable bit and disabled state do not identify who disabled charging, an active Linux vote, a watchdog expiry, or safe enable policy.'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);a=p.parse_args();print(json.dumps(decode(a.snapshot.read_text()),indent=2))
