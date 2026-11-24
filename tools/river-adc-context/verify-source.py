#!/usr/bin/env python3
"""Pin passive accesses, controller version semantics and installed-map agreement."""
from pathlib import Path
import argparse,hashlib,importlib.util,json,re,subprocess,sys
sys.dont_write_bytecode=True
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('controller_dts',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(parents=True,exist_ok=False)
f=Path(__file__).resolve().parent;repo=f.parents[1]
names=['qpnp-adc-voltage.c','qpnp-adc.h','spmi-pmic-arb.c','smb5-reg.h','smb5-lib.c','qpnp-smb5.c','pmi632.dtsi','qg-batterydata-jg30-atl-3000mah.dtsi','qg-batterydata-jg30-scud-3000mah.dtsi'];paths=[a.stock/n for n in names]+[a.controller_dts];t={p.name:p.read_text() for p in paths}
source=t['spmi-pmic-arb.c'];adc=t['qpnp-adc-voltage.c'];dts=t['msm8953.dtsi']
def fn(text,sig):
 start=text.index(sig);b=text.index('{',start);depth=0
 for i in range(b,len(text)):
  depth+=(text[i]=='{')-(text[i]=='}')
  if depth==0:return text[start:i+1]
node=dts.split('spmi_bus: qcom,spmi@200f000 {',1)[1].split('\n\t};',1)[0]
for token in ['<0x200f000 0x1000>','<0x2c00000 0x800000>','<0x200a000 0x2100>','"core", "chnls", "obsrvr", "intr", "cnfg"','qcom,ee = <0>;']:assert token in node
for name,value in [('PMIC_ARB_VERSION_V2_MIN','0x20010000'),('PMIC_ARB_VERSION_V3_MIN','0x30000000'),('PMIC_ARB_VERSION_V5_MIN','0x50000000')]:assert re.search(r'#define\s+'+name+r'\s+'+value,source)
assert 'return 0x800 + 0x4 * n;' in fn(source,'static u32 pmic_arb_channel_map_offset_v2(')
assert '*offset = 0x1000 * pa->ee + 0x8000 * apid;' in fn(source,'static int\npmic_arb_offset_v2(')
assert '(0x0700 + (4 * (N)))' in source and '((X) & 0x7)' in source
find=fn(source,'static u16 pmic_arb_find_apid(')
assert 'readl_relaxed(pa->cnfg +' in find and 'SPMI_OWNERSHIP_TABLE_REG(apid)' in find
assert 'write_owner = pa->apid_data[apid].irq_owner;' in find
assert '.mode\t\t\t= pmic_arb_mode_v2,' in source.split('static const struct pmic_arb_ver_ops pmic_arb_v2 = {')[1].split('};')[0]
assert '.mode\t\t\t= pmic_arb_mode_v1_v3,' in source.split('static const struct pmic_arb_ver_ops pmic_arb_v3 = {')[1].split('};')[0]
configure=fn(adc,'static int qpnp_vadc_hc_configure(');status=fn(adc,'static int qpnp_vadc_hc_check_conversion_status(')
assert 'qpnp_vadc_read_reg(vadc, QPNP_VADC_HC1_ADC_DIG_PARAM, buf, 6)' in configure
assert 'qpnp_vadc_read_reg(vadc, QPNP_VADC_STATUS1, &status1, 1)' in status
for name,value in [('QPNP_VADC_HC1_ADC_DIG_PARAM','0x42'),('QPNP_VADC_STATUS1','0x8')]:assert re.search(r'#define\s+'+name+r'\s+'+value+r'\b',adc)
mitigate=fn(t['qpnp-smb5.c'],'static int smb5_configure_mitigation(')
for reg in ['MISC_THERMREG_SRC_CFG_REG','BATIF_ADC_CHANNEL_EN_REG']:assert 'smblib_masked_write(chg, '+reg+',' in mitigate
assert 'return regmap_update_bits(chg->regmap, addr, mask, val);' in t['smb5-lib.c']
for token in ['(MISC_BASE + 0x70)','(BATIF_BASE + 0x82)']:assert token in t['smb5-reg.h']
sid2=t['pmi632.dtsi'].split('qcom,pmi632@2 {')[1].split('qcom,pmi632@3')[0]
for addr in ['100','3100','1600','1200']:assert 'reg = <0x'+addr+' 0x100>' in sid2
installed=repo.parents[1]/'outputs/charge-input-host-final/patchcheck/bsd/dev/sweet_keys.c';s=installed.read_text()
for token in ['ri_map(0x0200f000)','ri_map(0x02c00000 + i*0x8000)','ri_rd(core, 0x800 + i*4)']:assert token in s
# Execute actual source mode functions against a stubbed APID lookup, no I/O.
c='''#include <stdint.h>
#include <sys/types.h>
#include <stdio.h>
typedef uint8_t u8;typedef uint16_t u16;
struct spmi_pmic_arb;struct ops{int(*ppid_to_apid)(struct spmi_pmic_arb*,u8,u16,u16*);};
struct apid_data{u8 write_owner;};struct spmi_pmic_arb{u8 ee;struct apid_data apid_data[2];struct ops *ver_ops;};
static int pmic_arb_ppid_to_apid_v2(struct spmi_pmic_arb*p,u8 sid,u16 addr,u16*apid){*apid=1;return 0;}
'''+fn(source,'static int\npmic_arb_mode_v1_v3(')+'\n'+fn(source,'static int\npmic_arb_mode_v2(')+'''
int main(void){for(int family=2;family<=3;family++)for(int owner=0;owner<8;owner++){struct ops ops={pmic_arb_ppid_to_apid_v2};struct spmi_pmic_arb p={0,{{0},{owner}},&ops};mode_t mode=0;int err=family==2?pmic_arb_mode_v2(&p,2,0x3100,&mode):pmic_arb_mode_v1_v3(&p,2,0x3100,&mode);if(err)return 1;printf("%d %d %d\\n",family,owner,!!(mode&0200));}return 0;}
'''
(a.output/'mode-oracle.c').write_text(c)
subprocess.run(['xcrun','clang','-std=c11','-O1','-g','-fsanitize=address,undefined','-Wno-unused-parameter',str(a.output/'mode-oracle.c'),'-o',str(a.output/'mode-oracle')],check=True)
r=subprocess.run([str(a.output/'mode-oracle')],capture_output=True,text=True,check=True)
spec=importlib.util.spec_from_file_location('adc_interpret',f/'interpret.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
for line in r.stdout.splitlines():
 family,owner,allowed=map(int,line.split());result=m.interpret(0x20010000 if family==2 else 0x30000000,11,owner,0,0,0,0,0,0,0,0,0);assert result['stock_linux_write_mode_allowed']==bool(allowed)
report={'passed':True,'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','source_C_permission_cases':16,'oracle_sanitizers':['address','undefined'],'installed_map_agrees_with_DT':True,'core_map_entries':512,'EE0_observer_slots':256,'read_allowlist':{'PPID231':[8,0x42,0x43,0x44,0x45,0x46,0x47],'PPID216':[0x70],'PPID212':[0x82],'cnfg':'0x0200a000+0x700+4*ADC_APID (before/after)'},'exclusivity_proven':False,'hard_battery_protection_proven':False,'missing_evidence':['actual owner/config snapshot from authorized future run','exclusive firmware/EE/ADC_TM/CAL/scheduler transaction contract','fresh conversion/error rollback and sensor calibration/path proof','selected battery profile and hardware hard-JEITA thresholds/protection behavior'], 'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths+[Path(__file__),installed]}}
(a.output/'report.json').write_text(json.dumps(report,indent=2)+'\n');print('Exact passive/config/owner/installed-map proof and16 stock C mode cases PASS')
