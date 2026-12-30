#!/usr/bin/env python3
"""Final genotypes (stdin) against the known truth: compare.py truth.tsv sample_qc.tsv"""
import re
import sys

truth = {}
with open(sys.argv[1]) as fh:
    names = fh.readline().split()[4:]
    for ln in fh:
        f = ln.split()
        truth[f[0], int(f[1])] = (f[2], f[3], f[4:])
head = [re.sub(r'^#?\s*\[\d+\]|:GT$', '', x) for x in sys.stdin.readline().rstrip('\n').split('\t')]
samples = head[4:]
found = false = right = wrong = missing = 0
for ln in sys.stdin:
    f = ln.rstrip('\n').split('\t')
    t = truth.get((f[0], int(f[1])))
    if not t or t[:2] != (f[2], f[3]):
        false += 1
        continue
    found += 1
    for s, g in zip(samples, f[4:]):
        a = set(re.split(r'[/|]', g))
        if '.' in a:
            missing += 1
        elif a == {t[2][names.index(s)]}:
            right += 1
        else:
            wrong += 1
called = sum(1 for c, _ in truth if c.startswith('chr'))
print(f'\nTRUTH  {called:,} true SNPs on the called chromosomes: {found:,} found ({100 * found / called:.1f}%), {false} false')
print(f'       genotypes: {right:,} right, {wrong} wrong, {missing:,} missing (Line_D is contaminated on purpose)')
flag = [ln.split('\t')[0] for ln in open(sys.argv[2]) if 'FLAG' in ln]
print(f'       flagged by sample QC: {", ".join(flag) or "nobody"} (expected: Line_D)')
ok = found > 0.9 * called and false <= 0.005 * called and wrong <= 0.003 * right and flag == ['Line_D'] and samples == names
print('SELFTEST PASSED' if ok else 'SELFTEST FAILED')
sys.exit(not ok)
