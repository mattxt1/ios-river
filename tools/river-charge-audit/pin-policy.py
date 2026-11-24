#!/usr/bin/env python3
"""Offline exact-source policy checks. Does not implement a charger driver."""
from pathlib import Path
import argparse,hashlib,json,re
p=argparse.ArgumentParser();p.add_argument('stock',type=Path);p.add_argument('xnu',type=Path);p.add_argument('output',type=Path);a=p.parse_args();files={n:a.stock/n for n in ['smb5-reg.h','smb5-lib.c','smb5-lib.h','qpnp-smb5.c','pmi632.dtsi','sdm632-moto-common-overlay.dtsi']};texts={n:p.read_text() for n,p in files.items()};reg=texts['smb5-reg.h'];lib=texts['smb5-lib.c'];driver=texts['qpnp-smb5.c'];xnu=a.xnu/'bsd/dev/sweet_keys.c';river=xnu.read_text()
assert '#define CHARGING_ENABLE_CMD_BIT\t\t\tBIT(0)' in reg and 'DISABLE_CHARGE,' in reg
assert re.findall(r'#define CHARGER_ERROR_STATUS_\w+\s+BIT\((\d+)\)',reg)==['1'],'Additional error bits require decoder review'
assert 'chg_disable ? 0 : CHARGING_ENABLE_CMD_BIT' in lib and 'create_votable("CHG_DISABLE", VOTE_SET_ANY' in lib
assert 'vote(chip->chg_disable_votable, HEARTBEAT_VOTER,\n\t     (target_fcc < 0), 0);' in lib
start=driver.index('val = (ilog2(chip->dt.wd_bark_time');end=driver.index('/* set termination current',start);watchdog=driver[start:end];assert 'val |= BITE_WDOG_TIMEOUT_8S;' in watchdog and 'BITE_WDOG_DISABLE_CHARGING_CFG_BIT |' in watchdog and ',\n\t\t\tval);' in watchdog
assert not re.search(r'val\s*\|=\s*BITE_WDOG_DISABLE_CHARGING_CFG_BIT',watchdog)
assert 'smblib_configure_wdog(chg,\n\t\t\tchg->step_chg_enabled || chg->sw_jeita_enabled)' in driver
assert 'smblib_write(chg, BARK_BITE_WDOG_PET_REG, BARK_BITE_WDOG_PET_BIT)' in lib
assert 'sample.capable = sample.external && input && !blocked && (sample.command & 1u);' in river
assert 'sample.charging = sample.capable && (sample.modes & 7u) && sample.state >= 1u && sample.state <= 4u;' in river
report={'immutable_stock_commit':'18d8f30408af1e77a1c5bb15e422c97a2b54d0c1','source_supplied_by':'coordinator downloaded exact commit','source_checks_passed':True,'command_clear_explains_river_capable_false':True,'status2_error_0x8_defined':False,'stock_watchdog_init_clears_bite_disables_charge':True,'stock_disable_vote_is_aggregated':True,'disable_actor_attributed':False,'watchdog_cause_attributed':False,'pmic_writes':False,'build':False,'device_access':False,'files':{str(path):hashlib.sha256(path.read_bytes()).hexdigest() for path in [*files.values(),xnu]}}
assert not a.output.exists();a.output.write_text(json.dumps(report,indent=2));print('Exact stock/River policy assertions passed; no causal attribution')
