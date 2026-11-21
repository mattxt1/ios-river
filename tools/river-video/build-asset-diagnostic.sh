#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then echo 'usage: build-asset-diagnostic.sh host|ios NEW_OUTPUT_DIRECTORY' >&2; exit 2; fi
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
case "$1" in host) sdk=macosx;; ios) sdk=iphoneos;; *) exit 2;; esac
mkdir "$2"
output=$(CDPATH='' cd -- "$2" && pwd -P)
for name in asset-diagnostic elementary; do
    if [ "$sdk" = iphoneos ]; then set -- -arch arm64 -mios-version-min=16.0; else set -- -arch arm64; fi
    xcrun --sdk "$sdk" clang "$@" -O2 -Wall -Wextra -Werror -Wno-deprecated-declarations \
      -fobjc-arc -fno-omit-frame-pointer -framework Foundation -framework AVFoundation \
      -framework CoreMedia -framework CoreVideo -framework VideoToolbox \
      "$here/../../phone-tools/river-video-$name.m" -o "$output/river-video-$name"
    codesign -s - -f "$output/river-video-$name"
    codesign --verify --strict "$output/river-video-$name"
done
if [ "$sdk" = iphoneos ]; then set -- -arch arm64 -mios-version-min=16.0; else set -- -arch arm64; fi
xcrun --sdk "$sdk" clang "$@" -O2 -Wall -Wextra -Werror -fobjc-arc -fno-omit-frame-pointer \
  -dynamiclib -framework Foundation "$here/../../phone-tools/river-video-exception-trace.m" \
  -o "$output/libriver-video-exception-trace.dylib"
codesign -s - -f "$output/libriver-video-exception-trace.dylib"
codesign --verify --strict "$output/libriver-video-exception-trace.dylib"
shasum -a 256 "$output/river-video-asset-diagnostic" "$output/river-video-elementary" "$output/libriver-video-exception-trace.dylib"
