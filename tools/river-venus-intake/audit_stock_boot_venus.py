#!/usr/bin/env python3
"""Bounded immutable SBL/ABL static audit. No emulation, hardware or downloads."""
import argparse,hashlib,json,pathlib,re,struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM,CS_MODE_THUMB
from capstone.arm import ARM_OP_IMM,ARM_OP_MEM,ARM_OP_REG,ARM_REG_PC
from inspect_stock_rpm_authority import EXPECTED,segments,file_offset,fixtures
p=argparse.ArgumentParser();p.add_argument('stock',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
manifest=json.loads((a.stock/'stages.json').read_text());tags=json.loads((a.stock/'fastboot-tag-evidence.json').read_text());assert tags['matches_stock_build_tags'] and not tags['installed_bytes_attested']
blobs={};segs={};identities={}
for name in ['sbl1.mbn','emmc_appsboot.mbn']:
 d=(a.stock/name).read_bytes();sha=hashlib.sha256(d).hexdigest();assert sha==EXPECTED[name]==manifest['stages'][name]['sha256'] and len(d)==manifest['stages'][name]['bytes']
 tag=next(t for t in tags['entries'] if t['matching_stage']==name);assert tag['stage_sha256']==sha and d[tag['image_offset']:].startswith(tag['fastboot_tag'].encode())
 blobs[name]=d;segs[name]=segments(d);identities[name]={'sha256':sha,'bytes':len(d),'tag':tag['fastboot_tag'],'runtime_tag_provenance':True,'installed_bytes_attested':False}

def word(name,va):return struct.unpack_from('<I',blobs[name],file_offset(segs[name],va,4))[0]
def cstring(name,va):
 off=file_offset(segs[name],va);end=blobs[name].find(b'\0',off,off+128);assert end>off
 return blobs[name][off:end].decode('ascii')
def insns(name,lo,hi,mode=CS_MODE_ARM):
 md=Cs(CS_ARCH_ARM,mode);md.detail=True;data=blobs[name];off=file_offset(segs[name],lo,hi-lo)
 return list(md.disasm(data[off:off+hi-lo],lo))
abl='emmc_appsboot.mbn';clocktable=[]
for i in range(33):
 va=0x8f702524+8*i;label=word(abl,va);clocktable.append({'index':i,'entry_va':hex(va),'name':cstring(abl,label),'clock_object_va':hex(word(abl,va+4))})
assert not any(re.search('venus|vidc|vcodec',x['name'],re.I) for x in clocktable)
# Positive evidence from actual executable instructions, not a name/table hit.
gdsc=insns(abl,0x8f60269c,0x8f60273c);byva={i.address:i for i in gdsc}
load=byva[0x8f6026b4];assert load.mnemonic=='ldr' and load.operands[1].type==ARM_OP_MEM and load.operands[1].mem.base==ARM_REG_PC
literal=load.address+8+load.operands[1].mem.disp;assert literal==0x8f602740 and word(abl,literal)==0x0184d000
for va in [0x8f6026d4,0x8f602710]:
 i=byva[va];assert i.mnemonic=='str' and i.operands[1].mem.base==load.operands[0].reg and i.operands[1].mem.disp==0x78
# Pin actual platform registration count/address and display calls.
platform={i.address:i for i in insns(abl,0x8f6031f0,0x8f603228)}
assert platform[0x8f603218].mnemonic=='mov' and platform[0x8f603218].operands[1].imm==33
assert word(abl,0x8f60322c)==0x8f702524
calls=[(0x8f6013f0,0x8f60269c),(0x8f6013f8,0x8f602748),(0x8f6014fc,0x8f602eb0),(0x8f6437c8,0x8f60176c),(0x8f6017a0,0x8f661060)]
for site,target in calls:
 i=insns(abl,site,site+4)[0];assert i.mnemonic in ['bl','b'] and (i.operands[0].imm&0xffffffff)==target
windows={'target_panel_clock':(0x8f60138c,0x8f60156c),'target_display_init':(0x8f60176c,0x8f6017ac),'mdp_gdsc_ctrl':(0x8f60269c,0x8f602748),'mdp_clock_enable':(0x8f602748,0x8f6028b0),'mmss_dsi_clock_enable':(0x8f602eb0,0x8f603080),'platform_clock_init':(0x8f6031f0,0x8f603230),'clk_get':(0x8f60ee94,0x8f60ef40),'restore_secure_cfg':(0x8f6116d8,0x8f6117f0)}
listing=[];window_records={}
for label,(lo,hi) in windows.items():
 off=file_offset(segs[abl],lo,hi-lo);raw=blobs[abl][off:off+hi-lo]
 window_records[label]={'lo':hex(lo),'hi':hex(hi),'sha256':hashlib.sha256(raw).hexdigest()}
 listing+=['\n'+label]+[f'{i.address:08x}: {i.mnemonic} {i.op_str}' for i in insns(abl,lo,hi)]
(a.output/'mapped-windows.dis').write_text('\n'.join(listing)+'\n')
# Broad candidates are deliberately not called confirmed code. Exec segments
# contain literal pools/data too, and stripped SBL lacks ARM/Thumb map symbols.
vidc_file=a.stock.parent/'msm8953-vidc.dtsi'
vidc=vidc_file.read_text();match=re.search(r'reg\s*=\s*<([^>]+)>',vidc);vidc_base,vidc_size=[int(x,0) for x in match[1].split()];assert (vidc_base,vidc_size)==(0x01d00000,0xff000)
ranges=[('Venus_GCC',0x0184c000,0x0184d000),('Venus_registers',vidc_base,vidc_base+vidc_size),('Venus_MODE_word',0x0058f00c,0x0058f010)]
def category(v):return [n for n,lo,hi in ranges if lo<=v<hi]
candidates={};stats={}
for name,d in blobs.items():
 rawhits=[];synth=[];words=[];lits=[];names=[]
 for term in [b'venus',b'vidc',b'vcodec']:
  for m in re.finditer(term,d,re.I):names.append({'term':term.decode(),'offset':hex(m.start())})
 for s in segs[name]:
  if not s['bytes']:continue
  lo=s['offset'];hi=lo+s['bytes']
  # Every byte alignment is retained as a raw hit; instruction-byte coincidences
  # and non-loadable appended bytes cannot establish hardware access.
  for off in range(lo,hi-3):
   v=struct.unpack_from('<I',d,off)[0]
   if category(v):rawhits.append({'file_offset':hex(off),'va':hex(s['virtual']+off-lo),'value':hex(v),'category':category(v),'word_aligned':(s['virtual']+off-lo)%4==0})
  if not(s['flags']&1):continue
  # Bounded dual-mode linear candidate scan only. Never treated as a recovered
  # CFG, completeness proof, call graph or evidence of runtime execution.
  for mode in [CS_MODE_ARM,CS_MODE_THUMB]:
   md=Cs(CS_ARCH_ARM,mode);md.detail=True;md.skipdata=True;low_regs={};count=0
   for i in md.disasm(d[lo:hi],s['virtual']):
    count+=1
    if i.id==0:low_regs.clear();continue
    if i.mnemonic in ['movw','movt'] and len(i.operands)==2 and i.operands[0].type==ARM_OP_REG and i.operands[1].type==ARM_OP_IMM:
     reg=i.operands[0].reg;imm=i.operands[1].imm
     if i.mnemonic=='movw':low_regs[reg]=(i.address,imm)
     elif reg in low_regs:
      source,lower=low_regs[reg]
      if i.address-source<=32:
       value=(imm<<16)|lower
       if category(value):synth.append({'mode':mode,'movw':hex(source),'movt':hex(i.address),'value':hex(value),'category':category(value)})
     continue
    # PC-relative literal load candidates have an exact ELF mapped source word.
    if i.mnemonic.startswith('ldr') and len(i.operands)>=2 and i.operands[1].type==ARM_OP_MEM and i.operands[1].mem.base==ARM_REG_PC:
     pc=(i.address+8) if mode==CS_MODE_ARM else ((i.address+4)&~3)
     try:v=word(name,pc+i.operands[1].mem.disp)
     except ValueError:continue
     if category(v):lits.append({'mode':mode,'load':hex(i.address),'literal_va':hex(pc+i.operands[1].mem.disp),'value':hex(v),'category':category(v)})
   stats[f'{name}/segment{s["index"]}/'+('ARM' if mode==CS_MODE_ARM else 'Thumb')]={'decoded_units':count,'bytes':s['bytes']}
 candidates[name]={'name_hits':names,'raw_range_hits':rawhits,'movw_movt_candidates':synth,'PC_literal_candidates':lits}
(a.output/'candidates.json').write_text(json.dumps(candidates,indent=2)+'\n')
report={'passed_static_checks':True,'ELF_fixture_cases':fixtures(),'hardware_access':False,'native_build':False,'emulation':False,'input_stages':identities,'runtime_tag_file_sha256':hashlib.sha256((a.stock/'fastboot-tag-evidence.json').read_bytes()).hexdigest(),'source_listing_sha256':hashlib.sha256((a.stock/'appsboot.dis').read_bytes()).hexdigest(),'ABL_positive_display_evidence':{'MDSS_GDSCR_PA':'0x0184d078','literal_load':hex(load.address),'stores':['0x8f6026d4','0x8f602710'],'call_edges':[{'site':hex(s),'target':hex(t)} for s,t in calls],'named_clock_table':clocktable,'mapped_windows':window_records},'candidate_summary':{n:{k:len(v) for k,v in x.items()} for n,x in candidates.items()},'scan_coverage':stats,'vidc_range_source_sha256':hashlib.sha256(vidc_file.read_bytes()).hexdigest(),'vidc_register_range':[hex(vidc_base),hex(vidc_base+vidc_size)],'verified_no_prior_use_contract':False,'limits':['SBL is stripped and code/data/ARM/Thumb boundaries are not fully recovered.','Raw binary and embedded tables are not executed-access evidence.','Linear scans do not cover arbitrary arithmetic/register-indirect addresses or indirect call reachability.','Named ABL display dependencies are MDSS/DSI; this does not prove no Venus use anywhere else.','Secure ROM/TZ/hypervisor, RPM and prior runtime are outside this bounded SBL/ABL audit.','No binary update, signatures changed or firmware executed.']}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report['candidate_summary']));print('Mapped ABL MDSS display access and33 clock entries PASS; no-prior-use contract remains unverified')
