# SMMU secure prerequisites and borrowing the existing power floor

Two independent candidates are provided. The availability-only candidate may
add a root read-only sysctl for a future coordinated diagnostic. The separate
active prerequisite bridge remains dormant with no entrypoint. Neither was
executed, and no native XNU build or device access occurred in this worker.

## Availability-only diagnostic

`xnu/candidates/river-venus-smmu-caps.patch` adds only
`smmu_secure_caps.h`, `river_venus_smmu_caps.h` and one include after the existing
ADSP probe header. No active bridge/lifecycle header is included in this patch.
It registers `debug.river_venus_smmu_caps` with no initialization/polling work or
bootarg. First explicit root read requires a real output buffer of at least512
bytes; writes, unprivileged callers and length probes are refused before SCM.

There are at most two fixed INFO calls:

| Query | Native river_scm tuple |
| --- | --- |
| Restore service availability |svc6,cmd1,arginfo1,target02000c02,0,0 |
| Format service availability |svc6,cmd1,arginfo1,target02001501,0,0 |

These are INFO queries about service functions, not invocations of those target
functions. They contain no APPS device ID or context index. Availability does
not grant APPS/CB ownership, power readiness or permission to restore/program.
No MMIO/RPM/PAS/GDSC/clock/mapping operation exists in this handler. Its output
explicitly reports active_restore_called=0, active_format_called=0,
smmu_mmio_access=0 and resource_ownership_verified=0.

A nonblocking try-lock of existing ri_adsp_lock spans both queries to serialize
ADSP SCM users. A busy owner produces immutable EBUSY with zero SCM calls;
unlocking later cannot trigger a retry in this boot. This
is not a new global SCM broker: main must keep other secure/device operations
quiet during the coordinated slot. The handler uses the unchanged retained
0371 river_scm_call/river_scm transport. That preserves SIP64 inputs and the x6
interrupted-resume quirk, with at most1024 resumptions. It does not bound the
wall time of an individual SMC. A returned-1 is indistinguishable from exhausted
resumptions in this API, so it is UNKNOWN and stops the second query. There is
no automatic retry or fallback. A completed unsupported/error first query can
still be followed by the other independent availability query.

The first record/string is published immutably before copyout. Concurrent reads
get EBUSY; lost SSH/copyout can recover the same record without another SCM call.
Each replay repeats root/write/buffer guards. The typed classes are0 NOT_CALLED,
1 AVAILABLE,2 UNAVAILABLE,3 RETURNED_ERROR,4 UNRECOGNIZED,5 UNKNOWN. Raw native
status and full x1 result are retained. Like the vendor int-return API, the
availability classification uses the low32 result bits:1 available,0 unavailable,
other values unrecognized. Field restore_called/format_called denotes the INFO
query, with the separate active_* flags always0. There is no reset/retry node.

636 actual-handler ASan/UBSan cases cover all status/result combinations,
root/write/size guards, first-call unknown suppression, immutable replay,
copyout failure and pthread-overlapped EBUSY. The largest result is338/512 bytes
including NUL. The actual retained SCM implementation plus handler compiles in a
strict freestanding arm64 context; it was not executed or linked into XNU here.
`read_smmu_caps.c` is a fixed512-byte single-read helper source, host syntax
checked only, not signed/staged/run. It does not first probe output length.

A later slot belongs to main: review/apply/build the query-only patch, verify the
same-source identity and unrelated payload, run one signed fixed reader and an
identical replay, clean the reader and use the established single return path.
Unsupported or unknown results are outcomes, not permission for another boot,
retry, secure restore or configuration. Main's existing reservations remain in
force; this worker schedules no device action.

## Typed future secure lifecycle

`xnu/candidates/river-venus-secure-prerequisites.patch` adds three different
private headers and a dormant include. It installs no sysctl/init/caller. It
must not be confused with or required for the availability-only diagnostic.

Exact Motorola source uses APPS device17; VIDEO0 and GPU18 are different IDs.
The fixed active descriptors, not executed here, are:

| Action | Exact vendor/native tuple | Success interpretation |
| --- | --- | --- |
| Restore |svc0xc,cmd2,arginfo2,args17,0,0 |transport0 AND int32(x1)==0 |
| Set NS AArch64 format |svc0x15,cmd1,arginfo3,args17,qualifiedCB,1 |vendor API checks transport0 only; x1 is opaque |

Restore's second argument is the source's spare0, not a chosen context index.
It is APPS secure configuration, not an isolated Venus reset. Its scope and
impact on other APPS users must be independently admitted. There is no source-
supported inverse operation in this component, no speculative enable0 format
call and no rollback after failure. Availability alone cannot admit it.

`smmu_secure_lifecycle.h` requires independently proved board, power, restore
scope, exclusive SCM, retained SIP64 transport, no DMA, quarantine retention and
platform floor before beginning. Passing a mask cannot prove these facts. It
queries both service capabilities once, then offers one restore descriptor.
Confirmed restore permits only a handoff/owner-evidence phase. A unique dedicated
NS candidate and actual owner grant select one bounded CB; no free bank is
invented. External owned domain/table preparation precedes the format descriptor,
matching actual stock call order. Failed/unknown external mutation requires
quarantine. These events perform no accesses themselves.

Every issued call has a consumed/pending record and typed returned/unknown
completion. Unknown calls quarantine; returned restore/format errors also
quarantine because partial effects cannot be excluded. Capability rejection
stops before active calls. Restore uses the low32 secure result as the actual
int* API does; the raw64 result remains available. Format accepts transport0
without interpreting opaque x1 as a fabricated secure errno. Completion means
secure-call prerequisites only: translation_installed and dma_ready stayfalse.
The dormant native bridge preserves the0371-1 ambiguity as UNKNOWN. No existing
SCM/reboot wrapper, argument/resume behavior or clean-return path is modified.

100368 ASan/UBSan lifecycle/floor cases pass, including100000 comparisons against
the real extracted vendor format API, actual vendor restore/availability tuple
checks, low32 semantics, admission masks, missing owner/domain evidence,
immutable outcomes, unknown/error stops and native bridge mocks. Actual retained
river_scm_call plus native bridge strictly compiles for arm64; no SMC executes.

## Borrowing the already retained CX/XO floor

The rail alias is GCC vdd_dig→pm8953_s2_level and LPASS PIL
vdd_cx→pm8953_s2_level. Venus PIL itself names gdsc_venus; it does not name a
vdd_cx proxy supply. `msm8953-regulator.dtsi` identifies the S2-level provider
under rpm-regulator-smpa2 with active+sleep set3 and voltage-level semantics.
The exact regulator header pins LOW_SVS64, SVS128 and TURBO384. The source GCC
map requires LOW_SVS64 for114.29MHz Venus and SVS128 for80MHz crypto, so the
combined floor is128. This component admits only those selected rates.

Existing0299 requests CX enable1/level384/load100 and XO enable1 for ACTIVE and
SLEEP, each via an exact physical ACK. It explicitly retains those votes until
reboot, including firmware-start failure/shutdown. ACK bits are only set after
success; no cleanup/unvote is defined. A successful ADSP authentication/ready
state is consequently not required to borrow the retained votes. Starting ADSP
just to obtain votes is not implemented or proposed.

`ri_venus_borrow_platform_floor_locked` requires the caller to hold ADSP then RPM
locks, matching existing nesting. It only copies same-boot globals. The pure
check requires source/rail/no-overwriter proof, current attempted flag, attempt
and ACK masks0xf, boot ACK mask3, shared transport ready, last exact ACK and a
consistent allocated request ID. Missing current evidence returns UNAVAILABLE;
unknown policy/rate/boot provenance returns INDETERMINATE. It never substitutes
historical audio logs or a zero-initialized state for this boot's evidence.

On BORROWED it reports the acknowledged logical CX384/XO active+sleep floor,
required level128, supply_request_issued=false and physical_voltage_verified=false.
It does not issue, lower, release or acquire ownership of the shared supply vote,
and does not mutate ADSP/RPM state. The original boot retainer continues owning
it. If another writer/policy could overwrite those keys, the no-overwriter
qualification must be absent. Thermal/RPM physical regulation remains separate
from logical vote acknowledgment. Main's source/boot identity and current state
are the authority for that qualification.

## Current scope

Source pinning validates the exact secure ABI,0371 transport, INFO-only handler
call graph and conditional floor aliases/levels. Main reports both passive
GDSCRs222001 (software-controlled collapsed) and owns the parent-only candidate,
fixed GCC backend, timing preparation/restoration and all device state. Those
changes are separate; no worker source was installed into their build. The
availability-only diagnostic remains a reviewable next measurement, while
active APPS restore/domain-format/DMA ownership remain separately gated.
