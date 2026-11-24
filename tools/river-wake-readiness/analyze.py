#!/usr/bin/env python3
"""Offline paired endpoint analysis; never claims hardware residency."""
import argparse,json
from pathlib import Path
def parse(text):
 lines=text.splitlines();assert len(lines)==4
 records=[]
 for line in lines[:3]:
  row={}
  for field in line.split():
   k,v=field.split('=',1);assert k not in row;row[k]=v
  records.append(row)
 assert lines[3].startswith('boot_arguments=')
 clock,wake,cpu=records;assert clock['snapshot_protocol']=='1' and wake['protocol']=='1' and wake['gpio']=='65' and wake['suspend_ready']=='0' and cpu['hardware_residency']=='unmeasured'
 for k in ['continuous_begin','continuous_end','absolute_begin','absolute_end','timebase_numer','timebase_denom','boot_s','boot_us']:clock[k]=int(clock[k])
 assert clock['continuous_begin']<=clock['continuous_end'] and clock['absolute_begin']<=clock['absolute_end'] and clock['timebase_numer']>0 and clock['timebase_denom']>0
 return clock,wake,cpu

def compare(before,after):
 b,bw,bc=parse(before);a,aw,ac=parse(after)
 assert (a['boot_s'],a['boot_us'])==(b['boot_s'],b['boot_us']) and (a['timebase_numer'],a['timebase_denom'])==(b['timebase_numer'],b['timebase_denom'])
 assert a['continuous_begin']>b['continuous_end'] and a['absolute_begin']>b['absolute_end']
 scale=a['timebase_numer']/a['timebase_denom'];bounds=[((a['continuous_begin']-b['continuous_end'])-(a['absolute_end']-b['absolute_begin']))*scale,((a['continuous_end']-b['continuous_begin'])-(a['absolute_begin']-b['absolute_end']))*scale]
 return {'same_boot':True,'continuous_minus_absolute_bounds_ns':bounds,'scheduler_tick_deltas':{k:(int(ac[k])-int(bc[k]))%(1<<32) for k in ['cpu_user','cpu_system','cpu_idle','cpu_nice']},'pon_poll_started_delta_mod32':(int(aw['pon_started'])-int(bw['pon_started']))%(1<<32),'touch_irq_enable_endpoints':[int(bw['irq_enable']),int(aw['irq_enable'])],'gpio_irq_config_endpoints':[bw['irq_cfg'],aw['irq_cfg']],'gpio_irq_status_endpoints':[bw['irq_status'],aw['irq_status']],'hardware_residency':'unmeasured','wake_source_attributed':False,'suspend_ready':False,'interpretation':'Disabled GPIO IRQ blocks reliance on that route; enabled alone does not establish GIC delivery or suspend wake. PON polling changes and scheduler idle ticks describe running software only.'}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('before',type=Path);p.add_argument('after',type=Path);a=p.parse_args();print(json.dumps(compare(a.before.read_text(),a.after.read_text()),indent=2))
