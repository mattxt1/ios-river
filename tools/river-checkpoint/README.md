# River checkpoint tools

These are source snapshots of the current diagnostic tools. See the
[milestone handoff](../../RIVER-MILESTONE-HANDOFF.md) for verified outcomes.
The lab runners, signed executables, raw receipts, and boot images belong
to the local device workspace.

## Bluetooth

`read-controller-cache-dispatch.m` is the read-only capability probe pinned
to the exact iOS shared-cache UUID and provider instruction bytes. It can
clear its own process cache for comparison. It prints comparisons without
printing the controller address. `river-mg-cache-meta.c` identifies the
serialized Classic entry and reports its metadata, without printing other
cache values.

Run the offline parser and single-byte reversal tests with:

```sh
python3 -B tools/river-checkpoint/bluetooth/test_river_mg_cache.py
```

`prepare-repair.py` builds a device helper only from the exact private cache
snapshot used by the verified repair. The helper preserves the original
bytes in a private device backup and requires the matching full-file hash
before either applying or reversing the change. Do not rerun the repair
against a regenerated cache. The backup and measured address are local.

## Venus

`boot-properties.py` verifies the exact separately sourced retail inputs
and the assembled image fingerprint. Its `stock_properties(stock_directory)`
entry point returns four ADT properties for the local temporary-image
packager.

`test-native.c` is a host fixture for the numbered PAS transaction through
`22e4009`. Build it with the applied XNU `bsd/dev` directory on the
include path and run it with ASan and UBSan. It checks firmware input
assembly, successful command ordering, a returned authentication failure,
an exhausted secure call, and a failed staging step. The draft candidate
has its own future native verification and device test.
