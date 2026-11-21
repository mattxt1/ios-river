#!/usr/bin/env python3
"""Exercise UI and Wi-Fi service changes in the actual container editor."""
import importlib.util
from pathlib import Path
import struct
import plistlib

path = Path(__file__).with_name('river-repack-audio-diagnostics.py')
spec = importlib.util.spec_from_file_location("river_repack_diagnostics", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def pack(entries):
    off = (12 + 128 * len(entries) + 15) & ~15
    table, content = bytearray(), bytearray()
    for name, mode, data, reserved in entries:
        table += struct.pack('<112sIIII', name, mode, off + len(content), len(data), reserved)
        content += data + b'\0' * (-len(data) & 15)
    return (b'RIVFILES' + struct.pack('<I', len(entries)) + table).ljust(off, b'\0') + content


def unpack(blob):
    result = {}
    for i in range(struct.unpack_from('<I', blob, 8)[0]):
        name, mode, off, size, reserved = struct.unpack_from('<112sIIII', blob, 12 + i * 128)
        result[name.split(b'\0')[0]] = (mode, blob[off:off + size], reserved)
    return result


clock = b'/usr/local/bin/river-codec-clock'
ui = b'/usr/local/lib/libcgprobe.dylib'
other = b'/usr/local/bin/unrelated'
base = pack([(clock, 0o755, b'clock', 7), (other, 0o700, b'unchanged', 9)])
edit = module.replace_helper
candidate = edit(base, b'clock', ui_library=b'candidate')
assert unpack(candidate) == {**unpack(base), ui: (0o755, b'candidate', 0)}
rollback = edit(candidate, b'clock', ui_library=b'original')
assert unpack(rollback) == {**unpack(base), ui: (0o755, b'original', 0)}
assert unpack(edit(candidate, b'clock')) == unpack(candidate)
duplicate = pack([(clock, 0o755, b'clock', 0), (ui, 0o755, b'a', 0), (ui, 0o755, b'b', 0)])
try:
    edit(duplicate, b'clock', ui_library=b'candidate')
except ValueError:
    pass
else:
    raise AssertionError('Duplicate UI library accepted')
print('PASS actual UI library add/replace/rollback, duplicate rejection and unrelated file/metadata preservation')
select=module.select_native_feedback
assert select(b'rd=emmc0s64')==b'rd=emmc0s64 riverfeedback=1'
assert len(select(b'x'*583))==599
for invalid in [b'riverfeedback=0',b'rd=emmc0s64 riverfeedback=1',b'x'*592]:
    try:select(invalid)
    except ValueError:pass
    else:raise AssertionError('Duplicate/overlength feedback command line accepted')
print('PASS native feedback opt-in preserves existing command line and rejects duplicates/608-byte overflow')

launchd_path = b'/System/Library/xpc/launchd.plist'
autojoin_path = b'/usr/local/bin/river-wifi-autojoin'
original_config = {'LaunchDaemons': {'existing': {'Label': 'existing'}}, 'BootTasks': ['keep']}
with_launchd = pack([(clock, 0o755, b'clock', 7),
                     (launchd_path, 0o644, plistlib.dumps(original_config), 8),
                     (other, 0o700, b'unchanged', 9)])
autojoin = edit(with_launchd, b'clock', wifi_autojoin=b'autojoin')
files = unpack(autojoin)
assert files[autojoin_path] == (0o755, b'autojoin', 0)
assert files[other] == unpack(with_launchd)[other]
assert files[launchd_path][::2] == (0o644, 8)
config = plistlib.loads(files[launchd_path][1])
job = config['LaunchDaemons'].pop('/System/Library/LaunchDaemons/org.river.wifi-autojoin.plist')
assert job['ProgramArguments'] == [autojoin_path.decode()]
assert job['RunAtLoad'] and job['KeepAlive']
assert config == original_config
for invalid in (base, autojoin):
    try:
        edit(invalid, b'clock', wifi_autojoin=b'autojoin')
    except ValueError:
        pass
    else:
        raise AssertionError('Missing launchd or duplicate Wi-Fi auto-join job was accepted')
print('PASS optional Wi-Fi auto-join job and helper with unrelated launchd jobs preserved')

settings_path = b'/usr/local/lib/libRiverHapticSettings.dylib'
with_settings = edit(base, b'clock', haptic_settings=b'settings')
assert unpack(with_settings) == {**unpack(base), settings_path: (0o755, b'settings', 0)}
try:
    edit(with_settings, b'clock', haptic_settings=b'settings')
except ValueError:
    pass
else:
    raise AssertionError('Duplicate haptic Settings library was accepted')
print('PASS Preferences-only haptic library addition and duplicate rejection')

firmware = {module.AUDIO_METADATA_PATH: b'metadata', module.AUDIO_IMAGE_PATH: b'compressed'}
audio = edit(autojoin, b'clock', adsp=b'boot helper', audio_boot=firmware)
files = unpack(audio)
assert files[module.ADSP_HELPER_PATH] == (0o755, b'boot helper', 0)
assert all(files[name] == (0o644, blob, 0) for name, blob in firmware.items())
config = plistlib.loads(files[launchd_path][1])
job = config['LaunchDaemons'].pop('/System/Library/LaunchDaemons/org.river.audio-startup.plist')
assert job['RunAtLoad'] and not job.get('KeepAlive')
assert job['ProgramArguments'] == [module.ADSP_HELPER_PATH.decode(), '--boot-audio',
                                  *[path.decode() for path in firmware]]
assert config == plistlib.loads(unpack(autojoin)[launchd_path][1])
assert files[other] == unpack(autojoin)[other]
for original, helper in [(base, b'boot helper'), (audio, b'boot helper'), (autojoin, None)]:
    try:
        edit(original, b'clock', adsp=helper, audio_boot=firmware)
    except ValueError:
        pass
    else:
        raise AssertionError('Missing requirement or duplicate audio startup accepted')
print('PASS one-shot audio boot integration and preservation of existing launchd jobs')
