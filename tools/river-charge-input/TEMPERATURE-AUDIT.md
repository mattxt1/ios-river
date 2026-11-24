# Implemented temperature route audit

Reviewed the exact0377-derived River patch series and existing offline candidates. No implemented, qualified source of genuine battery thermistor temperature was identified.

- `xnu/patches/0062-sweet-touch-power-battery.patch` publishes `Temperature=2500` and `SweetBatteryTemperatureEstimated=true`. `0267-river-battery-jg30-power-source.patch` retains the constant while adding actual River voltage/current sampling. This property cannot supply genuine temperature to a safety owner.
- `0346-river-charger-observation-validity.patch` reads CHGR+0d and publishes `RiverChargerTemperatureStatus`. Those bits are raw hot/cold/status flags, not a calibrated pack temperature conversion. Clear flags alone do not establish a safe pack temperature.
- The pure `tools/river-thermistor` converter implements conditional scale17 HC100K B4250 arithmetic, but has no collector. `tools/river-adc-model` leaves operational access unconditionally unavailable because ADC ownership, fresh completion/data association and rollback are unresolved. Neither supplies an implemented live temperature route.
- Exact stock QG temperature calls active VADC conversion unless it returns its missing-battery25C fallback; that fallback is excluded. The stock route is not a currently implemented River sensor owner. ADC DATA reads alone cannot replace channel/configuration/completion/calibration/path qualification.
- The new passive snapshot reads presence and JEITA configuration only; it explicitly reports `temperature_measured=0`. It performs no ADC access.

The cached MISC watchdog bite-disable mismatch identifies configuration differing from stock initialization; it is neither genuine thermistor evidence nor proof of a watchdog event. It provides no permission to enable charging. The new candidate makes presence/source/limit attribution concrete while leaving the temperature and charge-policy ownership requirements unresolved.

Scope: source/patch audit, not independent inspection of a currently executing binary or a new device observation. No native build or device access was used. Relevant patch and candidate hashes are recorded in the handoff manifest.
