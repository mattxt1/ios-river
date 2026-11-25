#!/usr/bin/env python3
"""Compare one retained Venus linear NV12 frame with a packed NV12 reference."""

import argparse
import hashlib
import json
from pathlib import Path


def digest(values):
    return hashlib.sha256(values).hexdigest()


def compare(frame, reference, width, height, offset, payload):
    if not 0 < width <= 4096 or not 0 < height <= 2176 or (width | height) & 1:
        raise ValueError('Expected an even, in-range coded frame size')
    if offset < 0 or payload < 0 or offset + payload > len(frame):
        raise ValueError('Reported completion exceeds capture')
    stride = (width + 127) & ~127
    chroma = stride * ((height + 31) & ~31)
    end = chroma + stride * (height // 2 - 1) + width
    if payload < end or len(reference) != width * (height + height // 2):
        raise ValueError('Incomplete visible NV12 planes')
    result = {}
    for name, start, rows, reference_start in (
        ('y', 0, height, 0), ('uv', chroma, height // 2, width * height)
    ):
        observed = b''.join(frame[offset + start + row * stride:offset + start + row * stride + width]
                            for row in range(rows))
        expected = reference[reference_start:reference_start + width * rows]
        different_bytes = max_difference = 0
        for actual, wanted in zip(observed, expected, strict=True):
            difference = abs(actual - wanted)
            different_bytes += difference != 0
            max_difference = max(max_difference, difference)
        result[name] = {'actual_sha256': digest(observed), 'reference_sha256': digest(expected),
                        'different_bytes': different_bytes, 'max_absolute_difference': max_difference}
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('frame', type=Path)
    parser.add_argument('reference', type=Path)
    parser.add_argument('--width', type=int, required=True)
    parser.add_argument('--height', type=int, required=True)
    parser.add_argument('--offset', type=int, required=True)
    parser.add_argument('--payload', type=int, required=True)
    args = parser.parse_args()
    if args.frame.stat().st_size > 32 * 1024 * 1024 or args.reference.stat().st_size > 16 * 1024 * 1024:
        parser.error('Frame file exceeds the supported capture limit')
    result = compare(args.frame.read_bytes(), args.reference.read_bytes(), args.width, args.height,
                     args.offset, args.payload)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
