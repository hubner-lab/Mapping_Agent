#!/usr/bin/env python3
"""List the public sequencing runs of BioProjects, BioSamples or runs, and mark which ones suit SNP calling.

  mapa manifest PRJNA797109 PRJNA674415 > public.tsv         then set MANIFEST=public.tsv in project.env
  mapa manifest PRJNA797109 --names names.tsv --prefix Pub_  names.tsv: BioSample, run or alias <TAB> sample name

use=yes needs: paired, Illumina or DNBSEQ, genomic DNA, WGS, and no sign of another experiment in the names.
The submitters' "library_strategy" alone is not enough: the Hi-C library of Lupinus cv. Tanjil (SRR17658389) is filed
as WGS / GENOMIC, and only its library name says HiC. Even so, read the table before downloading, and look at the
properly-paired rate after alignment: that is what gives a mislabelled Hi-C library away.
Sizes and MD5 sums come from NCBI's locator service. Only accession numbers are sent.
"""
import argparse
import json
import os
import re
import sys
import urllib.parse
import urllib.request

FIELDS = ('run_accession,sample_accession,sample_alias,sample_title,library_name,library_strategy,library_source,'
          'library_selection,library_layout,instrument_platform,instrument_model,read_count,base_count')
OTHER = re.compile(r'(?<![a-z])(hi-?c|chicago|omni-?c|dovetail|pore-?c|chip|atac|rna|cdna|transcriptom\w*|mrna|bisulfi\w*|'
                   r'wgbs|methyl\w*|gbs|rad-?seq|ddrad|amplicon|exome|mate-?pair|10x|linked-?reads?)(?![a-z])', re.I)
OUT = ['sample', 'run', 'use', 'reason', 'gigabases', 'biosample', 'alias', 'library_name', 'strategy', 'source',
       'layout', 'instrument', 'read_count', 'sra_bytes', 'sra_md5']


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'python-urllib'}), timeout=60) as r:
        return r.read().decode()


def ena(acc):
    q = urllib.parse.urlencode({'accession': acc, 'result': 'read_run', 'fields': FIELDS, 'format': 'tsv', 'limit': 0})
    lines = get('https://www.ebi.ac.uk/ena/portal/api/filereport?' + q).splitlines()
    head = lines[0].split('\t') if lines else []
    return [dict(zip(head, ln.split('\t'))) for ln in lines[1:]]


def locate(run):
    """(bytes, md5) of the full-quality .sra file in the AWS bucket."""
    d = json.loads(get('https://locate.ncbi.nlm.nih.gov/sdl/2/retrieve?acc=' + urllib.parse.quote(run)))
    for bundle in d.get('result', []):
        for f in bundle.get('files', []):
            if f.get('type') == 'sra' and not f.get('noqual') and any(
                    f'/sra-pub-run-odp' in loc.get('link', '') for loc in f.get('locations', [])):
                return str(f['size']), f['md5']
    return '', ''


def judge(r):
    text = ' '.join(r.get(k, '') for k in ('library_name', 'sample_alias', 'sample_title', 'library_selection'))
    m = OTHER.search(re.sub(r'[_./]', ' ', text))
    if m:
        return 'no', f'name says "{m[0]}"'
    if r['library_layout'] != 'PAIRED':
        return 'no', 'not paired'
    if r['instrument_platform'] not in ('ILLUMINA', 'DNBSEQ', 'BGISEQ'):
        return 'no', 'long or other reads: ' + r['instrument_platform']
    if r['library_source'] != 'GENOMIC' or r['library_strategy'] != 'WGS':
        return 'no', f"{r['library_strategy']} / {r['library_source']}"
    return 'yes', 'paired WGS'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('accessions', nargs='+')
    ap.add_argument('--names')
    ap.add_argument('--prefix', default='')
    a = ap.parse_args()
    names = {}
    if a.names:
        for ln in open(a.names):
            f = ln.split()
            if len(f) >= 2 and not ln.startswith('#'):
                names[f[0]] = f[1]
    rows, seen = [], set()
    for acc in a.accessions:
        if not re.fullmatch(r'[A-Z]{3,6}\d+', acc):
            sys.exit(f"ERROR: '{acc}' does not look like an accession (PRJNA..., SAMN..., SRR...)")
        found = ena(acc)
        if not found:
            print(f'WARN: no public runs for {acc}', file=sys.stderr)
        for r in found:
            if r['run_accession'] in seen:
                continue
            seen.add(r['run_accession'])
            use, why = judge(r)
            size, md5 = locate(r['run_accession'])           # also for "no": a person may overrule the verdict
            if use == 'yes' and not md5:
                use, why = 'no', 'not in the SRA bucket on AWS'
            key = next((names[k] for k in (r['run_accession'], r['sample_accession'], r['sample_alias']) if k in names), None)
            name = key or a.prefix + re.sub(r'[^A-Za-z0-9_-]+', '_', r['sample_alias'] or r['sample_accession']).strip('_')
            rows.append([name, r['run_accession'], use, why, f"{int(r['base_count'] or 0) / 1e9:.1f}", r['sample_accession'],
                         r['sample_alias'], r['library_name'], r['library_strategy'], r['library_source'], r['library_layout'],
                         r['instrument_model'], r['read_count'], size, md5])
            print(f'\r{len(rows)} runs', end='', file=sys.stderr)
    print('\t'.join(OUT))
    for r in sorted(rows):
        print('\t'.join(x.replace('\t', ' ') for x in r))
    yes = {r[0] for r in rows if r[2] == 'yes'}
    no = sorted({r[0] for r in rows} - yes)
    print(f'\r{len(rows)} runs, {len(yes)} samples with usable reads', file=sys.stderr)
    if no:
        print(f'{len(no)} sample(s) without any usable run: {", ".join(no[:15])}', file=sys.stderr)


if __name__ == '__main__':
    main()
