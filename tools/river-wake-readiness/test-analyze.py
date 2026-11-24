from pathlib import Path
import importlib.util
s=importlib.util.spec_from_file_location('analyze',Path(__file__).with_name('analyze.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def sample(t,boot=1,idle=4,pon=10):return f'snapshot_protocol=1 boot_s={boot} boot_us=0 continuous_begin={t} continuous_end={t+1} absolute_begin={t} absolute_end={t+1} timebase_numer=1 timebase_denom=1\nprotocol=1 gpio=65 suspend_ready=0 irq_enable=0 irq_cfg=0x16 irq_status=1 pon_started={pon}\ncpu_user=1 cpu_system=2 cpu_idle={idle} cpu_nice=0 hardware_residency=unmeasured\nboot_arguments=rdi=1\n'
r=m.compare(sample(10),sample(100,idle=14,pon=20));assert r['scheduler_tick_deltas']['cpu_idle']==10 and r['pon_poll_started_delta_mod32']==10 and r['continuous_minus_absolute_bounds_ns']==[-2,2]
r=m.compare(sample(10,idle=0xffffffff,pon=0xffffffff),sample(100,idle=1,pon=2));assert r['scheduler_tick_deltas']['cpu_idle']==2 and r['pon_poll_started_delta_mod32']==3
for before,after in [(sample(10),sample(100,boot=2)),(sample(100),sample(10)),(sample(10),sample(100).replace('timebase_denom=1','timebase_denom=0')),(sample(10),sample(100).replace('gpio=65','gpio=66')),(sample(10),sample(100)+'junk\n')]:
 try:m.compare(before,after)
 except (AssertionError,ValueError,KeyError):pass
 else:raise AssertionError('Invalid endpoint accepted')
print('7 paired endpoint cases passed; no hardware-residency claim')
