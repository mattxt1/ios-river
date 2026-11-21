#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then echo 'usage: build-player-diagnostic.sh host|ios NEW_OUTPUT_DIRECTORY' >&2; exit 2; fi
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
case "$1" in host) sdk=macosx;; ios) sdk=iphoneos;; *) exit 2;; esac
mkdir "$2"
output=$(CDPATH='' cd -- "$2" && pwd -P)
if [ "$sdk" = iphoneos ]; then set -- -arch arm64 -mios-version-min=16.0; else set -- -arch arm64; fi
xcrun --sdk "$sdk" clang "$@" -O2 -Wall -Wextra -Werror -Wno-deprecated-declarations \
 -fobjc-arc -fno-omit-frame-pointer -framework Foundation -framework AVFoundation \
 -framework CoreMedia -framework CoreVideo -framework VideoToolbox -framework QuartzCore \
 "$here/../../phone-tools/river-video-player-diagnostic.m" \
 "$here/../../phone-tools/river-video-exception-trace.m" -o "$output/river-video-player-diagnostic"
codesign -s - -f "$output/river-video-player-diagnostic"
codesign --verify --strict "$output/river-video-player-diagnostic"
shasum -a 256 "$output/river-video-player-diagnostic"
