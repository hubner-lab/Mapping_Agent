#!/usr/bin/env python3
"""Per-sample QC on raw genotypes, read from stdin (one SNP per line, GT:AD:DP per sample).

  het        heterozygous calls / called genotypes. High in an inbred collection = contaminated, mixed or outcrossed
  het_minor  median share of the RARER allele among the reads of heterozygous calls. A true diploid heterozygote gives
             0.4 to 0.5; foreign reads in the minority give clearly less. (The plain share of alternative reads would
             average out: a contaminated line has as many calls at 0.75 as at 0.25.)
  missing    no call; follows depth
Compare samples only within one VCF: the rates change with the sample set and with the reference.
At low depth the allele balance of called heterozygotes is pushed towards 0.5 (a call needs several alternative
reads), so it is read only at genotypes with at least --min-ab-dp reads.
"""
import argparse
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chartstyle import BLUE, INK, MUTED, ORANGE, plt, save                # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--samples', required=True)
    ap.add_argument('--min-ab-dp', type=int, default=25)
    ap.add_argument('--inbred', default='yes')
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    names = [x.strip() for x in open(a.samples) if x.strip()]
    n = len(names)
    called, het, miss = (np.zeros(n, int) for _ in range(3))
    dp_hist = np.zeros((n, 1001), int)
    ab = [np.zeros(101, int) for _ in names]
    sites = 0
    for line in sys.stdin:
        f = line.rstrip('\n').rstrip('\t').split('\t')
        if len(f) != n:
            sys.exit(f'ERROR: {len(f)} genotypes in a line, expected {n}')
        sites += 1
        for i, x in enumerate(f):
            gt, ad, dp = x.split(':')
            dp = int(dp) if dp.isdigit() else 0
            dp_hist[i, min(dp, 1000)] += 1
            al = gt.replace('|', '/').split('/')
            if '.' in al:
                miss[i] += 1
                continue
            called[i] += 1
            if len(set(al)) > 1:
                het[i] += 1
                if dp >= a.min_ab_dp and ',' in ad:
                    r = [int(v) if v.isdigit() else 0 for v in ad.split(',')[:2]]
                    if sum(r):
                        ab[i][round(100 * min(r) / sum(r))] += 1
    if not sites:
        sys.exit('ERROR: no biallelic SNPs arrived')

    def hist_median(h):
        return int(np.searchsorted(np.cumsum(h), h.sum() / 2)) if h.sum() else None

    het_rate = het / np.maximum(called, 1)
    missing = miss / sites
    depth = [hist_median(h) for h in dp_hist]
    abm = [hist_median(h) / 100 if h.sum() >= 50 else None for h in ab]
    med = float(np.median(het_rate))
    mad = float(np.median(np.abs(het_rate - med))) * 1.4826
    hi = max(med + 5 * mad, med * 2, med + 0.02)      # clearly outside the bulk, also when the bulk is very tight
    rows = []
    for i, s in enumerate(names):
        why = []
        if het_rate[i] > hi:
            why.append(f'het {het_rate[i]:.1%}, cohort {med:.1%}')
            if abm[i] is not None:
                why.append(f'rarer allele {abm[i]:.0%} of the reads ' + ('(foreign reads in the minority: contamination)' if abm[i] < 0.35
                                                                         else '(real heterozygosity, or a 50:50 mix)'))
        if a.inbred == 'no' and het_rate[i] < med / 3:
            why.append(f'het {het_rate[i]:.1%}, far below the cohort {med:.1%} (inbred or allele dropout)')
        if missing[i] > max(0.3, 2 * float(np.median(missing))):
            why.append(f'missing {missing[i]:.0%}')
        rows.append((s, depth[i], missing[i], het_rate[i], abm[i], 'FLAG ' + '; '.join(why) if why else 'ok'))
    with open(a.out + '.tsv', 'w') as fh:
        fh.write('sample\tmedian_dp\tmissing\thet\thet_minor_dp%d\tstatus\n' % a.min_ab_dp)
        for r in rows:
            fh.write(f'{r[0]}\t{r[1]}\t{r[2]:.4f}\t{r[3]:.4f}\t{"NA" if r[4] is None else f"{r[4]:.2f}"}\t{r[5]}\n')
    print(f'{sites:,} SNPs, {n} samples: median het {med:.2%}, median missing {np.median(missing):.1%}, flag above het {hi:.2%}')
    for r in rows:
        if r[-1] != 'ok':
            print(f'  {r[0]}: {r[-1]}')
    if not any(r[-1] != 'ok' for r in rows):
        print('  no sample stands out')

    bad = np.array([r[-1] != 'ok' for r in rows])
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 4.2))
    for ax, (y, label, title) in zip(axes, (
            (100 * het_rate, 'heterozygous calls, %', 'Heterozygosity: inbred lines should sit low together' if a.inbred == 'yes' else 'Heterozygosity'),
            (100 * missing, 'missing genotypes, %', 'Missing calls should fall as depth rises'))):
        x = np.array(depth, float)
        ax.scatter(x[~bad], y[~bad], s=36, color=BLUE, edgecolor='white', linewidth=1, label='ok')
        if bad.any():
            ax.scatter(x[bad], y[bad], s=52, color=ORANGE, marker='D', edgecolor='white', linewidth=1, label='flagged')
            for i in np.flatnonzero(bad)[:12]:
                ax.annotate(names[i], (x[i], y[i]), xytext=(6, 4), textcoords='offset points', fontsize=8, color=INK)
            ax.legend()
        ax.set_xlabel('median read depth at SNPs')
        ax.set_ylabel(label)
        ax.set_title(title)
        ax.set_ylim(-0.03 * max(1e-9, float(y.max())), None)      # points at zero stay fully visible
        ax.margins(x=0.08)
    axes[0].axhline(100 * hi, color=MUTED, ls=(0, (4, 3)), lw=1)
    fig.tight_layout()
    save(fig, a.out)


if __name__ == '__main__':
    main()
