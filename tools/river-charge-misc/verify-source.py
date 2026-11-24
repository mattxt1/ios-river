#!/usr/bin/env python3
"""Pin exact immutable stock proof for passive diagnostic allowlist."""
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args();names=['qpnp-revid.c','qpnp-revid.h','qpnp-smb5.c','smb5-lib.c','smb5-reg.h','pmi632.dtsi'];paths=[a.stock/n for n in names];t={p.name:p.read_text() for p in paths}
assert re.search(r'#define\s+PMIC_PERIPHERAL_TYPE\s+0x51',t['qpnp-revid.c'])
assert re.search(r'#define\s+REVID_TYPE\s+0x4\b',t['qpnp-revid.c']) and re.search(r'#define\s+REVID_SUBTYPE\s+0x5\b',t['qpnp-revid.c'])
assert 'pmic_type != PMIC_PERIPHERAL_TYPE' in t['qpnp-revid.c'] and re.search(r'#define\s+PMI632_SUBTYPE\s+0x25',t['qpnp-revid.h'])
assert 'case PMI632_SUBTYPE:' in t['qpnp-smb5.c']
assert re.search(r'qcom,pmi632@2\s*\{\s*compatible = "qcom,spmi-pmic";\s*reg = <0x2 SPMI_USID>',t['pmi632.dtsi'])
assert 'pmi632_revid: qcom,revid@100' in t['pmi632.dtsi'] and 'reg = <0x100 0x100>' in t['pmi632.dtsi']
assert 'qcom,misc@1600' in t['pmi632.dtsi'] and '<0x2 0x16 0x0 IRQ_TYPE_EDGE_RISING>' in t['pmi632.dtsi']
assert re.search(r'#define\s+MISC_BASE\s+0x1600',t['smb5-reg.h'])
for name,offset in [('PERPH_TYPE_OFFSET','04'),('PERPH_SUBTYPE_OFFSET','05')]:assert re.search(r'#define\s+'+name+r'\s+0x'+offset,t['smb5-reg.h'])
assert '#define WD_CFG_REG' in t['smb5-reg.h'] and '(MISC_BASE + 0x51)' in t['smb5-reg.h']
assert '(MISC_BASE + 0x53)' in t['smb5-reg.h'] and 'return regmap_update_bits(chg->regmap, addr, mask, val);' in t['smb5-lib.c']
assert 'smblib_masked_write(chg, WD_CFG_REG,' in t['smb5-lib.c'] and 'smblib_masked_write(chg, SNARL_BARK_BITE_WD_CFG_REG,' in t['qpnp-smb5.c']
report={'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','supplied_provenance':'coordinator downloaded exact commit','source_proof_passed':True,'revid_ppid':0x201,'revid_type':0x51,'revid_chip_subtype':0x25,'misc_ppid':0x216,'misc_peripheral_type_subtype':'reported raw; not equated to REVID identity','misc_read_allowlist':[4,5,0x51,0x53],'passive_config_proof':'exact stock regmap_update_bits read-modify-write on WD_CFG and SNARL_BARK_BITE; no event/clear/pet register included','device_access':False,'pmic_writes':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
assert not a.output.exists();a.output.write_text(json.dumps(report,indent=2));print('Exact REVID/bank/passive allowlist proof PASS')
