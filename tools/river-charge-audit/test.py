from pathlib import Path
import importlib.util,itertools
spec=importlib.util.spec_from_file_location('decode',Path(__file__).with_name('decode.py'));m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def line(path=0x95,state=7,error=8,temp=0,modes=0x80,command=0):
 ex=bool(path&1 and path&24);inp=bool(path&8 or (path&16 and not path&64));blocked=bool(error&2 or temp&15);cap=ex and inp and not blocked and bool(command&1);charging=cap and bool(modes&7) and 1<=state<=4;full=ex and not blocked and state==5
 return f'voltage_mv=3685 amperage_ma=0 external={int(ex)} charging={int(charging)} full={int(full)} soc=8 capable={int(cap)} path={hex(path)} state={state} error={hex(error)} temp_status={hex(temp)} modes={hex(modes)} command={hex(command)}'
r=m.decode(line());assert r['reason_capable_false']==['enable_command_clear'] and r['undefined_error_bits_in_available_header']==8 and r['active_charge_modes']==0 and r['usb_in_use'] and not r['usb_suspended'] and r['state_name']=='DISABLE'
count=1
for path,state,error,temp,modes,command in itertools.product([0,0x95,0xd5,9],range(8),[0,2,8],[0,1,0x10],[0,7,0x80],[0,1]):
 r=m.decode(line(path,state,error,temp,modes,command));assert not r['charging_safe_to_enable'] and not r['disable_actor_attributed'];count+=1
for bad in [line()+' command=1',line().replace('state=7','state=8'),line().replace('capable=0','capable=1'),line().replace('error=0x8','error=0x100')]:
 try:m.decode(bad)
 except (AssertionError,ValueError):count+=1
 else:raise AssertionError('Invalid snapshot accepted')
print(count,'offline decode fixtures passed; no safety-enable or actor attribution')
