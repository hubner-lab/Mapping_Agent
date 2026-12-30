#!/usr/bin/env python3
"""Draw the pipeline as an nf-core-style metro map: docs/img/metro-light.svg and metro-dark.svg.

  python3 docs/make_metro.py            write both files (standard library only)
  python3 docs/make_metro.py --check    fail if the files are out of date (used by CI)
"""
import os
import sys

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'img')
W, H = 1400, 815
THEMES = {
    'light': dict(bg='#FFFFFF', ink='#111111', muted='#595959', frame='#A6A6A6', stop='#FFFFFF', ref='#0A6E6A', reads='#E07B28',
                  sample='#2E6DB4', joint='#8E5BB5', qc='#C99A0C', you='#E5484D'),
    'dark': dict(bg='#0D1117', ink='#F0F3F6', muted='#A3ADB8', frame='#4B5563', stop='#0D1117', ref='#35B5A9', reads='#F29A4A',
                 sample='#5B9FEA', joint='#B98AE0', qc='#E3BC3F', you='#FF7B72'),
}
SANS = "Helvetica, Arial, sans-serif"
MONO = "Menlo, Consolas, 'Courier New', monospace"


def draw(c):
    o = []

    def text(x, y, s, size=17, color='ink', anchor='middle', weight=400, font=SANS):
        o.append(f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{c[color]}" '
                 f'text-anchor="{anchor}">{s}</text>')

    def section(x, y, w, h, name, note, dx=20):
        o.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="none" stroke="{c["frame"]}" stroke-width="1.5" '
                 f'stroke-dasharray="7 6"/>')
        o.append(f'<text x="{x + dx}" y="{y + 31}" font-family="{SANS}" font-size="19" font-weight="700" fill="{c["ink"]}">{name}'
                 f'<tspan font-weight="400" font-size="17" fill="{c["muted"]}" dx="12">{note}</tspan></text>')

    def track(color, *pts):
        o.append(f'<polyline points="{" ".join(f"{x},{y}" for x, y in pts)}" fill="none" stroke="{c[color]}" stroke-width="11" '
                 f'stroke-linecap="round" stroke-linejoin="round"/>')

    def label(x, y, step, what, above, gap, color='ink', anchor='middle'):
        y1 = y - gap - 21 if above else y + gap + 15
        text(x, y1, step, 18, color, anchor, 700, MONO)
        text(x, y1 + 20, what, 16, 'muted', anchor)

    def stop(x, y, step, what, above=True):
        o.append(f'<circle cx="{x}" cy="{y}" r="12" fill="{c["stop"]}" stroke="{c["ink"]}" stroke-width="3.5"/>')
        label(x, y, step, what, above, 21)

    def pill(x, y, h, step, what, above=True, anchor='middle'):
        o.append(f'<rect x="{x - 16}" y="{y - h / 2}" width="32" height="{h}" rx="16" fill="{c["stop"]}" stroke="{c["ink"]}" '
                 f'stroke-width="3.5"/>')
        label(x + (14 if anchor == 'end' else 0), y, step, what, above, h / 2 + 9, anchor=anchor)

    def you(x, y, step, what, above=True, r=19, anchor='middle'):          # a stop where a person decides
        o.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c["you"]}" stroke="{c["bg"]}" stroke-width="4"/>')
        text(x, y + 7, '★', 20, 'bg')
        if step:
            label(x, y, step, what, above, r + 9, 'you', anchor)

    def file(x, y, ext, color, what=''):
        o.append(f'<path d="M{x - 31},{y - 35} h46 l16,16 v54 h-62 z" fill="{c["stop"]}" stroke="{c["ink"]}" stroke-width="2.5" '
                 f'stroke-linejoin="round"/>')
        text(x, y + 8, ext, 15, color, weight=700)
        if what:
            text(x, y + 58, what, 16, 'muted')

    section(20, 20, 1360, 375, '1  Every sample', 'once; the GVCFs are reused by every joint call')
    section(20, 445, 1360, 290, '2  Every joint call', 'all samples, or any subset you name', 52)

    # tracks first, stations on top
    ya, yb, yc = 135, 235, 325
    track('reads', (90, ya), (410, ya), (510, yb - 12))
    track('ref', (90, yb), (510, yb))
    track('ref', (310, yb), (400, yc), (760, yc), (850, yb))
    track('sample', (510, yb), (1330, yb), (1348, yb + 18), (1348, 402), (1330, 420), (70, 420), (52, 438), (52, 585), (70, 603), (450, 603))
    y, up, down = 603, 543, 663
    track('joint', (70, y), (450, y))
    track('qc', (450, y - 14), (506, up), (744, up), (800, y - 14))
    track('qc', (450, y + 14), (506, down), (744, down), (800, y + 14))
    track('joint', (800, y), (1290, y))

    file(95, ya, 'FASTQ', 'reads')
    stop(280, ya, 'trim', 'fastp')
    file(95, yb, 'FASTA', 'ref', 'reference')
    stop(280, yb, 'index', 'bwa-mem2, GATK')
    stop(625, yc, 'ranges', 'genome chunks', False)
    pill(510, yb - 6, 64, 'align', 'bwa-mem2', False)
    you(680, yb, 'BAM check', 'only if flagged')
    pill(850, yb, 56, 'hc', 'HaplotypeCaller')
    stop(1040, yb, 'reblock', 'ReblockGVCF')
    file(1215, yb, 'GVCF', 'sample', 'one per sample + chunk')

    stop(225, y, 'import', 'GenomicsDBImport')
    pill(450, y, 64, 'genotype', 'GenotypeGVCFs', anchor='end')
    stop(625, up, 'sampleqc', 'mixed or contaminated?')
    stop(625, down, 'sitestats', 'plots of the filter metrics', False)
    you(800, y, 'thresholds', 'you choose the cuts', r=22, anchor='start')
    stop(1020, y, 'filter', 'bcftools')
    stop(1155, y, 'finalqc', 'PCA, Ts/Tv')
    file(1290, y, 'VCF', 'joint', 'final, .csi index')

    lx = 40
    for name, color, w in (('reads', 'reads', 145), ('reference', 'ref', 175), ('samples', 'sample', 165), ('joint call', 'joint', 175),
                           ('quality control', 'qc', 225)):
        track(color, (lx, 775), (lx + 44, 775))
        text(lx + 62, 781, name, 17, anchor='start')
        lx += w
    you(lx + 18, 775, '', '', r=15)
    text(lx + 44, 781, 'mapa auto stops here: a person decides', 17, anchor='start')

    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
            f'aria-label="Metro map of the mapa pipeline, from FASTQ and FASTA to a filtered VCF">\n'
            f'<rect width="{W}" height="{H}" rx="18" fill="{c["bg"]}"/>\n' + '\n'.join(o) + '\n</svg>\n')


def main():
    stale = []
    for name, colors in THEMES.items():
        path, svg = os.path.join(OUT, f'metro-{name}.svg'), draw(colors)
        if '--check' in sys.argv:
            if not os.path.isfile(path) or open(path, encoding='utf-8').read() != svg:
                stale.append(path)
            continue
        os.makedirs(OUT, exist_ok=True)
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(svg)
        print('wrote', path)
    if stale:
        sys.exit('out of date, run python3 docs/make_metro.py: ' + ', '.join(stale))


if __name__ == '__main__':
    main()
