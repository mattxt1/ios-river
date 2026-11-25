#!/usr/bin/env python3
"""Build the reporting state machine directly from the XNU patch."""

from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    patch = ROOT / 'xnu/patches/0373-river-bluetooth-reporting-compat.patch'
    header_diff = patch.read_text().split('+++ b/bsd/dev/river_bt_reporting.h\n', 1)[1]
    header = '\n'.join(line[1:] for line in header_diff.splitlines() if line.startswith('+')) + '\n'
    with tempfile.TemporaryDirectory(dir=ROOT.parent, prefix='river-bt-reporting-test-') as scratch:
        workspace = Path(scratch)
        include = workspace / 'bsd/dev'
        include.mkdir(parents=True)
        (include / 'river_bt_reporting.h').write_text(header)
        test = workspace / 'reporting-test'
        subprocess.run(['clang', '-Wall', '-Wextra', '-Werror', '-fsanitize=address,undefined',
                        '-I', str(workspace), str(HERE / 'test.c'), '-o', str(test)], check=True)
        subprocess.run([str(test)], check=True)


if __name__ == '__main__':
    main()
