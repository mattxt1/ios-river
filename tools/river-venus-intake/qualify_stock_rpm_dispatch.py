#!/usr/bin/env python3
"""Execute pinned RPM bytes offline; real peripheral entrypoints are intercepted.
Usage: script RPM_ELF UNICORN_WHEEL_DIRECTORY OUTPUT_DIRECTORY
No hardware transport, file writes to firmware, or native driver is installed.
"""
import hashlib,json,pathlib,struct,sys
sys.path.insert(0,sys.argv[2])
import unicorn
assert unicorn.__version__=="2.1.4", "pinned emulator required"
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3,UC_ARM_REG_SP,UC_ARM_REG_LR,UC_ARM_REG_PC
EXPECTED='ea18f7828917aa6af10f58cf6e7999bea363bd35c0f1e5369e9f0db3108fb605'
class RPM:
 def __init__(self,d):
  self.u=Uc(UC_ARCH_ARM,UC_MODE_THUMB)
  for a,n in [(0,0x30000),(0x90000,0x15000),(0xb0000,0x50000)]:self.u.mem_map(a,n)
  self.u.mem_write(0,d[0x3000:0x23194]);self.u.mem_write(0x90000,d[0x23194:0x2ac94]);self.hooks={};self.steps=0
  self.u.hook_add(UC_HOOK_CODE,self.code)
 def w(self,a,*xs):self.u.mem_write(a,struct.pack('<'+'I'*len(xs),*xs))
 def r(self,a):return struct.unpack('<I',self.u.mem_read(a,4))[0]
 def reg(self,n):return self.u.reg_read([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3][n])
 def ret(self,n=0):self.u.reg_write(UC_ARM_REG_R0,n);self.u.reg_write(UC_ARM_REG_PC,self.u.reg_read(UC_ARM_REG_LR))
 def code(self,u,a,size,data):
  self.steps+=1
  if a==0xff000:u.emu_stop()
  elif a==0x88:raise AssertionError('RPM assertion caller '+hex(u.reg_read(UC_ARM_REG_LR)))
  elif a in self.hooks:self.hooks[a]()
 def call(self,a,*xs):
  self.steps=0;self.u.reg_write(UC_ARM_REG_SP,0xef000);self.u.reg_write(UC_ARM_REG_LR,0xff001)
  for reg,x in zip([UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3],xs):self.u.reg_write(reg,x)
  try:self.u.emu_start(a|1,0xff000,count=50000)
  except Exception as exc:raise RuntimeError(f"entry={a:x} PC={self.u.reg_read(UC_ARM_REG_PC):x} r0={self.reg(0):x} r1={self.reg(1):x} r2={self.reg(2):x} r3={self.reg(3):x}") from exc
  assert self.u.reg_read(UC_ARM_REG_PC)==0xff000,'bounded execution did not return'
  return self.reg(0)
 def prop(self,name):
  self.u.mem_write(0xb0000,name.encode()+b'\0');assert self.call(0x1c04,0xb0000,0xb0100)==0;return self.r(0xb0100)

def main():
 p=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True);d=p.read_bytes();assert hashlib.sha256(d).hexdigest()==EXPECTED
 e=RPM(d);assert e.call(0x3ff8,0x2000145,0x91890)==0
 names=['gcc_sys_mm_noc_axi_clk','gcc_bimc_ddr_ch0_clk','gcc_bimc_gpu_clk','gcc_bimc_apss_tcu_clk','gcc_apss_axi_clk','gcc_mss_q6_bimc_axi_clk','ClockBIMCMMNOCMap','BIMCClockPlans']
 props={n:e.prop(n) for n in names};tables={}
 for n,a in props.items():
  if n.startswith('gcc_'):
   rows=[]
   for i in range(64):
    f=e.r(a+40*i)
    if not f:break
    assert e.r(a+40*i+0x1c)==e.r(a+40*i+0x20)==0,'runtime eligibility required'
    rows.append(f)
   else:raise AssertionError('unterminated table')
   assert rows and rows==sorted(rows);tables[n]=rows
 assert max(tables[names[0]])==400000000 and max(tables[names[1]])==931200000
 assert e.r(0x9178c)==0x1fa13 and bytes(e.u.mem_read(0x1fa13,5))==b'APSS\0'
 # Exact external apply callback -> actual aggregation plugin -> actual cap;
 # intercept only lock/no-op diagnostic helpers and the physical driver boundary.
 count=0
 for target,definition,driver in [('SYSMMNOC',0x91a00,0x2d0c),('BIMC',0x91ab8,0x2b1c)]:
  top=max(tables[names[0 if target=='SYSMMNOC' else 1]])//1000
  for active_slot in [0,1]:
   for old in [0,19000,top,2147484,2147483647,0xffffffff]:
    for peer in [0,top//2,top,0xffffffff]:
     for cap in [19000,top//2,top]:
      # All scratch client/resource state is fixture memory, not claimed live.
      e.u.mem_write(0xb0000,b'\0'*0x10000);cl,ent,clients,req,oldp,newp,res,ap,other=(0xb0000,0xb0100,0xb0200,0xb0300,0xb0400,0xb0410,0xb0500,0xb0600,0xb0700)
      e.w(cl,3,ent,1 if target=='BIMC' else 0);idx=2 if target=='SYSMMNOC' else 0
      e.w(ent+12*idx,definition,clients,0xb0800);e.w(clients,ap)
      e.w(oldp,old,0);e.w(newp,2147484,0);e.w(req,cl,idx,0,0,oldp,newp,0xb0900,0,0,0)
      e.w(res,definition);e.w(res+8,definition+0x20);e.w(res+0xc,ap);e.w(res+0x14,e.r(definition+0xc));e.w(res+0x18,max(old,peer));e.w(res+0x1c,min(max(old,peer),cap));e.w(res+0x20,max(old,peer));e.w(res+0x34,cap)
      for c,value,nextc in [(ap,old,other),(other,peer,0)]:
       e.w(c,nextc);e.w(c+0xc,res);e.w(c+0x14,0x40);e.w(c+0x18+8*active_slot,value,0);e.w(c+0x28,active_slot);e.w(c+0x34,0x114bd)
      calls=[]
      def physical():calls.append(e.reg(2));e.ret(e.reg(2))
      def query():q=e.reg(2);e.w(q,0,0 if e.reg(1)==0x1023 else e.r(res+0x1c));e.ret()
      e.hooks={0x1000c:lambda:e.ret(),0x1bd74:lambda:e.ret(),driver:physical,0x118c0:query}
      e.call(0x789c,req)
      assert e.r(res+0x1c)==cap and all(x==cap for x in calls)
      assert cap>=min(max(old,peer),cap);count+=1
 # Exact external set dispatcher, KVP decoder, live-slot lookup, descriptor
 # construction/validation, apply, aggregate and cap. Context slot construction
 # is an explicit fixture; outer SMD parser/master transition policy is outside.
 external=[]
 for target,definition,driver,class_index in [('SYSMMNOC',0x91a00,0x2d0c,0),('BIMC',0x91ab8,0x2b1c,1)]:
  for current_slot,set_value,prior_limit in [(c,s,l) for c in [0,1] for s in [0,1] for l in [0,80000]]:
   e=RPM(d);e.u.mem_write(0xb0000,b'\0'*0x10000)
   cl,ent,clients,res,ap,other,rsrc,state,registry,kvp,buf,raw=(0xb0000,0xb0100,0xb0200,0xb0500,0xb0600,0xb0700,0xb2000,0xb2100,0xb2200,0xb2500,0xb2600,0xb2700)
   oldp,sleepp,aggregate,newp=(0xb2800,0xb2810,0xb2820,0xb2830);top=400000 if target=='SYSMMNOC' else 931200;cap=min(top,prior_limit) if prior_limit else top
   e.w(0x9176c+0x10,registry);e.w(0x9176c+0xc,0xb2400);e.w(0xb2400+0x2c,0xb2410);e.w(0xb2410+0x48,0)
   e.w(0x9176c+0x14,0xb2000);e.w(0x9176c+8,1)
   e.w(registry+28*class_index,0x316b6c63 if class_index==0 else 0x326b6c63,8,0x7ad1,0x789d,cl)
   idx=2 if target=='SYSMMNOC' else 0;e.w(cl,3,ent,class_index);e.w(ent+12*idx,definition,clients,0xb0800);e.w(clients,ap)
   e.w(res,definition);e.w(res+8,definition+0x20);e.w(res+0xc,ap);e.w(res+0x14,e.r(definition+0xc));e.w(res+0x18,19000);e.w(res+0x1c,19000);e.w(res+0x20,19000);e.w(res+0x34,cap)
   e.w(ap,other);e.w(ap+0xc,res);e.w(ap+0x14,0x40);e.w(ap+0x18,19000,0);e.w(ap+0x34,0x114bd)
   e.w(other,0);e.w(other+0xc,res);e.w(other+0x14,0x40);e.w(other+0x18,0,0)
   e.w(rsrc,class_index,idx,aggregate);e.w(aggregate,19000,prior_limit);e.w(oldp,19000,prior_limit);e.w(sleepp,19000,prior_limit)
   e.w(rsrc+0xc,state)
   e.w(state,0x02010000|current_slot,oldp,sleepp) # current0, slot0ACTIVE1, slot1SLEEP2
   e.w(kvp,buf,0);e.w(buf,1,12,12,raw);e.w(raw,0x007a484b,4,2147484)
   heap=[0xb4000];applies=[];driver_calls=[]
   def allocate():a=heap[0];heap[0]+=0x100;e.ret(a)
   def observe_apply():
    desc=e.reg(0);old,new=e.r(desc+0x10),e.r(desc+0x14)
    applies.append({'old_rate':e.r(old) if old else None,'new_rate':e.r(new) if new else None})
   def physical():driver_calls.append(e.reg(2));e.ret(e.reg(2))
   def query2():q=e.reg(2);e.w(q,0,0 if e.reg(1)==0x1023 else e.r(res+0x1c));e.ret()
   e.hooks={0x180:allocate,0x7294:lambda:e.ret(),0x18b50:lambda:e.ret(),0x789c:observe_apply,0x1000c:lambda:e.ret(),0x1bd74:lambda:e.ret(),driver:physical,0x118c0:query2}
   # fifth argument is the time/output pointer after the entry stack.
   e.w(0xef000,0xb2900)
   result=e.call(0x8744,rsrc,0,set_value,kvp)
   assert result==(1 if set_value==current_slot else 0)
   selected=e.r(state)&1;slot_rates=[e.r(e.r(state+4+4*j)) for j in [0,1]]
   if set_value==current_slot:assert applies and e.r(res+0x1c)==cap
   else:assert not applies and e.r(res+0x1c)==19000
   assert 2147484 in slot_rates
   assert [e.r(e.r(state+4+4*j)+4) for j in [0,1]]==[prior_limit,prior_limit]
   assert e.r(res+0x34)==cap
   external.append({'target':target,'set':set_value,'current_context':current_slot,'prior_limit_unchanged':prior_limit,'cap_unchanged':cap,'slot_rates':slot_rates,'selected_slot':selected,'apply_calls':applies,'driver_calls':driver_calls})
 e=RPM(d) # reset mutated tables/registration before coupled fixtures
 # Full real BIMC driver and coupled SYSMMNOC NPA request. No stub invents
 # the selector's result:0x3748 executes against actual compiled rows.
 coupling=[];base=0x918cc
 for profile in [0,1]:
  for old_index,sys_AP in [(i,v) for i in range(12) for v in [0,2147484]]:
   e.u.mem_write(0xb0000,b'\0'*0x10000)
   clocks=[base+0x1ec,base+0x240,base+0x294,base+0x2e8,base+0x33c]
   tn=[names[1],names[3],names[5],names[2],names[4]]
   mapping={}
   for k,(clock,n) in enumerate(zip(clocks,tn)):
    domain=0xb1000+k*0x100;config=domain+0x40;table=props[n];mapping[config]=(clock,n)
    e.w(clock+0x40,domain,0,11,old_index);e.w(domain+0x10,config);e.w(config,table,0,table+40*old_index)
   e.w(base+0x490+0x40,profile,2,props['BIMCClockPlans'])
   e.w(0x9188c,0xb8000);e.w(0xb8000+0x40,1);e.w(base+0x1e8,props['ClockBIMCMMNOCMap'])
   old_map=e.r(props['ClockBIMCMMNOCMap']+old_index*4)//1000
   sys_old=400000 if sys_AP else old_map
   sys_res,sys_dep,sys_peer=0xb8600,0xb8500,0xb8700
   e.w(sys_res,0x91a00);e.w(sys_res+8,0x91a20);e.w(sys_res+0xc,sys_dep);e.w(sys_res+0x14,e.r(0x91a00+0xc));e.w(sys_res+0x18,max(old_map,sys_AP));e.w(sys_res+0x1c,sys_old);e.w(sys_res+0x20,max(old_map,sys_AP));e.w(sys_res+0x34,400000)
   for c,v,nextc in [(sys_dep,old_map,sys_peer),(sys_peer,sys_AP,0)]:
    e.w(c,nextc);e.w(c+0xc,sys_res);e.w(c+0x14,0x40);e.w(c+0x18,v,0);e.w(c+0x34,0x114bd)
   e.w(0x9189c+8,sys_dep)
   sys_domain,sys_config=0xb1a00,0xb1a40;sys_table=props[names[0]];sys_index=tables[names[0]].index(sys_old*1000)
   e.w(0x91a00+0x40,sys_domain,0,8,sys_index);e.w(sys_domain+0x10,sys_config);e.w(sys_config,sys_table,0,sys_table+40*sys_index);mapping[sys_config]=(0x91a00,names[0])
   bimc_res,bimc_client=0xb9000,0xb9100;e.w(bimc_res+8,0x91ad8);e.w(bimc_client+0x14,0x40)
   writes=[]
   def program():
    config,entry=e.reg(0),e.reg(1);assert config in mapping;clock,n=mapping[config];writes.append((n,e.r(entry)));e.w(config+8,entry);e.ret()
   def mode():e.w(e.reg(1),8);e.ret()
   e.hooks={0x29b4:lambda:(e.w(e.reg(1),1),e.ret()),0x1000c:lambda:e.ret(),0x1bd74:lambda:e.ret(),0x3594:program,0xde14:lambda:e.ret(),0xddc4:lambda:e.ret(),0x4c50:mode,0x515a:lambda:e.ret(0x1fa13),0x7294:lambda:e.ret(),0x10430:lambda:e.ret()}
   value=e.call(0x2b1c,bimc_res,bimc_client,931200)
   assert value==931200
   selected={n:e.r(props[n]+40*e.r(clock+0x4c)) for clock,n in zip(clocks,tn)}
   for n,rate in selected.items():assert rate>=tables[n][old_index],(profile,old_index,n,rate)
   assert e.r(sys_res+0x1c)>=sys_old
   assert e.r(sys_dep+0x18+8*e.r(sys_dep+0x28))==360000
   coupling.append({'sys_AP_raw':sys_AP,'sys_old_khz':sys_old,'sys_after_khz':e.r(sys_res+0x1c),'profile':profile,'old_index':old_index,'selected_Hz':selected,'programmed':writes})
 report={'passed':True,'RPM_sha256':EXPECTED,'emulator':'unicorn2.1.4','properties':props,'actual_tables_Hz':tables,'AP_master_name':'APSS','AP_master_index':0,'exact_apply_cap_cases':count,'exact_external_set_cases':external,'exact_coupled_cases':len(coupling),'coupled_cases':coupling,'clock_effect_qualified_scope':'coherent stock resource state, unchanged caps, valid compiled table indices, normal enabled programming path; source selection only','raw_AP_request_preserved':False,'inherited_max_fields_preserved':True,'minimum_effective_rate_inferred_from_ACK':False,'hooked_operations':['lock/unlock','scalar query formatting','physical clock program','DDR pre/post notification','physical source mode read','physical branch-enabled read','clock-name logging','dependent resource update notification'],'hardware_access':False,'end_to_end_external_context_dispatch_qualified':False,'new_native_adapter':False,'script_sha256':hashlib.sha256(pathlib.Path(__file__).read_bytes()).hexdigest(),'stock_handoff_khz':2147484,'physical_clock_programming_proved':False,'emulated_only':True}
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('PASS',count,'actual apply/cap cases;',len(coupling),'actual coupled cases;',len(external),'external set cases')
if __name__=='__main__':main()
