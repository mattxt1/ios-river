#!/usr/bin/env python3
"""Generate a signed single-byte repair from the exact private cache snapshot."""

from dataclasses import asdict
import json
from pathlib import Path
import runpy
import subprocess

HERE = Path(__file__).resolve().parent
CODEC = HERE / 'river_mg_cache.py'
PREIMAGE = '7b504b7fb7ae31bbe55b757e5d6a511fe7e494b8f421d28a0975f9fbd03e665d'


def c_bytes(digest):
    return ', '.join(f'0x{byte:02x}' for byte in bytes.fromhex(digest))


def prepare(snapshot, output):
    snapshot = Path(snapshot).absolute()
    if (snapshot.resolve() != snapshot or not snapshot.is_file()
            or snapshot.stat().st_mode & 0o077):
        raise ValueError('Private snapshot permissions or path have changed')
    codec = runpy.run_path(str(CODEC))
    original = snapshot.read_bytes()
    candidate, plan = codec['evict_classic'](original, expected_sha256=PREIMAGE)
    if codec['reverse_eviction'](candidate, plan) != original:
        raise ValueError('The exact one-byte reversal failed')
    output.mkdir(mode=0o700)
    header = output / 'verified-cache-plan.h'
    header.write_text(f'#define PINNED_SIZE {len(original)}u\n'
        f'#define PINNED_OFFSET {plan.file_offset}u\n'
        f'static const unsigned char original_sha[] = {{{c_bytes(plan.preimage_sha256)}}};\n'
        f'static const unsigned char candidate_sha[] = {{{c_bytes(plan.candidate_sha256)}}};\n')
    binary = output / 'repair-pinned-cache'
    sdk = subprocess.check_output(['xcrun', '--sdk', 'iphoneos', '--show-sdk-path'], text=True).strip()
    subprocess.run(['xcrun', '--sdk', 'iphoneos', 'clang', '-target', 'arm64-apple-ios16.0',
        '-isysroot', sdk, '-I', str(output), '-Wall', '-Wextra', '-Werror', '-Wno-deprecated-declarations',
        '-Os', '-o', str(binary), str(HERE / 'repair-pinned-cache.c')], check=True)
    subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', str(binary)], check=True)
    subprocess.run(['/usr/bin/codesign', '--verify', '--strict', str(binary)], check=True)
    receipt = asdict(plan) | {'file_bytes': len(original)}
    (output/'receipt.json').write_text(json.dumps(receipt, indent=2) + '\n')
    return binary, receipt
