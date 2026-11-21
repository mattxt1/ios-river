#!/bin/sh
# Prepare a self-contained test directory from a pinned h264bsd checkout.
set -eu
if [ "$#" -ne 2 ]; then
    echo "usage: $0 H264BSD_CHECKOUT NEW_OUTPUT_DIR" >&2
    exit 2
fi
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
upstream=$1
output=$2
revision=42bcb5d753ad86d84903354bf3c68423c28adb7b
git -C "$upstream" cat-file -e "$revision^{commit}"
mkdir "$output"
for file in index.html software.html software.js server.js test-software.cjs; do
    cp "$here/$file" "$output/$file"
done
for file in h264bsd_wasm.js h264bsd_wasm.wasm h264bsd_decoder.js; do
    git -C "$upstream" show "$revision:wasm/$file" > "$output/$file"
done
git -C "$upstream" show "$revision:LICENSE.md" > "$output/h264bsd-LICENSE.md"

ffmpeg -hide_banner -loglevel error -f lavfi -i testsrc2=size=320x180:rate=24 \
    -t 4 -an -c:v libx264 -profile:v baseline -level:v 3.0 -pix_fmt yuv420p \
    -preset medium -crf 20 -movflags +faststart "$output/clip.mp4"
ffmpeg -hide_banner -loglevel error -i "$output/clip.mp4" -map 0:v:0 -c copy \
    -bsf:v h264_mp4toannexb -an -f h264 "$output/clip.h264"

for name in decode pixel elementary surface-roundtrip; do
    frameworks="-framework Foundation -framework CoreVideo"
    case "$name" in
        decode|elementary) frameworks="$frameworks -framework AVFoundation -framework CoreMedia -framework VideoToolbox" ;;
        pixel|surface-roundtrip) frameworks="$frameworks -framework IOSurface" ;;
    esac
    # The framework list above consists only of fixed arguments.
    xcrun --sdk iphoneos clang -arch arm64 -mios-version-min=16.0 -O2 \
        -Wall -Wextra -Werror -Wno-deprecated-declarations -fobjc-arc $frameworks \
        "$here/../../phone-tools/river-video-$name.m" -o "$output/river-video-$name"
    codesign -s - -f "$output/river-video-$name"
    codesign --verify --strict "$output/river-video-$name"
done

xcrun --sdk iphoneos clang -arch arm64 -mios-version-min=16.0 -O2 \
    -Wall -Wextra -Werror -dynamiclib -framework CoreVideo -framework IOSurface \
    "$here/../../phone-tools/river-video-cv-trace.c" -o "$output/libriver-video-cv-trace.dylib"
codesign -s - -f "$output/libriver-video-cv-trace.dylib"
codesign --verify --strict "$output/libriver-video-cv-trace.dylib"

python3 "$here/extract-fixture.py" "$output/clip.mp4" "$output/clip.h264pack"
