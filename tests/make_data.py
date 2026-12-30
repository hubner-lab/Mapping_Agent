#!/usr/bin/env python3
"""A tiny artificial species for the self-test: 3 chromosomes, 2 scaffolds, 6 inbred lines, known SNPs.
Line D is contaminated with line E (25% of its reads); line B has two lanes.  make_data.py DIR [CHROMOSOME_BP]"""
import gzip
import os
import random
import sys

out, size = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 200_000
random.seed(11)
LINES, DEPTH, READ, FRAG = ['Line_A', 'Line_B', 'Line_C', 'Line_D', 'Line_E', 'Line_F'], 22, 150, 380
comp = str.maketrans('ACGTN', 'TGCAN')
os.makedirs(f'{out}/reference', exist_ok=True)

ref = {f'chr{i}': ''.join(random.choices('ACGT', k=size)) for i in (1, 2, 3)}
gap = int(size * 0.46)                                     # off centre: the cut has to move here
for c in ('chr1', 'chr2'):
    ref[c] = ref[c][:gap] + 'N' * 300 + ref[c][gap + 300:]
ref['scaf_1'], ref['scaf_2'] = (''.join(random.choices('ACGT', k=5000)) for _ in range(2))
with open(f'{out}/reference/toy.fa', 'w') as fh:
    for c, s in ref.items():
        fh.write(f'>{c}\n' + '\n'.join(s[i:i + 60] for i in range(0, len(s), 60)) + '\n')

hap = {x: {c: list(s) for c, s in ref.items()} for x in LINES}
with open(f'{out}/truth.tsv', 'w') as fh:
    fh.write('chrom\tpos\tref\talt\t' + '\t'.join(LINES) + '\n')
    for c, s in ref.items():
        pos = 200
        while pos < len(s) - 200:
            if s[pos] != 'N':
                alt = random.choice([b for b in 'ACGT' if b != s[pos]])
                g = [random.random() < 0.4 for _ in LINES]
                if any(g) and not all(g):
                    for x, y in zip(LINES, g):
                        if y:
                            hap[x][c][pos] = alt
                    fh.write(f'{c}\t{pos + 1}\t{s[pos]}\t{alt}\t' + '\t'.join('1' if y else '0' for y in g) + '\n')
            pos += random.randint(60, 220)
hap = {x: {c: ''.join(s) for c, s in d.items()} for x, d in hap.items()}


def noisy(r):
    r = list(r)
    for i in range(len(r)):
        if random.random() < 0.002:
            r[i] = random.choice('ACGT')
    return ''.join(r)


for x in LINES:
    os.makedirs(f'{out}/raw/{x}', exist_ok=True)
    lanes = [f'{x}_L1', f'{x}_L2'] if x == 'Line_B' else [f'{x}_L1']
    files = [(gzip.open(f'{out}/raw/{x}/{n}_1.fq.gz', 'wt', 1), gzip.open(f'{out}/raw/{x}/{n}_2.fq.gz', 'wt', 1)) for n in lanes]
    k = 0
    for c, s in ref.items():
        for _ in range(len(s) * DEPTH // (2 * READ)):
            src = 'Line_E' if x == 'Line_D' and random.random() < 0.25 else x
            n = max(READ, int(random.gauss(FRAG, 40)))
            p = random.randrange(0, len(s) - n)
            f = hap[src][c][p:p + n]
            if 'N' in f:
                continue
            if random.random() < 0.5:
                f = f.translate(comp)[::-1]
            k += 1
            a, b = files[k % len(files)]
            q = 'F' * random.randint(100, 150)                 # quality falls towards the end of the read
            q = (q + ''.join(random.choices('F:,', k=50)))[:READ]
            a.write(f'@r{k}/1\n{noisy(f[:READ])}\n+\n{q}\n')
            b.write(f'@r{k}/2\n{noisy(f[-READ:].translate(comp)[::-1])}\n+\n{q}\n')
    for a, b in files:
        a.close()
        b.close()
