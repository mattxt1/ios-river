#!/usr/bin/env python3
from pathlib import Path
import argparse,hashlib,json
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('output',type=Path);a=p.parse_args();names=['smb5-reg.h','smb5-lib.c','smb5-lib.h','qpnp-smb5.c','pmi632.dtsi','qg-util.c','qg-util.h','qg-reg.h','qg-core.h','qpnp-qg.c','qpnp-adc-voltage.c','qpnp-adc-common.c','qpnp-adc.h'];names+=['moto-sdm632-river.config','moto-msm8953.config','moto-msm8953_64.config','msm8953_defconfig','msm8953-perf_defconfig','drivers_power_supply_qcom_Kconfig','arch_arm64_boot_dts_qcom_sdm632-river-common-overlay.dtsi','qg-batterydata-jg30-atl-3000mah.dtsi','qg-batterydata-jg30-scud-3000mah.dtsi'];paths=[a.stock/n for n in names];t={p.name:p.read_text() for p in paths}
assert 'if (chip->battery_missing) {\n\t\t*temp = 250;' in t['qg-util.c'] and 'CONFIG_BAT_TEMP_30K_PULL' in t['qg-util.c']
assert 'qpnp_vadc_read(chip->vadc_dev, VADC_BAT_THERM_PU1' in t['qg-util.c'] and 'VADC_BAT_THERM_PU2' in t['qg-util.c']
assert 'qg_get_battery_temp(chip, &pval->intval)' in t['qpnp-qg.c'] and 'QG_STATUS1_REG, &reg, 1' in t['qpnp-qg.c']
assert 'smblib_read(chg, BATIF_BASE + INT_RT_STS_OFFSET' in t['smb5-lib.c']
assert 'qpnp_vadc_hc_configure(vadc, &amux_prop)' in t['qpnp-adc-voltage.c'] and 'buf[5] |= QPNP_VADC_HC1_CONV_REQ_START' in t['qpnp-adc-voltage.c'] and 'qpnp_vadc_enable(vadc, false)' in t['qpnp-adc-voltage.c']
assert 'chg->pd_not_supported = true' in t['qpnp-smb5.c'] and 'VADC_USB_IN_I_PM5' in t['qpnp-smb5.c']
assert 'smblib_read(chg, TYPE_C_SNK_STATUS_REG' in t['smb5-lib.c'] and 'smblib_read(chg, APSD_STATUS_REG' in t['smb5-lib.c'] and 'smblib_read(chg, APSD_RESULT_STATUS_REG' in t['smb5-lib.c']
assert 'smblib_read(chg, param->reg, &val_raw)' in t['smb5-lib.c'] and '*val_u = val_raw * param->step_u + param->min_u' in t['smb5-lib.c']
assert 'CONFIG_BAT_TEMP_100K_PU_B4250K=y' in t['moto-sdm632-river.config']
fragments=[n for n in names if n.endswith('.config') or n.endswith('defconfig')]
assert not any('CONFIG_BAT_TEMP_30K_PULL=' in t[n] for n in fragments)
assert 'default y' not in t['drivers_power_supply_qcom_Kconfig'].split('config BAT_TEMP_30K_PULL',1)[1].split('config ',1)[0]
for name,label in [('qg-batterydata-jg30-atl-3000mah.dtsi','JG30-ATL-3000mah'),('qg-batterydata-jg30-scud-3000mah.dtsi','JG30-SCUD-3000mah')]:
 assert 'qcom,batt-id-kohm = <82>' in t[name] and 'qcom,battery-therm-kohm = <100>' in t[name] and 'qcom,battery-beta = <4250>' in t[name] and label in t[name]
assert 'chip->batt_id_ohm / 1000, NULL' in t['qpnp-qg.c'] and 'val.intval / 1000, NULL' in t['smb5-lib.c']
m={'stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','provenance':'coordinator supplied exact immutable commit','source_checks_passed':True,'source_default_100k_supported':True,'final_merged_config_verified':False,'installed_pack_profile_identified':False,'profile_selector_tie_policy_resolved':False,'hardware_access':False,'build':False,'fresh_temperature_conversion_passive':False,'actual_input_current_getter_passive':False,'presence_status_passive':True,'current_limit_status_is_current_measurement':False,'safe_to_enable_charging':False,'source_files':{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}}
assert not a.output.exists();a.output.write_text(json.dumps(m,indent=2));print(len(paths),'exact-source files pinned; passive/active/config/profile anchors PASS')
