#!/usr/bin/env python3
"""One row per BAM: depth, mapping, proper pairs, duplicates; flags the samples a person should look at.

Properly paired < 70%: in 103 Lupinus samples the Hi-C library filed as WGS had 49%; every true WGS library had 80% or
more (median 87%). Other flags compare with the median of this cohort, because mapping rates depend on the species.
"""
import argparse
import os
import re
import statistics


def flagstat(path):
    out = {}
    for ln in open(path):
        n = int(ln.split()[0])
        pct = re.search(r'\(([\d.]+)%', ln)
        if ' in total' in ln:
            out['total'] = n
        elif re.search(r'^\d+ \+ \d+ primary$', ln):
            out['primary'] = n
        elif re.search(r'\d+ mapped \(', ln) and 'primary' not in ln:
            out['mapped'] = float(pct[1]) if pct else 0.0
        elif 'primary mapped' in ln:
            out['mapped'] = float(pct[1]) if pct else 0.0
        elif 'properly paired' in ln:
            out['proper'] = float(pct[1]) if pct else 0.0
    return out


def dup_pct(path):
    lib = []
    if os.path.isfile(path):
        lines = open(path).read().splitlines()
        for i, ln in enumerate(lines):
            if ln.startswith('LIBRARY\t'):
                head = ln.split('\t')
                for row in lines[i + 1:]:
                    if not row.strip():
                        break
                    d = dict(zip(head, row.split('\t')))
                    n = int(d['READ_PAIRS_EXAMINED'] or 0) * 2 + int(d['UNPAIRED_READS_EXAMINED'] or 0)
                    lib.append((n, float(d['PERCENT_DUPLICATION'] or 0)))
    n = sum(x for x, _ in lib)
    return 100 * sum(x * p for x, p in lib) / n if n else float('nan')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--samples', required=True)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    rows = []
    for s in [ln.split()[0] for ln in open(a.samples) if ln.strip() and not ln.startswith('#')]:
        f = flagstat(f'BAM/qc/{s}.flagstat.txt')
        depth, kept = open(f'BAM/qc/{s}.depth.tsv').read().splitlines()[1].split('\t')[1:3]
        rows.append(dict(s=s, reads=f.get('primary', f.get('total', 0)), depth=float(depth), kept=kept, mapped=f.get('mapped', 0.0),
                         proper=f.get('proper', 0.0), dup=dup_pct(f'BAM/qc/{s}.dup_metrics.txt'), gb=os.path.getsize(f'BAM/{s}.bam') / 1e9))
    med = {k: statistics.median(r[k] for r in rows) for k in ('mapped', 'proper', 'depth')}
    for r in rows:
        f = []
        if r['proper'] < 70:
            f.append(f"properly paired {r['proper']:.0f}% (Hi-C, mate-pair or wrong species?)")
        if r['mapped'] < med['mapped'] - 10:
            f.append(f"mapped {r['mapped']:.0f}%, cohort {med['mapped']:.0f}% (contamination or another species?)")
        if r['dup'] > 40:
            f.append(f"duplicates {r['dup']:.0f}%")
        if r['depth'] < 5:
            f.append(f"depth {r['depth']:.1f}x (many missing genotypes)")
        r['status'] = 'FLAG ' + '; '.join(f) if f else 'ok'
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    with open(a.out, 'w') as fh:
        fh.write('sample\tprimary_reads\tdepth\tkept_depth\tmapped_pct\tproperly_paired_pct\tdup_pct\tbam_gb\tstatus\n')
        for r in rows:
            fh.write(f"{r['s']}\t{r['reads']}\t{r['depth']:.2f}\t{r['kept']}\t{r['mapped']:.2f}\t{r['proper']:.2f}\t{r['dup']:.2f}\t{r['gb']:.2f}\t{r['status']}\n")
    print(f"{len(rows)} BAMs: median depth {med['depth']:.1f}x, mapped {med['mapped']:.1f}%, properly paired {med['proper']:.1f}%")
    for r in rows:
        if r['status'] != 'ok':
            print(f"  {r['s']}: {r['status']}")


if __name__ == '__main__':
    main()
