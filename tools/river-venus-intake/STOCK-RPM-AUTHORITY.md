# Retail boot-stage clock authority: bounded static result

This review uses unchanged ELF stages from the coordinator's verified retail
QPUS30.52-23-13-4 container. It does not identify what firmware is running on a
particular boot, authenticate a new image on hardware, alter signatures, or
qualify a new RPM request. The three complete stage hashes are checked against
hard-coded identities and the retained stages.json before inspection.

`inspect_stock_rpm_authority.py STAGE_DIRECTORY OUTPUT` writes a small JSON
report and four bounded Thumb instruction windows outside git. It validates
ELF32 little-endian ARM program-header bounds and virtual/file mappings, with
six positive/negative parser fixtures. Capstone is used for offline decoding.
No stage bytes or disassembly are committed to the repository.

## What the binary adds

The exact RPM image identifies RPM.BF.2.4-00066. Its load segment virtual
0..0x20194 is packaged at file offset0x3000 with physical0x200000;
virtual0x90000..0x97b00 is packaged at0x23194 with physical0x290000.
These ELF fields are not permission to map RPM memory from XNU.

Named strings include /clk/sysmmnoc, /clk/bimc, ClockBIMCMMNOCMap,
lim_sysmmnoc, lim_bimc and RPM External Log. Their offsets, rather than names
alone, are in the reproducible report. They identify relevant machinery, not
an AP vote bound or public query protocol.

Narrow instruction findings, interpreted from this exact binary:

| RPM virtual range | Evidence | Limit |
| --- | --- | --- |
| 0x25ea..0x266e | Clock-type literal references clk0, clk1, clk2; registration/attachment calls use clk1 indexes0,1,2 and clk2 indexes0,1 | Does not initialize or expose the AP master's two-context values |
| 0x7ad0..0x7b7e | Request translation indexes a resource and master, creates a per-master client if missing, iterates keys, accepts a four-byte value (or zero-length clear) | The full upstream two-context storage/normalization and initial state remain unqualified |
| 0x3030..0x311e | Internal query selects cases0x1020..0x1023; walks entries with stride40, invokes eligibility predicate0x2948, and divides frequency words by1000 for query outputs | Internal call only; no safe SMD external query or AP-context readback proved |
| 0x3748..0x37c2 | Supported-entry selection walks a runtime-bounded table and tests entries through0x2948, compares requested frequency, then updates a selected index | Not a proof of the initial AP request or a simple universal raw maximum |

The table eligibility helper also inspects version-dependent fields, calls
runtime helpers, and can mutate cached eligibility. Initialization obtains
configuration through runtime property lookup. The review therefore does not
publish guessed normalized frequency tables, identify table constants by
looking for plausible MHz values, or treat every compiled entry as eligible.
ClockBIMCMMNOCMap may couple clocks; it is not assumed to mean all SYSMMNOC
requests can replace BIMC requests monotonically. Named limit resources are
not interpreted as minimum/maximum policies without their request/aggregation
semantics being traced.

The retained unstripped Appsboot listing contains precisely two direct branch
sites to rpm_send_data: regulator_enable at0x8f601894 and regulator_disable
at0x8f601904. The verifier pins the complete listing hash and those owners.
This is a direct-site check, not a complete indirect call graph, SBL audit, or
proof that no clock state crosses the handoff. SBL is stripped and its known
boot_clock_set_bimcspeed string does not identify the AP RPM request ledger.
Appsboot's direct GCC programming likewise cannot establish per-context RPM
client values.

## No-lowering admission remains unresolved

The source-tested ordinary handoff still emits2147484 kHz (INT_MAX Hz rounded
up) in each regular parent's active and dual contexts. Early GCC BIMC probe
emits raw2147483647 active only. See STOCK-CLOCK-HANDOFF.md and its eight
extracted-source fixtures. An internal physical/normalized maximum table, even
fully recovered, would answer a different question from the raw active and
sleep values being replaced for this AP master.

No additional active adapter or override is supported by this evidence.
A transport ACK is not previous-value readback; nor does a new native local
owner create a separate RPM master. Current observer admission stays closed
until ownership is genuine.

The smallest missing qualification is one of:

1. A complete source/binary trace of SBL and RPM resource initialization that
   establishes each relevant AP master/context/key's initial value, followed
   by a current-boot stage identity and a complete serialized AP write ledger.
2. An exact documented per-master active/sleep request readback with stable
   layout, access permissions, and serialization against RPM updates, followed
   by exclusive ownership of subsequent writes for the retained interval.

RPM External Log is only a name here. Neither its address, layout, completeness,
read-side effects, nor its ability to recover both current request contexts
has been qualified. Do not map arbitrary RPM RAM, issue guessed query packets,
or equate aggregate physical rates with the four AP request cells. A future
read-only diagnostic needs those proofs before implementation. No live slot
or native build is requested for the current static artifact.

## Follow-up: live tags, aggregate cap, and external log geometry

The coordinator subsequently reported these read-only live fastboot values.
The verifier finds each complete NUL-terminated tag exactly once in its pinned
ELF. This narrows runtime provenance; it is **not** byte-for-byte attestation,
secure-boot verification, or observation made by this worker.

| Live key | Matching tag | Pinned stage |
| --- | --- | --- |
| version-bootloader | MBM-2.1-river_retail-23928e8886e-210127 | emmc_appsboot.mbn |
| rpm.git | MBM-2.1-river_retail-20f2cf34-210127 | rpm.mbn |
| sbl1.git | MBM-2.1-river_retail-315bc626c6-210127 | sbl1.mbn |

There is now an exact positive lead for a normalized saturation argument:

* At0x2724..0x273e initialization loads each clock's plan pointer through
  clock+0x40 then domain+0x10, dereferences the table base, indexes the maximum
  index at clock+0x48 with stride40, divides its first uint32 Hz word by1000,
  and stores the result at definition+8. The six-pointer vector at0x91da8
  includes SYSMMNOC definition0x91a00 and BIMC definition0x91ab8.
* At0x110ce..0x110e6 resource creation copies definition+8 into runtime
  resource+0x34. This is the effective cap used below, not an AP request cell.
* At0x114e8..0x114fa aggregate is stored at runtime resource+0x18. Unless
  definition attributes at+0x10 contain mask0x8, the aggregate passed toward
  driver dispatch is min(aggregate, resource+0x34). The exact initial
  attributes are SYSMMNOC4 and BIMC5, both without mask0x8.
* The limit-request path0x113fc..0x11496 compares nonzero limit requests,
  updates resource+0x34, and can rescan matching clients. Its relationship
  to both external RPM contexts and future definition changes is not yet
  fully proved.

The generic uint32-Hz field bounds definition initialization at4294967 kHz.
This bound **alone** does not establish that ordinary2147484-kHz handoff
saturates all eligible tables. Raw2147483647 exceeds that field-derived bound,
but sending it to all four request cells is still unqualified: one local
comparator does not close all external-context, aggregation, normalization,
and coupled-driver semantics. A proof would need to show every relevant
context reaches this capped path, no subsequent overflow precedes the cap,
no uncapped driver path replaces it, and the retained request cannot lower a
coupled clock. In particular BIMC driver0x2b1c calls0xd68, whose branches use
runtime state and enter0xdcc or other coupled routines. Their no-lowering
property for both contexts is not established by the local saturation alone.
No adapter admission was opened.

The exact remaining comparator/table facts to resolve are:

1. Trace external master/context dispatch from callback0x789c through both
   required/suppressible/limit client operations to callback0x114bc; verify
   the active and dual cells' identity and that each effective path caps
   before conversion and before coupled-driver entry.
2. Resolve the plan table through clock+0x40/domain+0x10/table-base, maximum
   eligible index clock+0x48, and eligibility fields entry+0x1c/+0x20 used by
   predicate0x2948. Prove the relevant table maximum and all cap writers,
   rather than assuming a plausible frequency constant is a usable entry.
3. Finish BIMC/MMNOC coupling at0xd68/0xdcc and establish monotone physical
   effect for the proposed saturated value in both contexts. A max operator
   in one component is not that complete proof.

External-log initialization is now located exactly at0x1baec..0x1bb4e.
The constant layout at0x1c658 has start/end at offsets+0x28/+0x2c equal to RPM
virtual0x9fc00 and0xa4000. The initializer checks room for0x4400 bytes and
calls creator0x17f30 with the name RPM External Log. The creator reserves a
0x58-byte header and rounds the data capacity down to a power of two, yielding
0x4000 bytes. It assigns header+0x24 data pointer, +0x28 data size and +0x2c
mask; initializes version-like word+4 to0x1000, copies a name at+8, and
manages flags at+0x20. These are reverse-engineered creator assignments,
not a documented AP-readable ABI or a permission to map the region.

This supersedes the earlier statement that no log location/header was found.
It does **not** make the log a complete readback source. Missing factory-log
facts are exact event records tying resource type/id/key to AP master and
active/dual context; initial snapshot records; wrap/loss/overwrite counters
and epoch; producer publication/reader coherence; and completeness across
SBL initialization and later updates. Header geometry contains no proved
substitute for these fields. Even a non-destructive AP mapping remains
unqualified. No reader or mapping code was added.

The v2 report in outputs/venus-stock-rpm-authority-v2 includes three tag
provenance records, checked definition attributes/vector, log constants,
eleven bounded instruction windows, and the original six ELF parser fixtures.
It explicitly reports end-to-end context semantics and no-lowering admission
as unqualified. These pinned static leads support further exact analysis,
not a hardware test slot yet.
