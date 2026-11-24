#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
names=['qpnp-revid.c','qpnp-revid.h','pmi632.dtsi','smb5-reg.h','smb5-lib.c','qpnp-smb5.c','qpnp-qg.c','qg-reg.h'];paths=[a.stock/n for n in names];t={p.name:p.read_text() for p in paths}
assert re.search(r'#define\s+PMIC_PERIPHERAL_TYPE\s+0x51',t['qpnp-revid.c']) and re.search(r'#define\s+PMI632_SUBTYPE\s+0x25',t['qpnp-revid.h'])
assert 'qcom,pmi632@2' in t['pmi632.dtsi'] and 'reg = <0x2 SPMI_USID>' in t['pmi632.dtsi']
sid2=t['pmi632.dtsi'].split('qcom,pmi632@2 {',1)[1].split('qcom,pmi632@3',1)[0]
for addr in ['100','1000','1100','1200','1300','1500','4800']:assert 'reg = <0x'+addr+' 0x100>' in sid2
for name,base,off in [('BATTERY_CHARGER_STATUS_1_REG','CHGR',6),('CHARGING_ENABLE_CMD_REG','CHGR',0x42),('JEITA_EN_CFG_REG','CHGR',0x90),('ICL_STATUS_REG','DCDC',7),('ICL_MAX_STATUS_REG','DCDC',6),('POWER_PATH_STATUS_REG','DCDC',0xb),('APSD_STATUS_REG','USBIN',7),('APSD_RESULT_STATUS_REG','USBIN',8),('USBIN_CURRENT_LIMIT_CFG_REG','USBIN',0x70),('TYPE_C_SNK_STATUS_REG','TYPEC',6),('TYPE_C_MISC_STATUS_REG','TYPEC',0xb)]:
 assert re.search(r'#define\s+'+name+r'\s+\('+base+r'_BASE\s*\+\s*0x0*'+format(off,'x')+r'\)',t['smb5-reg.h'],re.I),name
for name,base in [('CHGR',0x1000),('DCDC',0x1100),('BATIF',0x1200),('USBIN',0x1300),('TYPEC',0x1500)]:assert re.search(r'#define\s+'+name+r'_BASE\s+0x'+format(base,'x'),t['smb5-reg.h'],re.I)
assert re.search(r'#define\s+INT_RT_STS_OFFSET\s+0x10',t['smb5-reg.h'])
assert re.search(r'#define\s+QG_STATUS1_REG\s+0x08',t['qg-reg.h'])
assert 'qg_read(chip, chip->qg_base + QG_STATUS1_REG, &reg, 1)' in t['qpnp-qg.c']
lib=t['smb5-lib.c']
for reg,var in [('BATIF_BASE + INT_RT_STS_OFFSET','stat'),('TYPE_C_MISC_STATUS_REG','stat'),('TYPE_C_SNK_STATUS_REG','stat'),('APSD_STATUS_REG','apsd_stat'),('APSD_RESULT_STATUS_REG','stat')]:assert 'smblib_read(chg, '+reg+', &'+var+')' in lib
assert 'smblib_read(chg, param->reg, &val_raw)' in lib
assert 'smblib_masked_write(chg, JEITA_EN_CFG_REG, mask,' in lib and 'return regmap_update_bits(chg->regmap, addr, mask, val);' in lib
for name in ['usb_icl','icl_stat','icl_max_stat']:assert re.search(r'\.'+name+r'\s*=\s*\{',t['qpnp-smb5.c'])
report={'passed':True,'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','fixed_ppids':[0x201,0x210,0x211,0x212,0x213,0x215,0x248],'read_only_proof':'stock plain-read getters/parameter reads; JEITA passive config RMW; existing context bracket allowlist','hardware_access':False,'temperature_route':'not provided by these fixed status/config reads','files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
assert not a.output.exists();a.output.write_text(json.dumps(report,indent=2)+'\n');print('Exact SID/bank/register/passive-getter proof PASS')
