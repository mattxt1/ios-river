# Pure reported-prerequisite validation component

validate.py accepts schema1 data only, no hardware handles, callbacks, paths to
register maps or control operations. It uses standard-library data types, reports
explicit states and raisesValueError on malformed input (not assert-only checks).
Candidate/kernel/build files were not changed. No ADC or PMIC call is implemented.

The schema has context(identity=verified/unavailable/indeterminate,stable=true/
false/null) and exactly the fixedten register names. Each reading is either
{state:reported,raw:onebyte}, {state:unavailable,reason:knownreason}, or
{state:indeterminate,reason:knownreason}. Missing readings cannot be silently
replaced withzero. Knownreasons include not_collected/read_failed/stale/
changed_during_sample/identity_unverified/unsupported. No rawvalue may coexist
withanunavailable/errorstate. An unverified context makes otherwise reported
inferencesindeterminate. It does not erase explicitsourceerrors ormissingdata.

The caller supplies identity/stability evidence from a qualified collector; this
component cannot independently authenticate it. Saved rawcollector output and
kernel/boot/sourceprovenance remain a separate requirement. Do not label arbitrary
userJSON as a verified physicalsnapshot merely because it passes schema validation.

Outputs separate:

- Presence: QGbit0 andinverseBATIFmissingbits5/4 mustagree; bothabsent is reported
  absence, not successfulpresence. Disagreement isindeterminate. A fallbackBMS25C
  doesnotoverride missing/conflictingpresence.
- TypeC: attachment, rawsource-role/orientation/VBUSerror metadata; Rpclassification
  onlywhenattachedin sink/UFP mode. Combined/unrecognizedRpbits areindeterminate.
  A detachedrole isnotqualified. No advertisement becomesa numericusablebudget.
- APSD: DTCdone andrawmaskedresult; incompleteAPSD isindeterminate anddoesnotyield
  achargertype. The stocklookup/QC/thermalpolicy mustbeapplied byanactualowner.
- Limits: configuredUSBICL,settledDCDCICL andmaximumstatus areindividualreported/
  unavailable/indeterminate values. ExactPMI632linearparamdecode israw*50000uA,
  range0..3000000uA. Rawvalues>60 becomeindeterminate withnolimit_uA; theyarenot
  clamped orapproved. Configuredversussettled is equal/different/indeterminate;
  differencealone isnotafaultcause anddoesnotidentify whochangedthelimit.
- JEITA: lowfourcompensationenablebitsrawonly, neveractuallivebatterytemperature
  orproof ofanactive replacementsoftwareowner.

Actualpacktemperature/current remain unavailable; usablebudget/profile remain
indeterminate; charge_enable_approved isalwaysfalse. Theseareexplicitqualification
boundaries, notaconveniencepredicateforwritingenable. A futureowner mustsupply
additionalprovenance/safetymeasurements; itmustnotremovetheseunknownsbydefaulting.

API: validate(data)->newdict; missing_sample()->explicitlyuncollectedtemplate.
CLI: python3 validate.py saved.json. CLIreads onlytheprovidedlocalJSON. Thereisno
pollloop, timestampfabrication orautomaticretry. The currentqualified
matrixhas2627cases coveringall256valuesofeveryfixedregister,missing/error/stale/
changedstates,contextfailure,presenceagreement/conflict,0/3A/outofrangelimits,
malformedtypes/bools/extraADCfields andnoapprovalinanycase. The older9-field
rawdecoder remains separatelyhistorical; newusersshoulduse thisschema/component.

## Minimum stock pieces for genuine pack temperature

These are a bounded dependency plan, not a newhardwareimplementation:

1. ProvePMI632REVIDandtheexactVADC/QGbank andfinalDT/config. pmi632.dtsi binds
   VADC@3100 with HC/PM5compatibles, qg@4800 andqg-vadc link. TheprovidedRiverconfig
   selects100K_B4250,withno30Kassignment/noKconfigdefault-y, supportingthePU2@4a
   source-defaultonly. Finalmergedconfigandtheinstalledsensor/pullupstillneedproof.
2. Reuseonlytheexact qg_get_battery_temp channel-selectionarc andexplicitpresence
   handling; neverreturnthemissingbattery250fallback asmeasuredtemperature. QG
   TEMP/BMSrouting isnotitselfsensorfreshness. Preservefailedreads asunknown.
3. ReconstructtheminimalDTparameterpopulation fromqpnp_adc_get_devicetree_data:
   adc_hc/is_pmic_5,reference1875/fullscalecode0x70e4,channelratiometriccalibration,
   scaleenum,prescale,decimation,settle,averaging andcal_val. Theseareexactsource
   inputs, notanassumptionthateveryADCsamplecanuseoneformula.
4. FollowHC/PM5branchselection inqpnp_vadc_hc_read. Itdoesnotrunthesamecalibration
   sequenceasnon-PM5parts; retainitsconditionalcalib_device/initbehavior and
   qpnphc digitalparameter/calibrationsel logic. Do notblindlycalibrateusinga
   siblingQualcommpart orwritegaugeOTP/calibrationvalues.
5. A dedicatedconversionowner mustserializechannel/config/request/EOC/data and
   exactcleanup withotherADCusers. Minimumstockpieces arehcconfigure/updateparams,
   boundedEOCstatushandling,read_data/sentinelhandling/ADCdisable andfailunlock/
   restorecontracts. hc_read_data itselfdisablesADC; evenits"read"nameisnot
   evidence ofpassivesemantics. Freshconversionnecessarilyinvolvesreviewedwrites,
   whichremainoutsidethistask.
6. ForPU2/scale17, exactenum mapsSCALE_BATT_THERM_TEMP toqpnp_adc_batt_therm.
   ThatHCpath usesreference/fullscalecode thenadcmap_batt_therm and
   qpnp_adc_map_voltage_temp. adcmap_batt_therm isconditionalon100K_B4250config.
   Carrytheexactimmutabletable/units/interpolation/rangeandsentinelbehavior;
   do notguesslinearCelsiusconversion,betaequationoraccepta staleDATA0/1 pair
   withoutprovenchannel/completion. Thiscomponentimplementsnoconversion.
7. Pinvalidityandfreshnessfromonecompletedcorrectchannelconversion, actualpack
   presence/profile andseparateexternalcross-checkwherequalified. Keepdiagnostic
   temperaturedistinctfrompermissiontocharge; fullthermals/source/profile/current/
   voltage/watchdog/JEITA/stopownershipgatesremainrequired.

These minimum pieces do notrequireportingallQGcapacitylearning,SOC,ESRorAndroid
power_supply machinery. Theyalsoarenotpermissiontouseatype/subtypeguess,pollADC
whileanotherownerconfiguresit,ordisableprotections. No codeheretouchesADCstate.
