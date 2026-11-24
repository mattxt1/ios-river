# Overnight no-charge attribution: exact0377 and stock River policy

Coordinator reports unchanged0377 overnight on an Apple30W USB-C brick, not a
Mac. Fresh Wi-Fi endpoint:3685mV/0mA/external1/charging0/full0/SOC8/capable0,
path0x95/state7/error0x8/temp0/modes0x80/command0. Six later Mac baseline samples
reproduce state7/command0 at3684–3686mV/0mA. The Mac reproduces the observation;
it was not the overnight source. Coordinator owns the live brick/cable comparison.
This offline task performed no PMIC write, build, device/camera or user action.

## Exact reporting path

river_battery_observe in exact0377sweet_keys.c serializes observation with
ri_power_busy, reads through existing observer transactions, and rejects changing
power-path/state brackets. It reads SID2PPID0x210 CHGR+06state,+07error,+0dtemperature,
+0bmodes,+42command; SID2PPID0x211DCDC+0bpath; QGVI is read as a burst. This is a
consistent endpoint, not a causal trace or freeze of all ADC/PMIC state.

| Field | Source-qualified interpretation | Cannot establish |
| --- | --- | --- |
| path0x95 | bit0valid input, bit4USB in use; bit6USB suspend clear; bit3DC use clear. River external/input predicates pass. Other bits remain raw. | Negotiated PDcontract, actual current limit, cable health, adequate charge current or which host originally configured hardware. |
| command0 | CHARGING_ENABLE_CMD bit0 clear. This directly makes River capablefalse even when its known source/temperature/overvoltage tests pass. | Who cleared it, firmware versus PMIC latch, a present Linux vote, or that setting it is safe. |
| state7 | Stock enumDISABLE_CHARGE, consistent with commandclear. | A request to force charging on; this is state, not a remedy. |
| modes0x80 | Stockdefined active mode bits2/1/0 allclear. Bit7 is not decoded by the available definition. | A particular fault name or supported bypass. |
| error0x8 | Stockstatus2defines BAT_OV only atbit1, which isclear here. Bit3 is not named by this exact source. Preserve raw0x8 as unexplained. | Watchdog/safety-timer expiry, an innocuous flag, or safe enable. |
| temp_status0 | No defined hard or soft JEITA status flags are set at that endpoint. | Actual calibrated battery/die/connector temperature, thermistor validity or correct profile/thermal policy. |
|0mA/SOC8| Validzero is intentionally accepted by the gauge code; SOC is a voltage/currentestimate, not learnedcapacity. | Continuous overnight integration, exact remainingcapacity or all load flows. |

The reporting logic correctly retains notcharging. Earlier patch0291 removed
charge-enable writes from battery observation; reading the battery is not a
charger policy. Clearenable is therefore an outstanding hardware-policy problem,
not evidence that the current display gauge should call itself charging.

## Exact immutable Motorola policy, not generic Lineage assumptions

Coordinator supplied six files from immutable Motorola commit
18d8f30408af1e77a1c5bb15e422c97a2b54d0c1 under the November24charger-source folder.
source-policy.json pins all hashes and checks the relevant paths. Historical
Nov12LineageSMB5 sources were used only to locate concepts; exactMotorola sources
now establish the following contracts.

- smb5-lib.c::smblib_chg_disable_vote_callback maps the aggregatedCHG_DISABLE
  VOTE_SET_ANY result to commandbit0 (disable=>0). It has factory-mode handling.
  qpnp-smb5.c also supplies aUSER disable vote. Thermal, debugboard and MMI
  heartbeat/step policy feed safety decisions. Linux in-memory vote names do not
  survive as a queryable policy table on River merely because the PMIC state does.
- The MMI heartbeat reads batterytemperature/current/voltage/SOC, selects configured
  zones and steps, honors charging-limit/demo/factory decisions, then computesFV,
  FCC and USBinput votes. STOP/FULL set negativeFCC and hence a disable vote.
  Zone flags alone are not the temperature/profile supervision loop.
- ExactRiveroverlay&pmi632_charger sets FCCmax3A,FVmax4.4V,USBICL3A,iterm146mA,
  thermal-mitigation levels3000..300 and five MMI temperature-zone tuples. It selects
  JG30ATL/SCUD profiles and enables charging-limit properties75/60. Common overlay
  adds dual-role support/auto-rechargeSOC99. These are driver inputs, not blanket
  permission to program3A or4.4V from River, and a75%limit does not explain an8%
  estimate without the actual active policy state/profile/temperature.
- Stockqpnp-smb5.c watchdog initialization explicitly clears
  BITE_WDOG_DISABLE_CHARGING_CFG_BIT in MISC+53 while configuring timeouts. It then
  enables watchdog behavior through smblib_configure_wdog conditional on software
  step-charging orSWJEITA. The barkhandler petsMISC+43. This makes a missing-River-
  watchdog-supervisor hypothesis plausible only if observed inheritedsettings
  differ; it is not proof of watchdog causality. It is incorrect to claim that
  this stock code intentionally enables watchdog-bite-disable charging.

Unknownerror0x8 is the same unresolved bit even in the exactMotorolaregheader.
Do not rename it as a safety-timer event based on a similar Qualcomm part.

## Smallest read-only discriminator

First use coordinator's existing cable/brick endpoints plus the existing bounded
charge sample identity/status read, not a new enable control. Sameboot/type/subtype,
CHGRstate/error/modes/temp/command andDCDCpath distinguish source detection from
charger-enable state. If command/state remain0/7 across both supplies, that
weakens a Mac-only power-budget explanation, without identifying the disabling
actor. A command transition on cable replug establishes a hardware/firmware
transition, not permission to mimic it in software.

The smallest additional source-qualified configuration discriminator is one
MISCidentity and watchdog-configuration snapshot: SID2/PPID0x216, subtype/type at
+05/+04, WD_CFG+51 andSNARL_BARK_BITE_WD_CFG+53, alongside the existing bracketed
CHGRcommand/state/path. In the exactheader, WD_CFGbit1 enables onplugin,bit6 barkIRQ,
bit7 watchdogAFP; MISC+53bit7 selects bite-disables-charge. Report allrawbits.
A setbite-disable bit would show divergence from the stockinitialization intent;
a clearbit weakens that specific hypothesis. Neither proves an actual expiry or
who clearedcommandbit0. Do not pet+43, clearinterruptlatches, rerunAPSD/AICL or
change watchdogconfiguration to collect this evidence.

This is a proposed boundedread plan, not a built/live diagnostic. Implement only
through a reviewed existingSPMIobserver owner with exactPMI632identity, serialization
and boundederrorhandling; no rawuserspacePMIC access. The existingri_power_busy/
controller gate andpoison behavior must remain intact. A firmware/otherEE agent
can still act concurrently; bracketedreads cannot impose globalPMIC ownership.
Unknown subtype or missing mapping rejects the snapshot. Any freshpass must
explicitly distinguish read-observer command-register traffic fromPMICcontrolwrites.
No new register-read code was installed or built in this task.

## Defensible supervised driver design boundary

A driver should be an explicit owner/lifecycle, not enablebit-on-as-a-side-effect.
Before an opt-in controlled write design can be approved it needs validatedactual
batterytemperature/thermistorpresence, correctJG30profile, voltage/currentaccuracy,
sourceclassification/negotiatedinputbudget, connector/diethermal state and hardware
limit/safety-timer configuration. Everyunknownerror orstale/missing input must
block an enable decision. No currentmeasurement/profilelimit is inferred solely
fromSOC8,temperatureflags0 or chargernameplate30W.

A defensibledesign would separate Observe->Validated->Armed->SupervisedCharging
from Stop/Fault, aggregate all disable reasons with deny precedence, preserve
hardware JEITA/OV/safety limits, bound current/voltage to actualprofile/source
constraints and record before/after control values. Explicit coordinator consent
would arm only a bounded supervisedsession after knownhealthyinputs; stalehealth,
thermal/cablechange/error/ownershiploss stops undera reviewedhardwarestopcontract.
Disable/restore behavior itself must be proven for concurrentfirmware/EE ownership,
not assumedsafe from a savedregistervalue. Watchdog handling must matchthe chosen
policy; neither indiscriminatepetting nor disablingprotections is acceptable.
A fullnativepolicyport andfault/lifecyclefixtures precede anyovernight/unattendeduse.
No suchwriteengine is justified or implemented by the present observations.

## Offline tools and fixtures

decode.py accepts one saved River snapshot, replays its exact external/input/
knownblocker/enable/mode/state boolean rules, and identifies whycapablefalse. It
always reports disable_actor_attributed=false andcharging_safe_to_enable=false.
1733 fixtures cover state/path/temp/error/modes/command combinations and malformed/
inconsistentinput. They are Pythonsourcefixtures, not a newnativebuild orhardware
claim. pin-policy.py verifies exactstock/River code anchors andhashes, including
aggregateddisable, undefinederrorbit3 andwatchdogbite-clear initialization.
