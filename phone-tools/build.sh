#!/bin/sh
# Build River's on-phone tools for iOS 16 arm64, signed ad hoc (with NAME-ents.plist
# when there is one), into ../../userland/tools/out (not in git).
#   rput     PATH MODE < data: install a file over SSH (iOS has no cat/chmod)
#   oslog    [-t SECS] [-l] [PROC...]: stream the unified log      (from NWylynko/ios-flame)
#            -w -t SECS: capture wallpaper lifecycle with separate event and receipt clocks
#            -b -w -t SECS: boot-armed wallpaper markers in a private on-device file
#   exq      extension records per point (EXQ_POINTS=1)            (from NWylynko/ios-flame)
#   psx      processes without /proc; psx -k NAME kills            (from NWylynko/ios-flame)
#   pstack   PID: thread backtraces                                (from NWylynko/ios-flame)
#   libcgprobe.dylib: logs failed CGBitmapContextCreate calls with unslid return
#            addresses (load with riverenv=PROC:DYLD_INSERT_LIBRARIES=/usr/local/lib/libcgprobe.dylib)
# Install: tools/river-ssh 'rput /usr/local/bin/NAME 755' < ../userland/tools/out/NAME
set -eu
cd "$(dirname "$0")"
out=../../userland/tools/out
mkdir -p "$out"
cc() { xcrun --sdk iphoneos clang -arch arm64 -mios-version-min=16.0 -O2 -Wall "$@"; }
sign() {
	if [ -f "$1-ents.plist" ]; then codesign -f -s - --entitlements "$1-ents.plist" "$out/$1"
	else codesign -f -s - "$out/$1"; fi
}
for c in rput rget psx pstack vibrate fops river-flash-survey river-qg-log river-torch-test river-audio-survey river-codec-probe river-codec-clock river-wifi-check river-wifi-state; do cc -o "$out/$c" "$c.c"; sign "$c"; done
cc -lz -o "$out/river-adsp-status" river-adsp-status.c
sign river-adsp-status
cc -lproc -o "$out/river-kmsg" river-kmsg.c
sign river-kmsg
for m in oslog exq dumpcls; do cc -fobjc-arc -framework Foundation -o "$out/$m" "$m.m"; sign "$m"; done
cc -Wno-deprecated-declarations -dynamiclib -install_name /usr/local/lib/libcgprobe.dylib \
	-framework UIKit -framework CoreGraphics -framework CoreFoundation -o "$out/libcgprobe.dylib" cgprobe.c
codesign -f -s - "$out/libcgprobe.dylib"
cc -fobjc-arc -framework Foundation -larchive -o "$out/appinstall" appinstall.m
sign appinstall
cc -fobjc-arc -framework Foundation -o "$out/applaunch" applaunch.m
sign applaunch
cc -o "$out/btaudio-toggle" btaudio-toggle.c
sign btaudio-toggle
cc -framework IOKit -o "$out/netprobe" netprobe.c
sign netprobe
# iOS SDK omits net/route.h; the host Darwin header supplies the verified
# read-only route-dump ABI (the inspector statically checks rt_msghdr size).
cc -idirafter "$(xcrun --sdk macosx --show-sdk-path)/usr/include" \
 -framework CoreFoundation -o "$out/river-network-config-state" river-network-config-state.c
sign river-network-config-state
cc -framework CoreFoundation -o "$out/river-dns-state" river-dns-state.c
sign river-dns-state
cc -framework Foundation -framework AVFoundation -o "$out/river-media-capability" river-media-capability.m
sign river-media-capability
cc -o "$out/river-audio-test" river-audio-test.c
sign river-audio-test
for m in river-play-sound river-record-sound; do
 cc -fobjc-arc -framework Foundation -framework AVFoundation -framework AudioToolbox -o "$out/$m" "$m.m"
 sign "$m"
done
ls -l "$out"

# Read-only native DHCP summary and media link state.
cc -idirafter "$(xcrun --sdk macosx --show-sdk-path)/usr/include" \
 -framework CoreFoundation -o "$out/river-ipconfig-state" river-ipconfig-state.c
sign river-ipconfig-state
