#!/usr/bin/env python3
"""Split a genome into calling chunks.

Sequences >= --min-chr are cut into equal pieces of at most about --chunk bp. With --fasta, each cut moves to the
middle of the nearest run of >= 100 N within 20% of a piece: no read spans such a gap, so no variant can sit on the
cut. Without a gap in reach the cut stays where it is and is reported. Shorter sequences (unplaced scaffolds,
organelles) stay in the reference for alignment only, or with --scaffolds yes are packed whole into bins.

  make_ranges.py --fai REF.fai --chunk 50000000 --min-chr 5000000 [--fasta REF] --out RANGES --intervals intervals
  make_ranges.py --verify --fai REF.fai --min-chr 5000000 --out RANGES      every chromosome covered exactly once?
"""
import argparse
import glob
import os
import re
import sys

MIN_GAP = 100


def read_fai(path):
    with open(path) as fh:
        for line in fh:
            f = line.rstrip('\n').split('\t')
            yield f[0], int(f[1]), int(f[2]), int(f[3]), int(f[4])


def window(fh, rec, start, end):
    """Bases start..end (1-based, inclusive) of one sequence, read directly through the .fai offsets."""
    _, _, offset, bases, width = rec
    first = offset + (start - 1) // bases * width + (start - 1) % bases
    last = offset + (end - 1) // bases * width + (end - 1) % bases
    fh.seek(first)
    return fh.read(last - first + 1).replace(b'\n', b'').replace(b'\r', b'')


def cut_points(rec, chunk, fh):
    """End positions of all pieces but the last, and how many cuts had no gap in reach."""
    length = rec[1]
    n = -(-length // chunk)
    piece = length / n
    cuts, no_gap = [], 0
    for i in range(1, n):
        target = round(i * piece)
        cut = target
        if fh is not None:
            reach = int(piece * 0.2)
            lo, hi = max(1, target - reach), min(length, target + reach)
            gaps = [(lo + m.start() + lo + m.end() - 1) // 2
                    for m in re.finditer(rb'[Nn]{%d,}' % MIN_GAP, window(fh, rec, lo, hi))]
            if gaps:
                cut = min(gaps, key=lambda g: abs(g - target))
            else:
                no_gap += 1
        else:
            no_gap += 1
        cuts.append(cut)
    return cuts, no_gap


def make(a):
    os.makedirs(a.intervals, exist_ok=True)
    for old in glob.glob(os.path.join(a.intervals, 'scaffolds_*.list')):
        os.remove(old)
    fh = open(a.fasta, 'rb') if a.fasta else None
    out, blind, skipped, skipped_bp = [], 0, 0, 0
    bins, bin_len = [], 0
    for rec in read_fai(a.fai):
        name, length = rec[0], rec[1]
        if length >= a.min_chr:
            cuts, no_gap = cut_points(rec, a.chunk, fh)
            blind += no_gap
            start = 1
            for end in cuts + [length]:
                out.append(f'{name}:{start}-{end}')
                start = end + 1
        elif a.scaffolds == 'yes':
            if not bins or bin_len + length > a.chunk:
                bins.append([])
                bin_len = 0
            bins[-1].append(name)
            bin_len += length
        else:
            skipped += 1
            skipped_bp += length
    for i, names in enumerate(bins, 1):
        label = f'scaffolds_{i:03d}'
        with open(os.path.join(a.intervals, label + '.list'), 'w') as o:
            o.write('\n'.join(names) + '\n')
        out.append(label)
    if not out:
        sys.exit(f'ERROR: no sequence is >= {a.min_chr} bp; lower MIN_CHR_LEN or set INCLUDE_SCAFFOLDS=yes')
    with open(a.out, 'w') as o:
        o.write('\n'.join(out) + '\n')
    n_chr = sum(':' in r for r in out)
    print(f'{len(out)} ranges: {n_chr} chromosome pieces, {len(bins)} scaffold bins')
    if skipped:
        print(f'not called (alignment only): {skipped} short sequences, {skipped_bp / 1e6:.1f} Mb')
    if blind:
        print(f'WARN: {blind} cut(s) are not in an N gap. HaplotypeCaller may differ slightly right at those borders; '
              'duplicates are still excluded (STARTS_IN) and checked after merging.')


def verify(a):
    want = {r[0]: r[1] for r in read_fai(a.fai) if r[1] >= a.min_chr}
    seen, bad = {}, []
    with open(a.out) as fh:
        for line in fh:
            m = re.fullmatch(r'(.+):(\d+)-(\d+)', line.strip())
            if m:
                seen.setdefault(m[1], []).append((int(m[2]), int(m[3])))
    for name, length in want.items():
        pos = 0
        for s, e in sorted(seen.pop(name, [])):
            if s != pos + 1 or e < s:
                bad.append(f'{name}: gap or overlap at {pos}..{s}')
            pos = e
        if pos != length:
            bad.append(f'{name}: covered to {pos}, length {length}')
    bad += [f'{name}: not a chromosome of this reference' for name in seen]
    for b in bad:
        print('BAD RANGES', b)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--fai', required=True)
    p.add_argument('--fasta')
    p.add_argument('--chunk', type=int, default=50_000_000)
    p.add_argument('--min-chr', type=int, default=5_000_000)
    p.add_argument('--scaffolds', choices=['yes', 'no'], default='no')
    p.add_argument('--out', default='RANGES')
    p.add_argument('--intervals', default='intervals')
    p.add_argument('--verify', action='store_true')
    args = p.parse_args()
    verify(args) if args.verify else make(args)
