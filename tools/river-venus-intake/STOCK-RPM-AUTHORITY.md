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
