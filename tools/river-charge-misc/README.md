# Default-off passive charger MISC diagnostic source candidate

This unnumbered source candidate applies to exact device-verified0377sweet_keys.c.
It is outside xnu/patches and is not built by the normal numbered series.
No native kernel/image/helper build or device action was performed. Coordinator
owns any later review, build, packaging and live invocation. Existing0377bootargs
remain byte-exact: there is no new flag. The sysctl does nothing at boot or during
battery polling. Only a direct root read with a fixed512-byte output buffer opts
in. Writes, nonroot, size-only probes and smallbuffers fail before anymapping/read.

The named diagnostic is debug.river_charge_misc_observe. It consumes one attempt
per boot after acquiring the existingri_power_busy gate. A consumed attempt, even
if hardware read/copyout failed, never starts another transaction. Contention before
that point does not consume the attempt. There is no reset/retry operation. A future
helper must make one fixedbufferread (not the usual sizequery-then-read pattern),
with externalhostdeadline/outputcap, and treat any failure as indeterminate.

## Exact source proof and identity gate

ImmutableMotorola18d8f304...pmi632.dtsi places REVID@0100 andMISC@1600 underSID2.
The exact revision driver reads type+04/subtype+05; PMICdevice type0x51 andPMI632
chip subtype0x25 are defined in that same source. ExactSMB5 driver selectsPMI632
from that revision identity. This is thePMICchipidentity, not a guessedMISC
peripheraltype/subtype. MISC+04/+05 are returnedrawonly.

Before anyPMICread, the candidate verifies a supportedexistingSPMIarbiter version,
scans exactly256reversePPID entries and requires unique0x201/0x216. It maps only
thoseobserverpages and requires REVID51/25 before reading MISCconfiguration.
No arbitraryaddress, callerselectedPPID or numericidentity override is accepted.
It repeats REVIDidentity and reversePPID validation at completion.

The fixed MISCallowlist is+04,+05,+51,+53. PERPH_TYPE/SUBTYPE offsets are defined
by the exactSMB5header. WD_CFG+51 andSNARL_BARK_BITE_WD_CFG+53 participate in exact
stockregmap_update_bits, a read-modify-write operation, establishingpassiveconfig
readsemantics. The candidate performs only the read half; it does not call the
stockwritefunctions. It does NOT read/clearinterruptlatches, petwatchdog+43, set
enable, altertimeouts, APSD/AICL, JEITA, muxes, routing orchargingparameters.
verify-source.py pins these exact source anchors and hashes.

## Serialization and output

Use only existingri_charge_chgr/dcdc mappings afterri_power_ready and acquire the
samegate used by battery observation. Read DCDCpath/CHGRstate/command before and
after MISCreads, and reject anychange. All transactions go through the existing
ri_power_read->ri_spmi_read, with bounded64x1uscontrolleracquire and1000x1usstatus
polling/poison-on-timeout. No existingcontrollergate/poison behavior is changed.
Release ri_power_busy beforecopyout. Output includes rawchip/MISCidentity,watchdog
configurationandchargercontext; watchdog_cause_verified=0 is unconditional.

At most14onebytePMICobserverreads,259arbiterMMIOreads and3smallmappings occur in
the oneattempt. Thoseboundcounts are not a hardwallclock guarantee: allocation,
schedulingandcopyoutstillneedhostbounding. Observercommand-registerwrites are
necessary forPMICreads; noPMICcontrolwrite is introduced. Thissoftwaregate does
not exclude securefirmware/otherEEagents; matchingendpointbrackets are not atomic
freeze orproof nointerveningchanges. Inparticular no newglobalownershipclaim is made.

## What the result could discriminate

MISC+53bit7set differs from stockinitintent, which explicitlyclearsbite-disables-
charging. WD_CFG+51plugin/bark/AFPbits characterizeinheritedwatchdogconfiguration.
Neitherconfiguration alone provesanexpiry orwhycommand0wascleared. MISCidentity
rawbytes cannotbeusedasnew silicondefinitions. Unknownerror0x8 remainsunattributed.
Allpath/state/command/identitymismatch, missing/duplicatePPID,unknownchip,map/read
failure, controllerpoisonorpartialoutputisindeterminate; noautomaticrepeat.

The nineApple30Wbrick samples reproducedvalidUSB/0mA/3682–3685mV/SOC7–8/state7/
error8/modes80/command0. SixMacsamplesreproducedthesamestate. Theseevidencenarrow
aninput-source-onlyexplanationbutdonotprovea faultcause orsafeenablepolicy.
ThephonehasnoAndroidinstallation; noAndroidlivecomparisonisassumedavailable.

## Host verification and limits

804actual-handlerASan/UBSancases coverpermission/query/size/readiness/busyguard,
all3mappingfailures,duplicate/missingreversePPIDs,every14readfailureposition,
all256chiptype/subtypealternatives,all256rawconfigurationbytepairs,context/identity/
reversemapchanges andexclusiveattemptconsumption. MMIOandobservermocks assert
theexactallowlist/order/countandthatsoftwaregateisheld. Sourcechecksreject
PMICwrite/pet/bootflagcalls. Thecandidatepatchapplieswithzerofuzztoexact0377;
onlyoneincludeplusthenewheaderareadded. HostboundarymocksdonotqualifyactualPMIC
identity,latencyorreadability. Nativecompile/link/livehardwareworkremainpending.

## Bootloader evidence and safe measurement boundary

No retainedbootloaderbatterycurrent/coulombtrace wasfoundinthecoordinator's
recentlocaltrialreports. USBpresence,bootloaderbatterytext,orreportedSOCchangewith
load/relaxationcannotprovecharging. Do notswitchtoAndroid; noneisinstalled.
Afeasibleseparatelycoordinatedcomparisonistimedbootloaderdwellonthesamebrick/
cableatmatchedtemperature,withapassiveinlineUSBvoltage/current/energyloggerand
retainedentry/exitbatteryobserverendpointswhenavailable. Inputenergymeasures
supplyconsumption,notbattery-sidechargeenergy; bootloaderreducesloadandmayowna
differentchargingpolicy. Avoltageincreaseafterrestiscontext,notcalibratedcoulomb
proof. Strongchargingverificationneedsabattery-sidequalifiedcurrent/coulombmeasure
orcrediblebootloadergaugechargecurrent,plusknownthermals. No suchmeasurementor
bootloadercommandwasexecutedhere. Maincanreviewexistingbootloadertelemetry
availabilitybeforeauthorizinganyshortsupervisedcomparison. Noforcedenablewrite
isjustifiedbylackofAndroidorbythenegativeRiverendpoints.
