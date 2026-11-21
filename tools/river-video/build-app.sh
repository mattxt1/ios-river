#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then
    echo "usage: $0 PACKET_FIXTURE NEW_BUILD_DIRECTORY" >&2
    exit 2
fi
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
mkdir "$2"
output=$(CDPATH='' cd -- "$2" && pwd -P)
bundle="$output/RiverVideo.app"
mkdir "$bundle"
cp "$1" "$bundle/clip.h264pack"
xcrun --sdk iphoneos clang -arch arm64 -mios-version-min=16.0 -O2 \
    -Wall -Wextra -Werror -Wno-deprecated-declarations -fobjc-arc \
    -framework UIKit -framework Foundation -framework QuartzCore -framework CoreGraphics \
    -framework CoreMedia -framework CoreVideo -framework VideoToolbox \
    "$here/../../phone-tools/river-video-app/App.m" \
    "$here/../../phone-tools/river-video-app/Frames.m" -o "$bundle/RiverVideo"
cat > "$bundle/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>org.codex.river.video</string>
<key>CFBundleExecutable</key><string>RiverVideo</string>
<key>CFBundleName</key><string>River Video</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleVersion</key><string>1</string>
<key>CFBundleShortVersionString</key><string>1.0</string>
<key>MinimumOSVersion</key><string>16.0</string>
<key>UIDeviceFamily</key><array><integer>1</integer></array>
<key>UILaunchScreen</key><dict/>
<key>UISupportedInterfaceOrientations</key><array><string>UIInterfaceOrientationPortrait</string></array>
<key>UIRequiresFullScreen</key><true/>
</dict></plist>
PLIST
plutil -lint "$bundle/Info.plist"
codesign -s - -f "$bundle"
codesign --verify --strict "$bundle"
tar -cf "$output/RiverVideo.tar" -C "$output" RiverVideo.app
shasum -a 256 "$bundle/RiverVideo" "$bundle/clip.h264pack" "$output/RiverVideo.tar"
