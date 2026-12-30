#!/usr/bin/env python3
"""One row per lane from the fastp reports: what came in, what was kept, and anything unusual."""
import argparse
import glob
import json
import os


def flags(d, before, after, kept):
    out = []
    q = d.get('read1_before_filtering', {}).get('quality_curves', {}).get('mean', [])
    if q and max(q) - min(q) < 0.5:
        # NCBI "SRA Lite" files carry one constant quality for all bases: base quality is then no information.
        out.append('constant base quality (SRA Lite file?)')
    if kept < 80:
        out.append(f'only {kept:.0f}% of reads kept')
    if after.get('q30_rate', 1) < 0.80 and 'constant' not in ' '.join(out):
        out.append(f"Q30 {100 * after['q30_rate']:.0f}%")
    dup = d.get('duplication', {}).get('rate', 0)
    if dup > 0.3:
        out.append(f'duplication {100 * dup:.0f}%')
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out', required=True)
    a = ap.parse_args()
    rows, gc = [], []
    for path in sorted(glob.glob('TRIMMED/*/*.fastp.json')):
        with open(path) as fh:
            d = json.load(fh)
        b, f = d['summary']['before_filtering'], d['summary']['after_filtering']
        kept = 100 * f['total_reads'] / max(1, b['total_reads'])
        adapter = 100 * d.get('adapter_cutting', {}).get('adapter_trimmed_reads', 0) / max(1, b['total_reads'])
        gc.append(100 * f['gc_content'])
        rows.append([path.split('/')[1], os.path.basename(path)[:-len('.fastp.json')], b['total_reads'] // 2, f['total_reads'] // 2,
                     f'{kept:.1f}', f"{f['total_bases'] / 1e9:.2f}", f"{100 * f['q30_rate']:.1f}", f'{gc[-1]:.1f}', f'{adapter:.1f}',
                     f"{100 * d.get('duplication', {}).get('rate', 0):.1f}", d.get('insert_size', {}).get('peak', ''), flags(d, b, f, kept)])
    if not rows:
        return
    mid = sorted(gc)[len(gc) // 2]
    for r, g in zip(rows, gc):
        if abs(g - mid) > 4:
            r[-1].append(f'GC {g:.0f}%, cohort {mid:.0f}% (contamination?)')
        r[-1] = 'ok' if not r[-1] else 'FLAG ' + '; '.join(r[-1])
    os.makedirs(os.path.dirname(a.out) or '.', exist_ok=True)
    with open(a.out, 'w') as fh:
        fh.write('sample\tlane\tpairs_raw\tpairs_kept\tkept_pct\tgigabases\tq30_pct\tgc_pct\tadapter_pct\tdup_pct\tinsert_peak\tstatus\n')
        fh.writelines('\t'.join(map(str, r)) + '\n' for r in rows)
    bad = [r for r in rows if r[-1] != 'ok']
    print(f'{len(rows)} lanes, {len(bad)} flagged -> {a.out}')
    for r in bad:
        print(f'  {r[1]}: {r[-1]}')


if __name__ == '__main__':
    main()
