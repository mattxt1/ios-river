#!/usr/bin/env python3
"""Offline interpretation of a FUTURE fixed passive status snapshot. No collector."""
import argparse,json
from pathlib import Path
FIELDS={'batif_rt','qg_status1','typec_misc','typec_snk','apsd_status','apsd_result','icl_status','usb_icl_cfg','jeita_cfg'}
def decode(r):
 assert set(r)==FIELDS and all(type(v) is int and 0<=v<=255 for v in r.values())
 missing=r['batif_rt']&0x30;qg=bool(r['qg_status1']&1);attached=bool(r['typec_misc']&1);source_role=bool(r['typec_misc']&0x40)
 rp={8:'default',4:'1.5A advertisement',2:'3A advertisement',1:'short/non-compliant'}.get(r['typec_snk']&15,'unresolved') if attached and not source_role else 'not-qualified-for-sink-Rp'
 # Exact PMI632 param table conversion; never actual current or allowed budget.
 converted={key:{'raw':r[key],'stock_param_linear_uA':r[key]*50000,'within_stock_param_range':r[key]<=60} for key in ['icl_status','usb_icl_cfg']}
 return {'battery_missing_flags':missing,'qg_present':qg,'presence_consistent':qg and not missing,'presence_agreement':qg==not_missing(missing),'cc_attached':attached,'source_role':source_role,'raw_rp_class':rp,'apsd_done':bool(r['apsd_status']&1),'apsd_result_raw_masked':r['apsd_result']&127 if r['apsd_status']&1 else None,'input_limit_registers':converted,'jeita_compensation_enable_bits_raw':r['jeita_cfg']&15,'actual_pack_temperature_verified':False,'actual_input_current_verified':False,'usable_input_budget_verified':False,'safe_to_enable_charging':False,'interpretation':'Passive prerequisites only; actual fresh thermistor conversion and complete owner/source/thermal policy remain required.'}
def not_missing(value):return value==0
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('snapshot',type=Path);a=p.parse_args();print(json.dumps(decode(json.loads(a.snapshot.read_text())),indent=2))
