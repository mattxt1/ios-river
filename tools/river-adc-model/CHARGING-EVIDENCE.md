# Coordinator-reported live snapshot, November24

The coordinator reports that the immutable-cache diagnostic returned the first snapshot twice byte-identically, with helper cleanup. This worker performed no device access and has not independently collected the raw transport log.

Reported identity: PMI632 verified, MISC type raw2/subtype raw0x86; `wd_cfg=0`, `snarl_bark_bite=0x8f`, `power_path=0x95`, raw state0x47, command0. Subsequent voltage3.664V, reported current0mA, SOC estimate6%. The raw state includes flags; its low state bits indicate7. Preserve the raw byte; do not equate0x47 numerically with a new state enum.

Exact `smb5-reg.h` defines MISC+53 bit7 as BITE_WDOG_DISABLE_CHARGING_CFG_BIT, so that policy bit is set. `qpnp-smb5.c` initialization explicitly clears it when writing the timeout fields. This differs from stock initialized configuration. It does not identify which actor or event disabled charging.

MISC+51=0 has WATCHDOG_TRIGGER_AFP_EN bit7, BARK_WDOG_INT_EN bit6 and WDOG_TIMER_EN_ON_PLUGIN bit1 clear. No active expiry, historical bite, watchdog running state, or causal link to the cleared charge command follows from this configuration snapshot. The bite-disable configuration bit alone is not proof of an expired watchdog. Command0 establishes that the observed charge-enable bit is clear, not why.

These findings do not establish battery temperature, physical pack health, source budget, charging authorization, ADC ownership or a safe enable/clear/pet action. No charging-policy write is implemented.
