#!/usr/bin/env python3
"""Exit 1 and list every .gz/.bam that does not end with the BGZF end-of-file block (= truncated).
Reads only the last 28 bytes of each file, so thousands of files take seconds. Paths as arguments, or - for stdin."""
import os
import sys

EOF = bytes.fromhex('1f8b08040000000000ff0600424302001b0003000000000000000000')


def complete(path):
    try:
        with open(path, 'rb') as fh:
            fh.seek(-len(EOF), os.SEEK_END)
            return fh.read() == EOF
    except OSError:
        return False


if __name__ == '__main__':
    paths = sys.argv[1:]
    if paths == ['-']:
        paths = [line.strip() for line in sys.stdin if line.strip()]
    bad = [p for p in paths if p.endswith(('.gz', '.bam')) and not complete(p)]
    for p in bad:
        print(f'TRUNCATED: {p}')
    sys.exit(1 if bad else 0)
