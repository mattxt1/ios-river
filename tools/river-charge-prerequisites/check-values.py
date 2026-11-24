#!/usr/bin/env python3
from pathlib import Path
import argparse,re,json,hashlib
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args();names=['qpnp-smb5.c','smb5-reg.h','smb5-lib.c','qpnp-adc.h','qpnp-adc-voltage.c','qpnp-adc-common.c','qg-util.c','pmi632.dtsi'];paths=[a.stock/n for n in names];t={p.name:p.read_text() for p in paths};table=t['qpnp-smb5.c'].split('static struct smb_params smb5_pmi632_params = {',1)[1].split('\n};',1)[0]
for field,reg in [('usb_icl','USBIN_CURRENT_LIMIT_CFG_REG'),('icl_stat','ICL_STATUS_REG'),('icl_max_stat','ICL_MAX_STATUS_REG')]:
 body=re.search(r'\.'+field+r'\s*=\s*\{(.*?)\}',table,re.S)[1]
 assert re.search(r'\.reg\s*=\s*'+reg,body) and re.search(r'\.min_u\s*=\s*0\s*,',body) and re.search(r'\.max_u\s*=\s*3000000\s*,',body) and re.search(r'\.step_u\s*=\s*50000\s*,',body)
for name,bit in [('BAT_TERMINAL_MISSING_RT_STS_BIT',5),('BAT_THERM_OR_ID_MISSING_RT_STS_BIT',4),('CC_ATTACHED_BIT',0),('SNK_SRC_MODE_BIT',6),('TYPEC_VBUS_ERROR_STATUS_BIT',4),('SNK_RP_STD_BIT',3),('SNK_RP_1P5_BIT',2),('SNK_RP_3P0_BIT',1),('SNK_RP_SHORT_BIT',0),('APSD_DTC_STATUS_DONE_BIT',0)]:assert re.search(r'#define\s+'+name+r'\s+BIT\('+str(bit)+r'\)',t['smb5-reg.h'])
assert 'SCALE_PMI_CHG_TEMP = 16,\n\tSCALE_BATT_THERM_TEMP,' in t['qpnp-adc.h'] and '[SCALE_BATT_THERM_TEMP] = {qpnp_adc_batt_therm}' in t['qpnp-adc-voltage.c']
assert 'adcmap_batt_therm,' in t['qpnp-adc-common.c'] and 'CONFIG_BAT_TEMP_100K_PU_B4250K' in t['qpnp-adc-common.c']
m={'source_checks_passed':True,'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','source_backed_limit_uA_step':50000,'source_backed_limit_uA_range':[0,3000000],'temperature_conversion_implemented':False,'hardware_access':False,'files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}};assert not a.output.exists();a.output.write_text(json.dumps(m,indent=2));print('Exact bit/parameter/temperature-selector anchors pass')
