"""Synthetic cache fixtures. No device or real cache is touched."""

from dataclasses import replace
import json
import os
from pathlib import Path
import plistlib
import subprocess
import sys
import tempfile
import unittest

import river_mg_cache as mg


HERE = Path(__file__).resolve().parent
PRIVATE_MARKER = "UnrelatedValueMustNeverAppearInOutput"
RAW_OPAQUE = b"opaque47"


def fixture(*, value=0, presence=1, raw_presence=0, envelope_update=None, shared_data=False):
    data = bytearray(mg.CACHE_DATA_SIZE)
    data[mg.RAW_VALUE:mg.RAW_VALUE + 8] = RAW_OPAQUE
    data[mg.RAW_PRESENT] = raw_presence
    data[mg.CLASSIC_VALUE] = value
    data[mg.CLASSIC_PRESENT] = presence
    # Unrelated sections carry sentinels to detect broader rewrites.
    data[0x18] = 0x47
    data[-1] = 0x11
    payload = bytes(data)
    envelope = {
        "CacheVersion": mg.CACHE_VERSION,
        "CacheUUID": mg.CACHE_UUID,
        "CacheData": payload,
        "CacheExtra": {"UnrelatedKey": PRIVATE_MARKER},
        "UnrelatedRecord": {"marker": PRIVATE_MARKER, "bytes": bytes(range(64))},
    }
    if shared_data:
        envelope["UnrelatedRecord"]["aliased"] = payload
    if envelope_update:
        envelope.update(envelope_update)
    return plistlib.dumps(envelope, fmt=plistlib.FMT_BINARY, sort_keys=False)


def transform(blob):
    return mg.evict_classic(blob, expected_sha256=mg.digest(blob))


class OfflineCacheTest(unittest.TestCase):
    def test_exact_byte_record_and_reverse(self):
        preimage = fixture()
        before = mg.inspect_cache(preimage)
        self.assertTrue(before.transform_eligible)
        self.assertFalse(before.raw_address_present)
        candidate, proof = transform(preimage)
        diff = [(i, a, b) for i, (a, b) in enumerate(zip(preimage, candidate)) if a != b]
        self.assertEqual(diff, [(proof.file_offset, 1, 0)])
        self.assertEqual(len(preimage), len(candidate))
        self.assertEqual(proof.cache_data_offset, 0x12c0)
        self.assertTrue(proof.slot47_preserved)
        old = plistlib.loads(preimage)
        new = plistlib.loads(candidate)
        self.assertEqual({key for key in old if old[key] != new[key]}, {"CacheData"})
        self.assertEqual(new["CacheData"][mg.RAW_VALUE:mg.RAW_VALUE + 8], RAW_OPAQUE)
        self.assertEqual(new["CacheData"][mg.RAW_PRESENT], old["CacheData"][mg.RAW_PRESENT])
        self.assertEqual(new["CacheData"][mg.CLASSIC_VALUE], 0)
        after = mg.inspect_cache(candidate)
        self.assertFalse(after.classic_present)
        self.assertIsNone(after.classic_value)
        self.assertEqual(mg.reverse_eviction(candidate, proof), preimage)
        with self.assertRaisesRegex(mg.CacheError, "receipt"):
            mg.reverse_eviction(candidate, replace(proof, file_offset=proof.file_offset - 1))
        with self.assertRaisesRegex(mg.CacheError, "drift"):
            mg.reverse_eviction(candidate, replace(proof, preimage_sha256="0" * 64))

    def test_preimage_and_candidate_drift(self):
        preimage = fixture()
        alternate = fixture(envelope_update={"AnotherField": 5})
        with self.assertRaisesRegex(mg.CacheError, "drift"):
            mg.evict_classic(alternate, expected_sha256=mg.digest(preimage))
        candidate, proof = transform(preimage)
        changed = candidate[:proof.file_offset] + b"\x01" + candidate[proof.file_offset + 1:]
        with self.assertRaisesRegex(mg.CacheError, "drift"):
            mg.reverse_eviction(changed, proof)

    def test_presence_and_value_gate(self):
        for bad in (fixture(value=1), fixture(presence=0)):
            with self.subTest(meta=mg.inspect_cache(bad)):
                self.assertFalse(mg.inspect_cache(bad).transform_eligible)
                with self.assertRaisesRegex(mg.CacheError, "present, false"):
                    transform(bad)
        for bad in (fixture(value=2), fixture(presence=2), fixture(raw_presence=1)):
            with self.assertRaises(mg.CacheError):
                mg.inspect_cache(bad)

    def test_format_and_schema_gate(self):
        for bad in (fixture(envelope_update={"CacheVersion": "20F66"}),
                    fixture(envelope_update={"CacheUUID": "another-cache-id"}),
                    fixture(envelope_update={"CacheData": b""}),
                    fixture(envelope_update={"CacheExtra": []}),
                    fixture()[:-3], plistlib.dumps({"CacheData": b"example"}),
                    fixture() + bytes(mg.MAX_FILE)):
            with self.assertRaises(mg.CacheError):
                mg.inspect_cache(bad)

    def test_alias_and_indirect_change_refused(self):
        for alias in mg.RELATED_KEYS:
            with self.subTest(alias=alias):
                with self.assertRaisesRegex(mg.CacheError, "alias"):
                    transform(fixture(envelope_update={"CacheExtra": {alias: False}}))
        with self.assertRaisesRegex(mg.CacheError, "aliased"):
            transform(fixture(shared_data=True))

    def test_cli_leaks_no_data_and_never_writes(self):
        preimage = fixture()
        with tempfile.TemporaryDirectory(prefix="cache-test-", dir=HERE) as directory:
            root = Path(directory)
            path = root / mg.CACHE_PATH
            path.parent.mkdir(parents=True)
            path.write_bytes(preimage)
            sibling = path.parent / "com.apple.MobileGestalt-extra.plist"
            sibling.write_text(PRIVATE_MARKER)
            listing_before = sorted(str(item.relative_to(root)) for item in root.rglob("*"))
            run = subprocess.run(
                [sys.executable, "-B", str(HERE / "river_mg_cache.py"), "--snapshot-root", str(root),
                 "--candidate-metadata", "--expect-sha256", mg.digest(preimage)],
                check=True, capture_output=True, text=True, timeout=3,
            )
            self.assertNotIn(PRIVATE_MARKER, run.stdout + run.stderr)
            self.assertNotIn(RAW_OPAQUE.decode(), run.stdout + run.stderr)
            report = json.loads(run.stdout)
            self.assertTrue(report["reversible"] and report["eviction"]["slot47_preserved"])
            self.assertEqual(path.read_bytes(), preimage)
            self.assertEqual(sorted(str(item.relative_to(root)) for item in root.rglob("*")), listing_before)
            path.unlink()
            path.symlink_to(sibling)
            with self.assertRaisesRegex(mg.CacheError, "unavailable or unsafe"):
                mg.read_snapshot(root)
            path.unlink()
            os.link(sibling, path)
            with self.assertRaisesRegex(mg.CacheError, "single regular"):
                mg.read_snapshot(root)
            with self.assertRaisesRegex(mg.CacheError, "offline snapshot"):
                mg.read_snapshot(Path("/"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
