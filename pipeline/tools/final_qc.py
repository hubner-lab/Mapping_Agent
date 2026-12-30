#!/usr/bin/env python3
"""Does the final VCF look biologically sensible? Thinned genotypes on stdin (CHROM POS GT...), summaries as files.

Checks SNP density per chromosome, Ts/Tv, missingness and singletons per sample, near-identical samples, and a PCA.
The PCs are compared with depth, missingness and (optional) batch, because a sequencing batch looks exactly like
population structure. joint/CALLSET/batches.tsv: sample <TAB> batch (written by hand, e.g. own / public).
"""
import argparse
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from chartstyle import AQUA, BLUE, INK, MUTED, ORANGE, plt, save          # noqa: E402


def read_stats(path):
    sn, tstv, psc = {}, None, {}
    for ln in open(path):
        f = ln.rstrip('\n').split('\t')
        if f[0] == 'SN':
            sn[f[2].rstrip(':')] = int(f[3])
        elif f[0] == 'TSTV':
            tstv = float(f[4])
        elif f[0] == 'PSC':          # sample, nRefHom, nNonRefHom, nHets, ..., average depth, nSingletons, ..., nMissing
            psc[f[2]] = dict(depth=float(f[9]), single=int(f[10]), missing=int(f[13]), het=int(f[5]))
    return sn, tstv, psc


def dosage(gt):
    al = re.split(r'[/|]', gt)
    return np.nan if '.' in al else sum(x != '0' for x in al) / len(al)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for k in ('samples', 'stats', 'per-chrom', 'fai', 'out'):
        ap.add_argument('--' + k, required=True)
    ap.add_argument('--batches', default='')
    ap.add_argument('--ploidy', type=int, default=2)
    a = ap.parse_args()
    names = [x.strip() for x in open(a.samples) if x.strip()]
    n = len(names)
    sn, tstv, psc = read_stats(a.stats)
    snps = sn.get('number of SNPs', 0)
    out, warn = [], []

    # ---------- chromosomes
    size = {ln.split('\t')[0]: int(ln.split('\t')[1]) for ln in open(a.fai)}
    per = [(f[0], int(f[2]), int(f[2]) / size[f[0]] * 1000) for f in (ln.rstrip('\n').split('\t') for ln in open(getattr(a, 'per_chrom')))]
    dens = np.array([p[2] for p in per])
    out.append(f'{snps:,} biallelic SNPs, {n} samples, {len(per)} chromosomes, Ts/Tv {tstv}')
    out.append(f'SNPs per kb: median {np.median(dens):.1f}, from {dens.min():.1f} ({per[int(dens.argmin())][0]}) to {dens.max():.1f} ({per[int(dens.argmax())][0]})')
    for c, k, d in per:
        if d < np.median(dens) / 2 or d > np.median(dens) * 2:
            warn.append(f'{c} has {d:.1f} SNPs per kb, the median is {np.median(dens):.1f}: a lost chunk, or real biology?')
    if tstv is not None and tstv < 1.0:
        warn.append(f'Ts/Tv {tstv} is low: random errors give 0.5, real plant and animal SNPs usually well above 1')

    # ---------- samples
    miss = np.array([psc[s]['missing'] / max(1, snps) for s in names])
    depth = np.array([psc[s]['depth'] for s in names])
    out.append(f'missing genotypes per sample: median {np.median(miss):.1%}, worst {miss.max():.1%} ({names[int(miss.argmax())]})')
    for i in np.flatnonzero(miss > max(0.3, 2 * np.median(miss))):
        warn.append(f'{names[i]} has {miss[i]:.0%} missing genotypes (mean depth {depth[i]:.1f})')

    # ---------- genotype matrix of the thinned SNPs
    g = np.array([[dosage(x) for x in ln.rstrip('\n').split('\t')[2:]] for ln in sys.stdin], dtype=np.float32)
    lines_pc = []
    if len(g) < 50 or n < 4:
        out.append(f'PCA and duplicate check skipped: {len(g)} thinned SNPs, {n} samples')
    else:
        g = g[np.nanstd(g, axis=1) > 0]
        ok = ~np.isnan(g)
        pairs = []
        for i in range(n - 1):
            both = ok[:, i:i + 1] & ok[:, i + 1:]
            same = 1 - np.nansum(np.abs(g[:, i:i + 1] - g[:, i + 1:]) * both, axis=0) / np.maximum(both.sum(0), 1)
            pairs += [(float(x), names[i], names[i + 1 + j], int(both[:, j].sum())) for j, x in enumerate(same)]
        pairs.sort(reverse=True)
        with open(a.out + '.pairs.tsv', 'w') as fh:
            fh.write('identity\tsample_1\tsample_2\tsnps\n')
            fh.writelines(f'{p[0]:.4f}\t{p[1]}\t{p[2]}\t{p[3]}\n' for p in pairs[:500])
        close = [p for p in pairs if p[0] > 0.98]
        out.append(f'{len(g):,} thinned SNPs for the checks below (at most 20% missing)')
        out.append(f'most similar pair: {pairs[0][1]} and {pairs[0][2]}, {pairs[0][0]:.1%} identical')
        if close:
            warn.append(f'{len(close)} pair(s) more than 98% identical (same accession, sister lines or a swap): '
                        + '; '.join(f'{p[1]} = {p[2]}' for p in close[:10]) + ('; ...' if len(close) > 10 else ''))
        mean = np.nanmean(g, axis=1, keepdims=True)
        z = np.where(ok, g - mean, 0) / np.sqrt(np.maximum(mean * (1 - mean), 1e-3))
        val, vec = np.linalg.eigh(z.T @ z / len(z))
        order = np.argsort(val)[::-1]
        val, vec = np.maximum(val[order], 0), vec[:, order]
        share = val / val.sum()
        k = min(10, n - 1)
        with open(a.out + '.pca.tsv', 'w') as fh:
            fh.write('sample\t' + '\t'.join(f'PC{i + 1}' for i in range(k)) + '\n')
            fh.writelines(names[i] + '\t' + '\t'.join(f'{x:.5f}' for x in vec[i, :k]) + '\n' for i in range(n))
        batch = {}
        if a.batches and os.path.isfile(a.batches):
            batch = dict(ln.split()[:2] for ln in open(a.batches) if ln.strip() and not ln.startswith('#'))
        groups = sorted({batch.get(s, '?') for s in names}) if batch else []
        for i in range(min(4, k)):
            pc, txt = vec[:, i], [f'PC{i + 1} ({share[i]:.1%})']
            for label, x in (('depth', depth), ('missing', miss)):
                r = np.corrcoef(pc, x)[0, 1] if np.std(x) > 0 else 0
                txt.append(f'r with {label} {r:+.2f}')
                if abs(r) > 0.5:
                    warn.append(f'PC{i + 1} follows {label} (r = {r:+.2f}): it may be a technical axis, not biology')
            if 1 < len(groups) < n:
                tot = ((pc - pc.mean()) ** 2).sum()
                bet = sum(len(x) * (x.mean() - pc.mean()) ** 2 for x in ([pc[[batch.get(s, '?') == b for s in names]] for b in groups]))
                txt.append(f'explained by batch {bet / tot:.0%}')
                if bet / tot > 0.5:
                    warn.append(f'PC{i + 1} separates the batches ({bet / tot:.0%} of its variance): check it before calling it population structure')
            lines_pc.append(', '.join(txt))

        fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), gridspec_kw={'width_ratios': [1, 1.15]})
        ax = axes[0]
        shown = groups if 1 < len(groups) <= 3 else [None]
        for b, c, m in zip(shown, (BLUE, ORANGE, AQUA), 'oDs'):
            sel = np.array([b is None or batch.get(s, '?') == b for s in names])
            ax.scatter(vec[sel, 0], vec[sel, 1], s=36, color=c, marker=m, edgecolor='white', linewidth=1, label=b)
        if shown != [None]:
            ax.legend(title='batch')
        far = np.argsort(-np.hypot(vec[:, 0], vec[:, 1]))[:4]
        for i in far:
            ax.annotate(names[i], vec[i, :2], xytext=(6, 4), textcoords='offset points', fontsize=8, color=INK)
        ax.set_xlabel(f'PC1 ({share[0]:.1%})')
        ax.set_ylabel(f'PC2 ({share[1]:.1%})')
        ax.set_title('Samples by genotype')
        ax.margins(0.12)
        ax = axes[1]
        ax.bar(range(len(per)), dens, color=BLUE, width=0.75)
        ax.axhline(np.median(dens), color=MUTED, ls=(0, (4, 3)), lw=1)
        step = max(1, len(per) // 24)
        ax.set_xticks(range(0, len(per), step), [per[i][0] for i in range(0, len(per), step)], rotation=60, ha='right', fontsize=7)
        ax.set_ylabel('SNPs per kb')
        ax.set_title('SNP density per chromosome (dashed: median)')
        ax.grid(axis='x', visible=False)
        fig.tight_layout()
        save(fig, a.out)

    out += lines_pc
    text = out + [''] + ([f'LOOK AT: {w}' for w in warn] or ['Nothing unusual found.'])
    text += ['', f'SUMMARY: {snps:,} SNPs, Ts/Tv {tstv}, {len(warn)} point(s) to look at (joint QC file: {a.out}.txt)']
    with open(a.out + '.txt', 'w') as fh:
        fh.write('\n'.join(text) + '\n')
    print('\n'.join(text))


if __name__ == '__main__':
    main()
