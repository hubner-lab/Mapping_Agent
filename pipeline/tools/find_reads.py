#!/usr/bin/env python3
"""Find the FASTQ pairs of every sample below RAWDIR and write reads.tsv (sample, lane, r1, r2, library).

A file belongs to a sample when its folder is named like the sample, or when its name starts with the sample name
followed by a character that is not a letter or digit (so Lup_4 never takes Lup_43). Accepted read marks before
.fq/.fastq(.gz): _1/_2, _R1/_R2, _R1_001/_R2_001, .1/.2, .R1/.R2

  mapa reads              write reads.tsv for the samples in the sample list
  mapa reads --propose    only print the sample names suggested by the files (to start a sample list)
"""
import argparse
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config                                                             # noqa: E402

READ = re.compile(r'^(?P<stem>.+?)[._]R?(?P<mate>[12])(?P<tail>_\d{3})?\.(?:fq|fastq)(?:\.gz)?$', re.I)


def scan(rawdir):
    pairs, odd = {}, []
    for folder, _, names in os.walk(rawdir, followlinks=True):
        for name in sorted(names):
            if not re.search(r'\.(fq|fastq)(\.gz)?$', name, re.I):
                continue
            m = READ.match(name)
            if m:
                pairs.setdefault((folder, m['stem'] + (m['tail'] or '')), {})[m['mate']] = os.path.join(folder, name)
            else:
                odd.append(os.path.join(folder, name))
    return pairs, odd


def belongs(sample, folder, stem):
    if os.path.basename(folder) == sample:
        return True
    return stem == sample or (stem.startswith(sample) and not stem[len(sample)].isalnum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', default=os.environ.get('MAPA_PROJECT', '.'))
    ap.add_argument('--propose', action='store_true')
    a = ap.parse_args()
    cfg = config.load(a.project)
    raw = cfg.get('RAWDIR', '')
    if not raw or not os.path.isdir(raw):
        sys.exit(f"ERROR: RAWDIR '{raw}' is not a folder: set it in project.env")
    pairs, odd = scan(raw)
    if not pairs:
        sys.exit(f'ERROR: no FASTQ files with a recognised _1/_2 or _R1/_R2 name below {raw}')

    if a.propose:
        names = set()
        for folder, stem in pairs:
            sub = os.path.basename(folder)
            in_own_folder = os.path.realpath(folder) != os.path.realpath(raw)
            names.add(sub if in_own_folder else re.sub(r'(_S\d+)?(_L\d{3})?(_\d{3})?$', '', stem))
        print('\n'.join(sorted(names)))
        print(f'{len(names)} names suggested. Check them, then save the list as {cfg["SAMPLES"]}', file=sys.stderr)
        return

    samples = config.list_of(os.path.join(a.project, cfg['SAMPLES']))
    if not samples:
        sys.exit(f'ERROR: {cfg["SAMPLES"]} is empty (mapa reads --propose suggests names)')
    errors, rows, lanes, used = [], [], {}, set()
    for bad in sorted({s for s in samples if samples.count(s) > 1}):
        errors.append(f'{bad} is twice in the sample list')
    for s in samples:
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', s):
            errors.append(f"sample name '{s}': use letters, digits, _ and - only (names become file names)")
    for (folder, stem), mates in sorted(pairs.items()):
        owners = [s for s in samples if belongs(s, folder, stem)]
        if len(owners) > 1:      # the folder name decides, then the longest name
            exact = [s for s in owners if os.path.basename(folder) == s]
            if len(exact) != 1:
                errors.append(f'{folder}/{stem}* fits several samples: {", ".join(owners)}')
                continue
            owners = exact
        if not owners:
            continue
        s = owners[0]
        if set(mates) != {'1', '2'}:
            errors.append(f'{s}: only R{"".join(mates)} found for {folder}/{stem}')
            continue
        r1, r2 = (os.path.realpath(mates[k]) for k in '12')
        small = [f for f in (r1, r2) if os.path.getsize(f) < 1000]
        if small:
            errors.append(f'{s}: (almost) empty file {small[0]}')
        lane = re.sub(r'[^A-Za-z0-9_-]', '_', stem)
        if not lane.startswith(s):
            lane = f'{s}_{lane}'
        if lane in lanes:
            errors.append(f'{s}: lane name {lane} occurs twice ({lanes[lane]} and {r1})')
        lanes[lane] = r1
        used.add(s)
        rows.append((s, lane, r1, r2, s))
    public = set()
    if cfg.get('MANIFEST') and os.path.isfile(os.path.join(a.project, cfg['MANIFEST'])):
        with open(os.path.join(a.project, cfg['MANIFEST'])) as fh:
            head = fh.readline().rstrip('\n').split('\t')
            public = {dict(zip(head, ln.rstrip('\n').split('\t')))['sample'] for ln in fh if ln.strip()}
    for s in samples:
        if s not in used and s not in public:
            errors.append(f'{s}: no read files found')
    if errors:
        sys.exit('ERROR: reads.tsv not written.\n  ' + '\n  '.join(errors))
    out = os.path.join(a.project, cfg['READS_TSV'])
    with open(out, 'w') as fh:
        fh.write('#sample\tlane\tr1\tr2\tlibrary\n')
        fh.writelines('\t'.join(r) + '\n' for r in sorted(rows))
    multi = sorted({r[0] for r in rows if sum(x[0] == r[0] for x in rows) > 1})
    total = sum(os.path.getsize(f) for r in rows for f in r[2:4]) / 1e9
    print(f'{len(used)} samples, {len(rows)} lanes, {total:,.1f} GB -> {out}')
    if multi:
        print(f'{len(multi)} sample(s) with several lanes (kept as separate read groups, one library): {", ".join(multi[:10])}')
    unused = [k for k in pairs if not any(belongs(s, *k) for s in samples)]
    if unused:
        print(f'Not used: {len(unused)} pair(s) that fit no sample name, e.g. {unused[0][0]}/{unused[0][1]}')
    if odd:
        print(f'Not used: {len(odd)} FASTQ file(s) without a _1/_2 mark, e.g. {odd[0]}')


if __name__ == '__main__':
    main()
