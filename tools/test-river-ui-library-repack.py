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

# Check only the two stock Bluetooth jobs are selected for the native launch.
stock_bluetooth = {
    'Label': 'com.apple.bluetoothd', 'ProgramArguments': ['/usr/sbin/bluetoothd'],
    'UserName': 'mobile', 'RunAtLoad': True, 'KeepAlive': {'SuccessfulExit': False},
    'MachServices': {'com.apple.bluetooth.xpc': True, 'com.apple.server.bluetooth.classic.xpc': True},
}
stock_bluetool = {
    'Label': 'com.apple.BlueTool', 'ProgramArguments': ['/usr/sbin/BlueTool', '-R'],
    'UserName': 'mobile', 'EnablePressuredExit': True, 'MachServices': {'com.apple.BlueTool': True},
}
bluetooth_base = plistlib.dumps({
    'LaunchDaemons': {
        module.BLUETOOL_JOB_KEY: stock_bluetool,
        '/System/Library/LaunchDaemons/org.river.existing.plist': {'Label': 'org.river.existing'},
    },
})
bluetooth_container = pack([(clock, 0o755, b'clock', 0),
                            (other, 0o700, b'untouched', 1),
                            (module.LAUNCHD_PATH, 0o644, bluetooth_base, 0)])
native_args = (b'signed native helper', plistlib.dumps(stock_bluetooth))
native = edit(bluetooth_container, b'clock', bluetooth_native=native_args)
native_files = unpack(native)
active_jobs = plistlib.loads(native_files[module.LAUNCHD_PATH][1])['LaunchDaemons']
before_jobs = plistlib.loads(bluetooth_base)['LaunchDaemons']
daemon = active_jobs.pop(module.BLUETOOTH_JOB_KEY)
bluetool = active_jobs.pop(module.BLUETOOL_JOB_KEY)
before_jobs.pop(module.BLUETOOL_JOB_KEY)
assert active_jobs == before_jobs
assert daemon['MachServices'] == stock_bluetooth['MachServices']
assert bluetool['MachServices'] == stock_bluetool['MachServices']
assert daemon['UserName'] == bluetool['UserName'] == 'mobile'
assert daemon['ProgramArguments'] == [module.BLUETOOTH_HELPER_PATH.decode(), '--launch']
assert bluetool['ProgramArguments'] == [module.BLUETOOTH_HELPER_PATH.decode(), '--bluetool']
assert native_files.pop(module.BLUETOOTH_HELPER_PATH) == (0o755, native_args[0], 0)
before_files = unpack(bluetooth_container)
native_launchd = native_files.pop(module.LAUNCHD_PATH)
assert native_launchd[::2] == before_files.pop(module.LAUNCHD_PATH)[::2]
assert native_files == before_files
for original, job in [(base, native_args[1]), (native, native_args[1]),
                      (bluetooth_container, plistlib.dumps({**stock_bluetooth, 'UserName': 'root'}))]:
    try:
        edit(original, b'clock', bluetooth_native=(native_args[0], job))
    except ValueError:
        pass
    else:
        raise AssertionError('Unqualified or duplicate native Bluetooth jobs accepted')
print('PASS native Bluetooth jobs, stock MachServices and UID preservation, and isolated file changes')

preflight_files = unpack(edit(bluetooth_container, b'clock', bluetooth_native=(native_args[0], None)))
assert preflight_files.pop(module.BLUETOOTH_HELPER_PATH) == (0o755, native_args[0], 0)
preflight_launchd = preflight_files.pop(module.LAUNCHD_PATH)
assert preflight_launchd[::2] == native_launchd[::2]
assert preflight_files == before_files
preflight_jobs = plistlib.loads(preflight_launchd[1])['LaunchDaemons']
preflight_job = preflight_jobs.pop(module.BLUETOOTH_PREFLIGHT_JOB_KEY)
assert preflight_jobs == plistlib.loads(bluetooth_base)['LaunchDaemons']
assert preflight_job['ProgramArguments'] == [module.BLUETOOTH_HELPER_PATH.decode(), '--preflight']
assert preflight_job['UserName'] == 'mobile' and preflight_job['RunAtLoad'] is True
assert 'KeepAlive' not in preflight_job and 'MachServices' not in preflight_job
print('PASS mobile Bluetooth preflight preserves stock BlueTool and excludes stock daemon activation')
