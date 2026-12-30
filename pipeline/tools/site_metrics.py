#!/usr/bin/env python3
"""Distributions of the hard-filter annotations, so thresholds are chosen from the data, not from generic defaults.

Input: gzipped tables from the sitestats step (raw biallelic SNPs, every Nth or all). Read in blocks, so "all SNPs"
of a big genome needs no more memory than a sample.

Writes OUT.png/.pdf  one density panel per annotation; dashed line = threshold, grey = removed side
       OUT.txt       quantiles, % removed by each test (in total, and by that test only), a table of alternative cuts
       site_dp.env   (--write-dp) the INFO/DP window of this cohort: median x 0.5 ... median x 2
A missing annotation never removes a site, as in bcftools.

  mapa plot --callset NAME --set QD_MIN=20 --set MQ_MIN=50     try thresholds without saving anything
"""
import argparse
import gzip
import os
import re
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chartstyle import BLUE, FILL, INK, MUTED, OUT, plt, save             # noqa: E402

COLS = ['QUAL', 'DP', 'MQ', 'MQRankSum', 'SOR', 'FS', 'QD', 'ReadPosRankSum']
# annotation: (threshold key, side that fails, plotted range, log axis, alternative cuts for the table, GATK generic)
TESTS = {
    'QD': ('QD_MIN', '<', (0, 45), False, (2, 5, 10, 15, 20, 25), 2),
    'MQ': ('MQ_MIN', '<', (0, 65), False, (30, 40, 45, 50, 55), 40),
    'FS': ('FS_MAX', '>', (0.1, 300), True, (10, 20, 40, 60, 100), 60),
    'SOR': ('SOR_MAX', '>', (0, 6), False, (1.5, 2, 2.5, 3, 4), 3),
    'QUAL': ('QUAL_MIN', '<', (10, 1e5), True, (30, 50, 100, 140, 300), 30),
    'MQRankSum': ('MQRS_MIN', '<', (-8, 6), False, (-12.5, -8, -5, -2.5), -12.5),
}
MISSING = re.compile(rb'(?<![^\t\n])\.(?![^\t\n])')
FIRST_TWO = re.compile(rb'(?m)^[^\t\n]*\t[^\t\n]*\t')


def blocks(paths, size=1 << 24):
    """Arrays of shape (sites, 8). Also reads the older tables that start with CHROM and POS."""
    for path in paths:
        with gzip.open(path, 'rb') as fh:
            head = fh.readline().decode().split()
            two = head[:2] == ['CHROM', 'POS']
            if (head[2:] if two else head) != COLS:
                sys.exit(f'ERROR: unexpected columns in {path}: {head}')
            rest = b''
            while True:
                raw = fh.read(size)
                text = rest + raw
                if raw:
                    cut = text.rfind(b'\n') + 1
                    text, rest = text[:cut], text[cut:]
                if text.strip():
                    if two:
                        text = FIRST_TWO.sub(b'', text)
                    a = np.fromstring(MISSING.sub(b'nan', text).decode(), sep=' ')
                    if a.size % len(COLS):
                        sys.exit(f'ERROR: broken table {path}')
                    yield a.reshape(-1, len(COLS))
                if not raw:
                    break


class Thinned:
    """At most ~4 M rows, evenly spread, for curves and quantiles; counts are always made on all rows."""
    def __init__(self, limit=4_000_000):
        self.limit, self.step, self.parts, self.n, self.seen = limit, 1, [], 0, 0

    def add(self, a):
        keep = a[(-self.seen) % self.step::self.step]
        self.seen += len(a)
        self.parts.append(keep.astype(np.float32))
        self.n += len(keep)
        if self.n > self.limit:
            whole = np.concatenate(self.parts)[::2]
            self.parts, self.n, self.step = [whole], len(whole), self.step * 2

    def get(self):
        return np.concatenate(self.parts)


def failing(v, side, t):
    with np.errstate(invalid='ignore'):
        return v < t if side == '<' else v > t


def density(x, lo, hi, log):
    if log:
        x, lo, hi = np.log10(x[x > 0]), np.log10(lo), np.log10(hi)
    x = x[(x >= lo) & (x <= hi)]
    h, e = np.histogram(x, bins=400, range=(lo, hi), density=True)
    k = np.exp(-0.5 * (np.arange(-12, 13) / 4) ** 2)
    h = np.convolve(h, k / k.sum(), mode='same')
    m = (e[:-1] + e[1:]) / 2
    return (10 ** m if log else m), h


def qd_valley(qd):
    """QD is usually two humps (weak and solid sites). Return the valley between them, or None."""
    x, y = density(qd, 0, 45, False)
    top = int(np.argmax(y))
    left = (x > 1) & (x < x[top])
    if left.sum() < 10:
        return None
    i = np.flatnonzero(left)
    v = i[np.argmin(y[i])]
    hump = y[(x > 0.5) & (x < x[v])]
    # a real hump: visibly higher than the valley, and at least 3% of the sites
    if hump.size and hump.max() > 1.15 * y[v] and np.mean(qd < x[v]) >= 0.03:
        return float(x[v])
    return None


def read_env(path):
    out = {}
    if path and os.path.isfile(path):
        for line in open(path):
            m = re.match(r'([A-Z_]+)=(-?[\d.]+)', line)
            if m:
                out[m[1]] = float(m[2])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('tables', nargs='+')
    ap.add_argument('--params', help='thresholds to draw (filter_params.env); default: GATK generic values')
    ap.add_argument('--set', action='append', default=[], metavar='KEY=VALUE')
    ap.add_argument('--every', default='?')
    ap.add_argument('--dp-low', type=float, default=0.5)
    ap.add_argument('--dp-high', type=float, default=2)
    ap.add_argument('--write-dp')
    ap.add_argument('--n-samples', type=int, default=0)
    ap.add_argument('--title', default='')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()

    th = {t[0]: float(t[5]) for t in TESTS.values()}
    source = 'GATK generic start values' if not (a.params or a.set) else 'chosen values'
    th.update({k: v for k, v in read_env(a.params).items() if k in th})
    for kv in a.set:
        k, _, v = kv.partition('=')
        if k not in th:
            sys.exit(f'ERROR: unknown threshold {k}; known: {", ".join(th)}')
        th[k] = float(v)

    # Pass 1: a thinned copy for the curves, and the depth median that defines the window
    thin = Thinned()
    for b in blocks(a.tables):
        thin.add(b)
    s, n = thin.get(), thin.seen
    if n < 1000:
        sys.exit(f'ERROR: only {n} SNPs; too few to choose thresholds')
    col = {c: s[:, i] for i, c in enumerate(COLS)}
    dp = col['DP'][~np.isnan(col['DP'])]
    med = float(np.median(dp))
    dp_lo, dp_hi = int(med * a.dp_low), int(med * a.dp_high + 0.5)

    # Pass 2: exact counts over every row
    names = ['DP'] + list(TESTS)
    alone, only, missing = dict.fromkeys(names, 0), dict.fromkeys(names, 0), dict.fromkeys(names, 0)
    alt = {(c, t): 0 for c, v in TESTS.items() for t in v[4]}
    removed = 0
    for b in blocks(a.tables):
        v = {c: b[:, i] for i, c in enumerate(COLS)}
        with np.errstate(invalid='ignore'):
            f = {'DP': (v['DP'] < dp_lo) | (v['DP'] > dp_hi)}
        for c, (key, side, *_rest) in TESTS.items():
            f[c] = failing(v[c], side, th[key])
            for t in TESTS[c][4]:
                alt[c, t] += int(failing(v[c], side, t).sum())
        total = sum(x.astype(np.int8) for x in f.values())
        removed += int((total > 0).sum())
        for c in names:
            alone[c] += int(f[c].sum())
            only[c] += int((f[c] & (total == 1)).sum())
            missing[c] += int(np.isnan(v[c]).sum())
    pct = lambda k: 100 * k / n
    valley = qd_valley(col['QD'][~np.isnan(col['QD'])])

    # ---------- report
    out = [f'{a.title}', f'{n:,} raw biallelic SNPs (every {a.every}. SNP of the raw VCFs)   thresholds: {source}', '',
           f'{"":<11}{"missing":>8}{"1%":>9}{"5%":>9}{"25%":>9}{"median":>9}{"75%":>9}{"95%":>9}{"99%":>9}   {"fails if":<13}{"removes":>8}{"only this":>11}']
    for c in names:
        x = col[c][~np.isnan(col[c])]
        q = np.percentile(x, [1, 5, 25, 50, 75, 95, 99]) if x.size else [np.nan] * 7
        rule = f'<{dp_lo} or >{dp_hi}' if c == 'DP' else f'{TESTS[c][1]} {th[TESTS[c][0]]:g}'
        out.append(f'{c:<11}{pct(missing[c]):>7.1f}%' + ''.join(f'{y:>9.4g}' for y in q)
                   + f'   {rule:<13}{pct(alone[c]):>7.1f}%{pct(only[c]):>10.1f}%')
    out += ['', f'All tests together remove {pct(removed):.1f}% and keep {100 - pct(removed):.1f}% (about {(n - removed) * (int(a.every) if a.every.isdigit() else 1):,} SNPs).',
            '', 'Alternative cuts, % of SNPs each one removes on its own:']
    for c, (key, side, _r, _l, cuts, _g) in TESTS.items():
        out.append(f'  {c:<10}' + '   '.join(f'{side}{t:g}: {pct(alt[c, t]):.1f}%' for t in cuts))
    out += ['']
    if valley:
        out.append(f'QD has two humps with a valley at {valley:.1f}: a cut there separates weak from solid sites.')
    else:
        out.append('QD shows no clear valley between two humps: judge the cut from the panel.')
    out.append('How to read the panels: put a cut at a feature of the curve (valley, shoulder, start of the tail), not at a round number.')
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    with open(a.out + '.txt', 'w') as fh:
        fh.write('\n'.join(out) + '\n')
    print('\n'.join(out))

    # ---------- figure
    fig, axes = plt.subplots(4, 2, figsize=(10.5, 11))
    axes = axes.ravel()
    panels = [('DP', None, None, (0, 3 * med), False)] + [(c, t[0], t[1], t[2], t[3]) for c, t in TESTS.items()]
    for ax, (c, key, side, rng, log) in zip(axes, panels):
        x = col[c][~np.isnan(col[c])]
        if c == 'QUAL':
            rng = (rng[0], max(1e3, float(np.percentile(x, 99.5))))
        xs, ys = density(x, *rng, log)
        ax.fill_between(xs, ys, color=FILL, lw=0)
        ax.plot(xs, ys, color=BLUE, lw=1.8)
        cuts = [(dp_lo, '<'), (dp_hi, '>')] if c == 'DP' else [(th[key], side)]
        for t, sd in cuts:
            if rng[0] <= t <= rng[1]:
                ax.axvline(t, color=INK, ls=(0, (4, 3)), lw=1.4)
            lo, hi = (rng[0], min(max(t, rng[0]), rng[1])) if sd == '<' else (max(min(t, rng[1]), rng[0]), rng[1])
            ax.axvspan(lo, hi, color=OUT, lw=0, zorder=0)
        rule = f'{dp_lo:,} to {dp_hi:,} kept' if c == 'DP' else f'{side} {th[key]:g} fails'
        ax.set_title(f'{c}: {rule}, removes {pct(alone[c]):.1f}%')
        if log:
            ax.set_xscale('log')
        ax.set_xlim(rng)
        ax.set_ylim(0, None)
        ax.set_yticks([])
        ax.grid(axis='y', visible=False)
        note = []
        if missing[c] > 0.01 * n:
            note.append(f'absent at {pct(missing[c]):.0f}% of sites')
        if c == 'FS':
            note.append(f'FS = 0 at {100 * np.mean(x == 0):.0f}% (not on a log axis)')
        if c == 'QD' and valley:
            note.append(f'valley at {valley:.1f}')
        ax.set_xlabel({'DP': 'INFO/DP, reads summed over all samples'}.get(c, c) + (f'  ({"; ".join(note)})' if note else ''))
    axes[-1].axis('off')
    axes[-1].text(0, 0.92, f'{100 - pct(removed):.1f}%', fontsize=30, weight='bold', va='top', transform=axes[-1].transAxes)
    axes[-1].text(0, 0.62, f'of {n:,} raw SNPs pass all tests together\n\nBlue: density of the raw SNPs. Dashed line: threshold.\n'
                  f'Grey: removed side. A site without the annotation\nis never removed by that test.\nThresholds shown: {source}.',
                  color=MUTED, va='top', transform=axes[-1].transAxes, linespacing=1.5)
    fig.suptitle(a.title, x=0.01, ha='left', fontsize=12, weight='bold')
    fig.tight_layout(rect=(0, 0, 1, 0.985))
    save(fig, a.out)
    print(f'\nWrote {a.out}.png, .pdf, .txt')

    if a.write_dp:
        with open(a.write_dp, 'w') as fh:
            fh.write(f'# Written by mapa sitestats on {time.strftime("%Y-%m-%d %H:%M")}. Valid only for this cohort.\n'
                     f'# median INFO/DP {med:.0f} over {n:,} SNPs, {a.n_samples} samples; window {dp_lo}-{dp_hi}\n'
                     f'SITE_DP_SAMPLES={a.n_samples}\nMIN_SITE_DP={dp_lo}\nMAX_SITE_DP={dp_hi}\n')
        print(f'Wrote {a.write_dp}: depth window {dp_lo}-{dp_hi}')


if __name__ == '__main__':
    main()
