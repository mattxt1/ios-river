# Real charging-policy prerequisites: exact River PMI632 source

Separate offline audit only. The passiveMISCcandidate, source/buildtree and0377
image were not edited. No device/camera/hardware action or native build occurred.
All stock code references below are coordinator-supplied immutableMotorola
18d8f30408af1e77a1c5bb15e422c97a2b54d0c1. Per-file hashes are in the local
prerequisite manifest. This shortlist is for later reviewed read-only diagnostics,
not authorization to map/read a peripheral or enable charging.

## Actual pack temperature and presence

StockSMB5batteryTEMP delegates to the BMS power_supply. The MMI heartbeat obtains
that BMS temperature and divides by10 for its zone-selection input. QG's BMS
TEMP property delegates to qg_get_battery_temp. That function has two distinct
paths: battery_missing returns250 (25C in this stockdeciCinterface) without anADC
read; otherwise qpnp_vadc_read performs a fresh thermistor measurement. Thus a
nominal25C BMS value without independent presence/freshness evidence is not safe
proof that the pack is25C.

The selected channel is VADC_BAT_THERM_PU1=0x2a under
CONFIG_BAT_TEMP_30K_PULL, otherwise VADC_BAT_THERM_PU2=0x4a. Exactpmi632.dtsi
provides bat_therm@4a ratiometric/scale-function17 andbat_therm_PU30@2a ratiometric/
scale-function24, with different pull-up models. Which compiledstock branch and
actual battery/pullup/calibration apply must be established, not guessed. The
ADC common scaling functions/tables supply conversions after calibration; this
audit implements no temperature conversion or new threshold.

The physicaltemperature path is active: qpnp_vadc_hc_read takes theADCmutex,
selects per-channel calibration/decimation/prescale/settle/averaging, calls
qpnp_vadc_hc_configure, sets channel/enable/conversion-request and waits forEOC.
Even qpnp_vadc_hc_read_data reads resultbytes then disablesADC. Reusing a getter
named"read" or reading DATA0/1 alone is not a freshpassive temperature diagnostic.
The last conversion could be stale or from another channel; sharedADC ownership
and completion/restore are prerequisites for any supported temperature owner.

Independent stockpresence paths:

- SMB5smblib_get_prop_batt_present passively readsBATIF+0x10 (INT_RT_STS) and
  requires bit5terminal-missing andbit4therm-or-ID-missing bothclear.
- QGis_battery_present passively readsQG_STATUS1+0x08 andtestsbit0. Its logging
  path can returnfalse afterreaderror; a future Riverdiagnostic must preserve
  the actual readfailure as indeterminate, not silently claimabsent.

Corroborate bothpresence endpoints, but disagreement/error blocks qualification.
Presence bits do not measure temperature or identify the pack. Stockbattery-ID
selection itself uses VADC_BAT_ID_PU2 andof_batterydata_get_best_profile; it is
also anactiveADC/profile-lookup path, not simply the displayedSOC or JG30label.

CurrentRiverSweetBattery setsBatteryInstalledtrue and publishes constant
Temperature2500 withSweetBatteryTemperatureEstimated=true. No actualthermistor
conversion feeds that property in exact0377. Neither that constant nor CHGRhot/
coldflags0 is a realpacktemperature input for a safetyowner.

## Actual source budget and Type-C path

ExactSMB5PMI632selection explicitlysets pd_not_supported=true. AnApple30WPDbrick
nameplate is not a negotiatedRiver30Wbudget. BaseVBUS/Rp/legacyUSBclassification,
inputlimits, cable and thermalpolicy still matter. Do not infer aPDcontract or
request elevatedvoltage from the brick label.

smblib_get_prop_typec_mode readsTYPE_C_MISC_STATUS to select localDFP/source versus
UFP/sink interpretation. Only when attached and in sink/UFP mode should the
SNKstatus low-nibbleRp class be interpreted. Exactswitch recognizesdefault,Rp1.5A,
Rp3A andshort/noncompliant. AnMMIHVDCPdisable condition can downgrade the cooked
SOURCE_HIGH result toMEDIUM; rawadvertisement is not the finalpolicy limit.

APSDclassification readsAPSD_STATUS, requiresDTCdone, thenreadsAPSD_RESULT_STATUS.
It uses exactmasked-resulttable matching andQCstate; do not maparbitrarymulti-bit
results to whichever chargerbit happens tobe set. A classification is not a
measurement of actualcurrent or proof of cable/thermalsafety.

PMI632's parameter table definesUSBinput-current-limit config andDCDCICLstatus
as raw*50000uA+0 with nominalrange0..3000000uA. These areconfigured/settledLIMITS,
not measuredinputcurrent. The rawgetter does not itselfclamp anunexpectedrawbyte;
the offline decoder reportsrangevalidity rather than treating valuesabove60 as
usablecurrent. Board3A ceilings are not permission to draw3A. The effective
stockbudget is constrained bymin-votedinputlimits/source andUSBenumeration,
APSD/Rp, thermal/demo/user/otherpolicy; currentLinuxin-memoryvotes do notexist as
queryablevalues insideRiver merely because relatedPMICconfiguration persists.

ActualUSBINPUT_CURRENT_NOW onPMI632 calls smb5_get_adc_data(USBIN_CURRENT), which
calls qpnp_vadc_read(VADC_USB_IN_I_PM5). USBVOLTAGEgettermoreover saves/writes/
restoresBATIF_ADC_CHANNEL_EN while sampling. Thesegetters havehardware writes
and areexcludedfrompassivescope. Usea qualifiedpassiveinlineUSBmeter asindependent
inputcurrent/voltagetelemetry ifcoordinatorauthorizes; it measuresinputpower,
notbatterychargecurrent orpackthermistor. River'sQGpackcurrent likewise doesnot
measuretheavailableUSBsourcebudget.

## Source-proven fixed passive register shortlist

Allbanksbelow areSID2 and require exactREVID/uniquehardwarePPIDattribution,
existingobserver/controllergate+poisonbehavior, fixedallowlistandboundedone-shot
readback. No arbitraryaddressqueries. Keepchargerpath/state/command andTypeC
attachment brackets; rejectchanges andpartialresults. Thesearefutureplans,
notinstalledcollectors. RTstatusreads below areprovenbystockplainreadgetters;
doNOTsubstitutetheinterruptlatchedclear/enable/commandregisters.

| Priority | Bank/offset | Passive source proof | Evidence and limit |
| --- | --- | --- | --- |
|1|BATIF PPID0x212,+0x10|smblib_get_prop_batt_present ->smblib_read(BATIF_BASE+INT_RT_STS_OFFSET)|bits5/4missing flags; not actualtemperature/profile.|
|1|QG PPID0x248,+0x08|QGis_battery_present ->qg_read(QG_STATUS1)|bit0present; preserveI/Oerror. Cross-checkBATIF.|
|1|TYPEC PPID0x215,+0x0b then+0x06|typecmode/ccorientation/ufpmode plain smblib_read|attached/source-role/Rpclassification; noCCrolewrite andnoPDinference.|
|1|USBIN PPID0x213,+0x07 and+0x08|smblib_get_apsd_result plainreads beforeclassification|APSDdone/result; doNOTrerunAPSD orclearIRQ.|
|2|DCDC PPID0x211,+0x07|PMI632icl_stat table ->smblib_get_charge_param ->smblib_read|settledinputLIMIT, raw50mAsteps; notactualcurrent.|
|2|USBIN PPID0x213,+0x70|PMI632usb_icl table andget_charge_param plainread|configuredinputLIMIT, notsourcecapability/actualcurrent.|
|2|DCDC PPID0x211,+0x06|PMI632icl_max_stat ->get_charge_param|maximumlimitstatuscontext, notthermistor oractualcurrent.|
|2|CHGR PPID0x210,+0x90|smblib_disable_hw_jeita usesregmap_update_bits, establishingreadableconfig|rawlow4soft-JEITAcompensationenablebits; notcompletehardJEITApolicy oractualtemperature.|

The full eight-row shortlist is10singlebytestatus/configreads beforeaddedbrackets/identity.
A reviewer mayselecta smallerfixedsubsetratherthanextendinganunboundedPMICsurvey.
Bankavailability,sideeffects,latencyandcontrollerownershipmuststillbequalified
onexacthardware. ThisdocumentdoesnotmakeanewlivePMICmapping/readauthorization.

## JEITA prerequisites a future owner must preserve

TheexactDTSenablessoftwareJEITAandstepcharging andsetsdie/connectorhardware
mitigationinputs. StockinitializationdisableshardwareSOFTJEITAcompensationbits
whenSWJEITAisenabled andconfigureswatchdogbasedonSWJEITA/steprequirements.
ThisisnotproofthatRiverhasanactivesoftwareJEITAowner orproofallhardprotections
aredisabled. AclearJEITAconfigregistermustbeinterpretedwithactualsensor/profile/
softwarelifecyclestate. DoNOTcopythestockdisable-hardwareconfigurationwithout
itsreplacementsoftwareowner.

A supportedfutureownerneeds:independentpackpresence;calibratedfreshbatterytemp
withcorrectpullupchannelanderrorpolicy;confirmedbattery-ID/profile;die/connector
thermals;sourceclassificationandconservativeeffectivebudget;validpackVI;known
watchdog/JEITA/safetytimerstate;exclusiveconversion/controlownershipwithbounded
restore/stoponstaleinputs. Out-of-rangeorunknownflags/missingconversion/profile
blocksanyenabledecision. MMIzone/thresholdvaluesarestockprofileinputs; thisaudit
addsnosafetythresholdsanddoesnotimplementorapproveacharge-enableengine.

## Concrete next progress if MISC is inconclusive

Thefirstpassivereadsubsetcanseparatepackmissing/therm-IDfaultfromanintactpack,
andseparateCC/APSDclassificationfromaconfiguredzero/limitedinputbudget. Itcannot
proveactualtemp orsourcecurrent. Atruefreshpacktemperaturepathrequiresaseparately
reviewedminimalVADCownerwithcalibration/channel/settle/EOC/read/restoreandfailure
semantics;thatnecessarilyintroduceshardwareconfigurationwritesandisoutsidethis
readonlyrequest. AlternativelyuseanexistingprovennativeADCownerifoneactually
exists—currentRiverestimatedTemperatureisnotone. Anexternalcalibratedpacksensor
couldcross-checkfreshmeasurementsbutmustnotbereplacedbycamera/casetemperature.
Theofflineevidencedecoder+2319fixturespreserveallunknownqualificationflags.
Exactsource/config/profilehashes and selectoranchors are pinned separately.
