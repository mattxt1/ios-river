"""Read-only stock 20H392 cache inspection and a pure one-byte candidate transform."""

import argparse
from bisect import bisect_right
from dataclasses import asdict, dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import plistlib
import re
import stat
import struct
import sys


LOCAL_ROOT = Path("/Users/matttyson/Developer/Codex")
CACHE_PATH = Path(
    "private/var/containers/Shared/SystemGroup/systemgroup.com.apple.mobilegestaltcache/"
    "Library/Caches/com.apple.MobileGestalt.plist"
)
CACHE_VERSION = "20H392"
CACHE_UUID = "42F6FA57-C5A1-4134-9BF4-AB00F962EAE8"
CACHE_DATA_SIZE = 0x14E2
PRESENCE_TABLE = 0x1290
RAW_ADDRESS_SLOT = 47
CLASSIC_SLOT = 48
CLASSIC_VALUE = 8 * CLASSIC_SLOT
CLASSIC_PRESENT = PRESENCE_TABLE + CLASSIC_SLOT
RAW_VALUE = 8 * RAW_ADDRESS_SLOT
RAW_PRESENT = PRESENCE_TABLE + RAW_ADDRESS_SLOT
RELATED_KEYS = frozenset((
    "bluetooth", "XSLlJd/8sMyXO0qtvvUTBQ", "BluetoothAddressData",
    "jSDzacs4RYWnWxn142UBLQ",
))
MAX_FILE = 1024 * 1024
MAX_OBJECTS = 32 * 1024
SHA256 = re.compile(r"[a-f0-9]{64}")


class CacheError(ValueError):
    """Refusal that is safe to print without relaying cache contents."""


@dataclass(frozen=True)
class SlotMetadata:
    format: str
    build: str
    schema_uuid: str
    sha256: str
    classic_slot: int
    classic_present: bool
    classic_value: bool | None
    raw_address_slot: int
    raw_address_present: bool
    transform_eligible: bool


@dataclass(frozen=True)
class Eviction:
    preimage_sha256: str
    candidate_sha256: str
    cache_data_offset: int
    file_offset: int
    before: int
    after: int
    slot47_preserved: bool


@dataclass(frozen=True)
class Parsed:
    plist: dict
    cache_data: bytes
    cache_data_start: int


def digest(data):
    return hashlib.sha256(data).hexdigest()


class BinaryIndex:
    """Locate the stock CacheData object without reserializing the envelope."""

    def __init__(self, blob):
        footer = len(blob) - 32
        unused, offset_width, self.ref_width, count, self.root, table = struct.unpack_from(
            ">6sBBQQQ", blob, footer
        )
        if (unused != bytes(6) or not 1 <= offset_width <= 8 or not 1 <= self.ref_width <= 8
                or not 1 <= count <= MAX_OBJECTS or self.root >= count
                or table < 8 or table + count * offset_width != footer):
            raise CacheError("Unsupported binary plist index")
        self.blob = blob
        self.offsets = tuple(
            int.from_bytes(blob[i:i + offset_width], "big")
            for i in range(table, footer, offset_width)
        )
        self.ordered = sorted(self.offsets)
        if (len(set(self.offsets)) != count or any(not 8 <= i < table for i in self.offsets)):
            raise CacheError("Invalid binary plist object offsets")
        self.ordered.append(table)

    def header(self, ref, kind):
        if ref >= len(self.offsets):
            raise CacheError("Invalid binary plist object reference")
        start = self.offsets[ref]
        limit = self.ordered[bisect_right(self.ordered, start)]
        token = self.blob[start]
        if token >> 4 != kind:
            raise CacheError("Unexpected binary plist object type")
        position = start + 1
        length = token & 15
        if length == 15:
            if position >= limit or self.blob[position] not in (0x10, 0x11, 0x12, 0x13):
                raise CacheError("Unsupported binary plist length")
            width = 1 << (self.blob[position] & 15)
            position += 1
            if position + width > limit:
                raise CacheError("Truncated binary plist length")
            length = int.from_bytes(self.blob[position:position + width], "big")
            position += width
        return position, length, limit

    def dictionary_references(self, ref):
        start, count, limit = self.header(ref, 0xD)
        width = self.ref_width
        end = start + 2 * count * width
        if count > MAX_OBJECTS or end > limit:
            raise CacheError("Invalid binary plist dictionary bounds")
        refs = [
            int.from_bytes(self.blob[i:i + width], "big")
            for i in range(start, end, width)
        ]
        if any(ref >= len(self.offsets) for ref in refs):
            raise CacheError("Invalid binary plist dictionary reference")
        return dict(zip(refs[:count], refs[count:])), count

    def require_unshared_data(self, data_ref):
        # Check the serialized references as well as the decoded dictionaries.
        # A dictionary decoder may discard a reference behind a duplicate key.
        occurrences = 0
        for ref, offset in enumerate(self.offsets):
            kind = self.blob[offset] >> 4
            if kind not in (0xA, 0xB, 0xC, 0xD):
                continue
            start, count, limit = self.header(ref, kind)
            width = self.ref_width
            end = start + count * width * (2 if kind == 0xD else 1)
            if end > limit:
                raise CacheError("Invalid binary plist container bounds")
            for position in range(start, end, width):
                member = int.from_bytes(self.blob[position:position + width], "big")
                if member >= len(self.offsets):
                    raise CacheError("Invalid binary plist container reference")
                if member == data_ref:
                    occurrences += 1
                    if occurrences > 1:
                        raise CacheError("CacheData is aliased by another plist reference")
        if occurrences != 1:
            raise CacheError("CacheData reference is missing")

    def find_root_objects(self, *, require_unshared_data):
        refs, count = self.dictionary_references(self.root)
        if len(refs) != count:
            raise CacheError("Duplicate binary plist root key reference")
        root_objects = {}
        for key, value in refs.items():
            # The stock envelope keys are ASCII; preserve their exact spelling.
            start, length, limit = self.header(key, 0x5)
            if start + length > limit:
                raise CacheError("Truncated binary plist root key")
            text = self.blob[start:start + length].decode("ascii")
            if text in root_objects:
                raise CacheError("Duplicate binary plist root key")
            root_objects[text] = value
        if "CacheData" not in root_objects or "CacheExtra" not in root_objects:
            raise CacheError("Missing stock binary plist objects")
        data_ref = root_objects["CacheData"]
        payload, length, limit = self.header(data_ref, 0x4)
        if length != CACHE_DATA_SIZE or payload + length > limit:
            raise CacheError("Unexpected CacheData object bounds")
        _, extra_count = self.dictionary_references(root_objects["CacheExtra"])
        if require_unshared_data:
            self.require_unshared_data(data_ref)
        return payload, count, extra_count


def parse(blob, *, require_unshared_data=False):
    if type(blob) is not bytes or not 40 <= len(blob) <= MAX_FILE or not blob.startswith(b"bplist00"):
        raise CacheError("Expected a bounded stock binary plist")
    try:
        offset, root_count, extra_count = BinaryIndex(blob).find_root_objects(
            require_unshared_data=require_unshared_data,
        )
        envelope = plistlib.loads(blob, fmt=plistlib.FMT_BINARY)
        if type(envelope) is not dict or len(envelope) != root_count:
            raise CacheError("Invalid stock cache envelope")
        if envelope.get("CacheVersion") != CACHE_VERSION or envelope.get("CacheUUID") != CACHE_UUID:
            raise CacheError("Stock cache build or schema UUID mismatch")
        cache_data = envelope.get("CacheData")
        if type(cache_data) is not bytes or cache_data != blob[offset:offset + CACHE_DATA_SIZE]:
            raise CacheError("CacheData object and envelope disagree")
        extra = envelope.get("CacheExtra")
        if type(extra) is not dict or len(extra) != extra_count:
            raise CacheError("Invalid CacheExtra dictionary")
        if RELATED_KEYS.intersection(extra):
            raise CacheError("An address or Classic cache alias is present in CacheExtra")
        if cache_data[CLASSIC_PRESENT] not in (0, 1) or cache_data[CLASSIC_VALUE] not in (0, 1):
            raise CacheError("Unexpected Classic Boolean slot encoding")
        # Slot 47 is pointer-backed data and has no stock persistence flag.
        # The dormant cell remains opaque, unprinted and byte-for-byte intact.
        if cache_data[RAW_PRESENT]:
            raise CacheError("Unexpected populated serialized raw-address slot")
        return Parsed(envelope, cache_data, offset)
    except CacheError:
        raise
    except (plistlib.InvalidFileException, struct.error, UnicodeError, IndexError, KeyError,
            TypeError, ValueError, OverflowError, RecursionError):
        raise CacheError("Malformed stock binary plist") from None


def inspect_cache(blob):
    parsed = parse(blob)
    present = bool(parsed.cache_data[CLASSIC_PRESENT])
    value = bool(parsed.cache_data[CLASSIC_VALUE]) if present else None
    return SlotMetadata(
        "bplist00", CACHE_VERSION, CACHE_UUID, digest(blob), CLASSIC_SLOT, present, value,
        RAW_ADDRESS_SLOT, bool(parsed.cache_data[RAW_PRESENT]), present and value is False,
    )


def verify_digest(data, expected):
    if type(expected) is not str or not SHA256.fullmatch(expected):
        raise CacheError("Expected a pinned lowercase SHA-256")
    if not hmac.compare_digest(digest(data), expected):
        raise CacheError("Full cache SHA-256 drift")


def evict_classic(blob, *, expected_sha256):
    """Return candidate bytes and a rollback receipt without file I/O."""
    if type(blob) is not bytes or len(blob) > MAX_FILE:
        raise CacheError("Expected a bounded stock binary plist")
    verify_digest(blob, expected_sha256)
    before = parse(blob, require_unshared_data=True)
    old_data = before.cache_data
    if old_data[CLASSIC_PRESENT] != 1 or old_data[CLASSIC_VALUE] != 0:
        raise CacheError("Expected a present, false Classic preimage")
    offset = before.cache_data_start + CLASSIC_PRESENT
    candidate = blob[:offset] + b"\0" + blob[offset + 1:]
    after = parse(candidate)
    expected_data = old_data[:CLASSIC_PRESENT] + b"\0" + old_data[CLASSIC_PRESENT + 1:]
    expected_envelope = dict(before.plist, CacheData=expected_data)
    try:
        if after.plist != expected_envelope:
            raise CacheError("Candidate has an aliased or unrelated plist change")
    except RecursionError:
        raise CacheError("Unsupported recursive cache envelope") from None
    if (after.cache_data_start != before.cache_data_start or
            after.cache_data[RAW_VALUE:RAW_VALUE + 8] != old_data[RAW_VALUE:RAW_VALUE + 8] or
            after.cache_data[RAW_PRESENT] != old_data[RAW_PRESENT]):
        raise CacheError("Candidate changed the distinct raw-address slot or layout")
    return candidate, Eviction(
        expected_sha256, digest(candidate), CLASSIC_PRESENT, offset, 1, 0, True
    )


def reverse_eviction(candidate, receipt):
    """Reconstruct the exact original bytes from an unchanged candidate and receipt."""
    if type(candidate) is not bytes or len(candidate) > MAX_FILE or type(receipt) is not Eviction:
        raise CacheError("Expected a bounded candidate and exact eviction receipt")
    verify_digest(candidate, receipt.candidate_sha256)
    parsed = parse(candidate)
    offset = parsed.cache_data_start + CLASSIC_PRESENT
    if (receipt.file_offset, receipt.cache_data_offset, receipt.before, receipt.after,
            receipt.slot47_preserved, candidate[offset]) != (offset, CLASSIC_PRESENT, 1, 0, True, 0):
        raise CacheError("Eviction receipt does not match the candidate layout")
    recovered = candidate[:offset] + b"\x01" + candidate[offset + 1:]
    verify_digest(recovered, receipt.preimage_sha256)
    verified_candidate, verified_receipt = evict_classic(recovered, expected_sha256=receipt.preimage_sha256)
    if verified_candidate != candidate or verified_receipt != receipt:
        raise CacheError("Reverse candidate validation failed")
    return recovered


def read_snapshot(snapshot_root):
    """Read only the exact accepted cache location below a local offline snapshot."""
    root = Path(snapshot_root)
    if (not root.is_absolute() or ".." in root.parts or
            root == LOCAL_ROOT or not root.is_relative_to(LOCAL_ROOT)):
        raise CacheError("Expected an offline snapshot beneath the local Codex workspace")
    path = root / CACHE_PATH
    directory_flags = os.O_RDONLY | os.O_CLOEXEC | os.O_DIRECTORY | os.O_NOFOLLOW
    file_flags = os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW
    directory = None
    fd = None
    try:
        directory = os.open("/", directory_flags)
        for component in path.parts[1:-1]:
            next_directory = os.open(component, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = next_directory
        fd = os.open(path.name, file_flags, dir_fd=directory)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or not 40 <= before.st_size <= MAX_FILE:
            raise CacheError("Expected a single regular bounded snapshot cache file")
        chunks = bytearray()
        # Read at most one extra byte so an in-place growth fails closed.
        while len(chunks) <= before.st_size:
            remaining = before.st_size + 1 - len(chunks)
            chunk = os.read(fd, min(65536, remaining))
            if not chunk:
                break
            chunks.extend(chunk)
        after = os.fstat(fd)
        def witness(info):
            return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if len(chunks) != before.st_size or witness(before) != witness(after):
            raise CacheError("Snapshot cache changed while being read")
        return bytes(chunks)
    except OSError:
        raise CacheError("Accepted snapshot cache path is unavailable or unsafe") from None
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


def main():
    arguments = argparse.ArgumentParser(description=__doc__)
    arguments.add_argument("--snapshot-root", required=True)
    arguments.add_argument("--candidate-metadata", action="store_true",
                           help="Compute a candidate and reverse it in memory, printing the receipt only")
    arguments.add_argument("--expect-sha256", help="Pin the exact offline snapshot preimage")
    args = arguments.parse_args()
    if args.candidate_metadata and not args.expect_sha256:
        arguments.error("--candidate-metadata requires --expect-sha256")
    try:
        blob = read_snapshot(args.snapshot_root)
        if args.expect_sha256:
            verify_digest(blob, args.expect_sha256)
        report = asdict(inspect_cache(blob))
        if args.candidate_metadata:
            candidate, proof = evict_classic(blob, expected_sha256=args.expect_sha256)
            if reverse_eviction(candidate, proof) != blob:
                raise CacheError("Reverse candidate validation failed")
            report["eviction"] = asdict(proof)
            report["reversible"] = True
        print(json.dumps(report, sort_keys=True))
    except CacheError as error:
        print(f"Cache refused. {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
