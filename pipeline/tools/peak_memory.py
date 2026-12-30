#!/usr/bin/env python3
"""Peak memory per container from memwatch.sh, largest first."""
import re
import sys

UNIT = {'B': 1, 'KIB': 2**10, 'MIB': 2**20, 'GIB': 2**30, 'TIB': 2**40, 'KB': 1e3, 'MB': 1e6, 'GB': 1e9}


def gib(text):
    m = re.match(r'([\d.]+)\s*([A-Za-z]+)', text.strip())
    return float(m.group(1)) * UNIT[m.group(2).upper()] / 2**30 if m else 0.0


def peaks(path):
    """{container name: (peak GiB, limit GiB)}"""
    out = {}
    with open(path) as fh:
        for line in fh:
            f = line.rstrip('\n').split('\t')
            if len(f) < 3 or '/' not in f[2]:
                continue
            used, limit = (gib(x) for x in f[2].split('/', 1))
            if used >= out.get(f[1], (0, 0))[0]:
                out[f[1]] = (used, limit)
    return out


if __name__ == '__main__':
    p = peaks(sys.argv[1])
    print('peak_GiB  limit_GiB  container')
    for name, (used, limit) in sorted(p.items(), key=lambda x: -x[1][0])[:15]:
        print(f'{used:8.1f}  {limit:9.1f}  {re.sub(r"_[0-9]+_[0-9]+$", "", name)}')
    if not p:
        print('(no samples: the jobs were shorter than the sampling interval)')
