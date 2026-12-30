#!/usr/bin/env python3
"""Choose the chunk size and the number of parallel jobs for THIS genome, cohort and server.

  mapa plan                     compare chunk sizes and show the recommendation
  mapa plan --write             save it to plan.env (project.env still wins over it)
  mapa plan --chunk 25000000    use this chunk size, plan the jobs around it
  mapa plan --refit             first re-measure the constants from this project's own logs (after a pilot)
  mapa plan --cpus 128 --ram-gb 1000 --samples 102       plan for another machine or cohort (e.g. on a laptop)

What limits the chunk size is GenotypeGVCFs: GenomicsDB keeps native memory on top of the Java heap, and it grows
with chunk length x samples. The model below is fitted to the Lupinus run and is deliberately on the safe side.
"""
import argparse
import glob
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config                                                             # noqa: E402
from peak_memory import peaks                                             # noqa: E402

TBI_MAX = 536_870_911
MODEL = {
    # GB of native memory per (Mb of chunk x sample) in GenotypeGVCFs. Lupinus, 102 samples:
    #   32g container, 24g heap: killed ~23 Mb into every chromosome -> needs more than 0.0033
    #   80g container, 24g heap: all 20 chromosomes fine, up to 45.7 Mb -> 0.012 is enough
    'gt_gb_per_mb_sample': 0.012,
    # Minutes per (Mb x sample): chr20, 21 Mb, 102 samples, about 91 min
    'gt_min_per_mb_sample': 0.0425,
    # HaplotypeCaller, 4 CPU, ~10x depth: 1,000 jobs, runtime = 0.82 min per Mb (deeper samples take longer)
    'hc_min_per_mb': 0.82,
    # Start-up cost of one job (Docker, Java, opening files): an assumption, not a measurement
    'job_overhead_min': 1.0,
    # GVCF size per sample: 1.9 GB per 610 Mb called (53 samples); the reblocked copy is counted as large
    'gvcf_gb_per_mb_sample': 0.0032,
}
FILE_WARN = 300_000       # judgement, not a measurement: metadata load on Lustre


def machine():
    ram = 0
    try:
        with open('/proc/meminfo') as fh:
            ram = int(re.search(r'MemTotal:\s+(\d+)', fh.read())[1]) / 1048576
    except OSError:
        ram = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES') / 2**30
    return os.cpu_count(), ram


def makespan(minutes, jobs):
    """Wall time when `jobs` run side by side, longest first."""
    slots = [0.0] * max(1, min(jobs, len(minutes)))
    for m in sorted(minutes, reverse=True):
        i = slots.index(min(slots))
        slots[i] += m
    return max(slots)


def pieces(chroms, chunk):
    out = []
    for length in chroms:
        n = -(-length // chunk)
        out += [length / n / 1e6] * n
    return out


def up8(x):
    return int(math.ceil(x / 8) * 8)


def evaluate(mb, n, cpu, ram, cfg, model):
    """Resources and times for a list of piece lengths (Mb) and n samples."""
    big = max(mb)
    heap = int(cfg['GT_HEAP'])
    mem = max(heap + 8, up8(heap + model['gt_gb_per_mb_sample'] * big * n))
    gt_jobs = min(cpu // int(cfg['GT_CPU']), int(ram // mem), len(mb))
    hc_jobs = max(1, min(cpu // int(cfg['HC_CPU']), int(ram // int(cfg['HC_MEM'])), len(mb) * n))
    over = model['job_overhead_min']
    hc_total = n * sum(m * model['hc_min_per_mb'] + over for m in mb)
    hc_wall = max(hc_total / hc_jobs, big * model['hc_min_per_mb'] + over)
    gt_wall = makespan([m * n * model['gt_min_per_mb_sample'] + over for m in mb], gt_jobs) if gt_jobs else math.inf
    return dict(ranges=len(mb), big=big, gt_mem=mem, gt_jobs=gt_jobs, hc_jobs=hc_jobs, hc_h=hc_wall / 60,
                gt_h=gt_wall / 60, files=len(mb) * n * 4, jobs=len(mb) * n)


def refit(project, cfg, model, callset_sizes):
    """Replace constants with this project's own measurements, where there are any."""
    notes = []
    hc, gt, native = [], [], []
    for log in glob.glob(os.path.join(project, 'logs', '*', 'joblog.*.tsv')):
        step = os.path.basename(os.path.dirname(log))
        jobs = open(log.replace('joblog.', 'jobs.')).read().splitlines()
        for line in open(log).read().splitlines()[1:]:
            f = line.split('\t')
            m = re.search(r':(\d+)-(\d+)$', jobs[int(f[0]) - 1])
            if f[6] != '0' or f[7] != '0' or not m:
                continue
            mb, minutes = (int(m[2]) - int(m[1]) + 1) / 1e6, float(f[3]) / 60
            if step == 'hc':
                hc.append(max(0.01, minutes - model['job_overhead_min']) / mb)
            elif step.startswith('genotype@'):
                n = callset_sizes.get(step.split('@')[1])
                if n:
                    gt.append(max(0.01, minutes - model['job_overhead_min']) / mb / n)
    for log in glob.glob(os.path.join(project, 'logs', 'genotype@*', 'memory.*.tsv')):
        n = callset_sizes.get(os.path.basename(os.path.dirname(log)).split('@')[1])
        for name, (used, _) in peaks(log).items():
            m = re.search(r'\.(\d+)-(\d+)_\d+_\d+$', name)
            if m and n:
                native.append((used - int(cfg['GT_HEAP'])) / ((int(m[2]) - int(m[1]) + 1) / 1e6 * n))
    med = lambda v: sorted(v)[len(v) // 2]
    if hc:
        model['hc_min_per_mb'] = med(hc)
        notes.append(f'HaplotypeCaller: {med(hc):.2f} min per Mb ({len(hc)} jobs of this project)')
    if gt:
        model['gt_min_per_mb_sample'] = med(gt)
        notes.append(f'GenotypeGVCFs: {med(gt):.4f} min per Mb and sample ({len(gt)} jobs)')
    if native and max(native) > 0:
        model['gt_gb_per_mb_sample'] = max(native) * 1.3
        notes.append(f'GenotypeGVCFs native memory: {max(native):.4f} GB per Mb and sample at peak, planned with +30%')
    return notes


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', default=os.environ.get('MAPA_PROJECT', '.'))
    ap.add_argument('--fai')
    ap.add_argument('--samples', type=int)
    ap.add_argument('--cpus', type=int)
    ap.add_argument('--ram-gb', type=float)
    ap.add_argument('--chunk', type=int)
    ap.add_argument('--refit', action='store_true')
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args()

    cfg = config.load(a.project, with_plan=False)
    fai = a.fai or os.path.join(a.project, cfg.get('REF', '') + '.fai')
    if not os.path.isfile(fai):
        sys.exit(f'ERROR: {fai} not found. Index the reference first (mapa run index), or give --fai')
    n = a.samples or len(config.list_of(os.path.join(a.project, cfg.get('SAMPLES', 'samples.txt'))))
    if not n:
        sys.exit('ERROR: no samples yet: fill the sample list, or give --samples N')
    cpus, ram = machine()
    cpus, ram = a.cpus or cpus, a.ram_gb or ram
    cpu_b, ram_b = int(cpus * float(cfg['CPU_FRACTION'])), ram * float(cfg['RAM_FRACTION'])

    model = dict(MODEL)
    sizes = {os.path.basename(os.path.dirname(p)): len(config.list_of(p))
             for p in glob.glob(os.path.join(a.project, 'joint', '*', 'samples.txt'))}
    notes = refit(a.project, cfg, model, sizes) if a.refit else []

    lengths = {ln.split('\t')[0]: int(ln.split('\t')[1]) for ln in open(fai)}
    minlen = int(cfg['MIN_CHR_LEN'])
    chroms = [x for x in lengths.values() if x >= minlen]
    if not chroms:
        sys.exit(f'ERROR: no sequence is >= MIN_CHR_LEN={minlen}. Longest: {max(lengths.values()):,} bp')
    called, longest, genome = sum(chroms), max(lengths.values()), sum(lengths.values())

    sizes_to_try = [c * 10**6 for c in (5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 150)]
    sizes_to_try = [c for c in sizes_to_try if c < max(chroms)] + [max(chroms)]
    if a.chunk:
        sizes_to_try = [a.chunk]
    rows = [(c, evaluate(pieces(chroms, c), n, cpu_b, ram_b, cfg, model)) for c in sizes_to_try]
    ok = [(c, r) for c, r in rows if r['gt_jobs'] >= 1]
    if not ok:
        need = rows[0][1]['gt_mem']
        sys.exit(f'ERROR: even chunks of {rows[0][0] / 1e6:g} Mb need {need} GB per GenotypeGVCFs job (Java heap '
                 f'{cfg["GT_HEAP"]} GB + GenomicsDB); {ram_b:.0f} GB are available. On a small machine set GT_HEAP=8 in project.env.')
    # Within 10% of the fastest plan, prefer the largest chunk: fewer files and fewer borders.
    best_h = min(r['hc_h'] + r['gt_h'] for _, r in ok)
    chunk, best = max((x for x in ok if x[1]['hc_h'] + x[1]['gt_h'] <= best_h * 1.10), key=lambda x: x[0])
    whole = chunk >= max(chroms)
    chunk_setting = max(chunk, 50_000_000) if whole else chunk

    # If RANGES already exists, size memory for its real longest piece.
    rfile, real = os.path.join(a.project, 'RANGES'), []
    if os.path.isfile(rfile):
        real = [(int(m[3]) - int(m[2]) + 1) / 1e6 for m in
                (re.fullmatch(r'(.+):(\d+)-(\d+)', x.strip()) for x in open(rfile)) if m]
    if real:
        best = evaluate(real, n, cpu_b, ram_b, cfg, model)

    align_ram = genome / 1e9 * 17 + 8 + int(cfg['MARKDUP_MEM'])
    plan = {
        'CHUNK_SIZE': int(chunk_setting),
        'HC_JOBS': best['hc_jobs'],
        'REBLOCK_JOBS': max(1, min(50, cpu_b // int(cfg['REBLOCK_CPU']), int(ram_b // int(cfg['REBLOCK_MEM'])))),
        'IMPORT_JOBS': max(1, min(20, best['ranges'], cpu_b // int(cfg['IMPORT_CPU']), int(ram_b // int(cfg['IMPORT_MEM'])))),
        'GT_MEM': best['gt_mem'],
        'GT_JOBS': max(1, best['gt_jobs']),
        'ALIGN_JOBS': max(1, min(cpu_b // (int(cfg['ALIGN_CPU']) + int(cfg['SORT_THREADS'])), int(ram_b // align_ram))),
        'TRIM_JOBS': max(1, min(4, cpu_b // int(cfg['TRIM_CPU']))),
        'FILTER_JOBS': max(1, min(best['ranges'], cpu_b // 6)),
    }
    if a.json:
        print(json.dumps(dict(plan=plan, model=model, longest=longest, table=[dict(chunk=c, **r) for c, r in rows])))
        return

    print(f'Genome    {genome / 1e6:,.0f} Mb; {len(chroms)} chromosomes to call ({called / 1e6:,.0f} Mb), longest {max(chroms) / 1e6:.1f} Mb')
    print(f'Cohort    {n} samples')
    print(f'Machine   {cpus} CPUs, {ram:,.0f} GB RAM; using {cpu_b} CPUs and {ram_b:,.0f} GB')
    for x in notes:
        print('Measured ', x)
    print('\n   chunk  ranges  HC jobs    files   GT mem/job  GT at once   HC time   GT time    total')
    for c, r in rows:
        name = 'whole chr' if c >= max(chroms) else f'{c / 1e6:.0f} Mb'
        if r['gt_jobs'] < 1:
            print(f'{name:>9}{r["ranges"]:8,}{r["jobs"]:9,}{r["files"]:9,}{r["gt_mem"]:9,} GB    does not fit in memory')
            continue
        print(f'{name:>9}{r["ranges"]:8,}{r["jobs"]:9,}{r["files"]:9,}{r["gt_mem"]:9,} GB{r["gt_jobs"]:12}'
              f'{r["hc_h"]:8.1f} h{r["gt_h"]:8.1f} h{r["hc_h"] + r["gt_h"]:7.1f} h{"   <- recommended" if c == chunk else ""}')
    print('\nTimes are rough: they assume Lupinus-like depth (~10x) and SNP density. Compare columns, not clocks;\n'
          'after the pilots, "mapa plan --refit" replaces these constants with your own measurements.')
    if real:
        print(f'RANGES exists: jobs and memory below fit its {len(real)} pieces (longest {max(real):.1f} Mb).')
    print('\nPlan:  ' + '  '.join(f'{k}={v}' for k, v in plan.items()))
    disk = called / 1e6 * n * model['gvcf_gb_per_mb_sample'] * 2
    print(f'Disk:  GVCFs + reblocked GVCFs up to about {disk:,.0f} GB; bwa-mem2 index needs about {genome * 28 / 1e9:,.0f} GB RAM to build')
    if best['files'] > FILE_WARN:
        print(f'WARN:  {best["files"]:,} files. Heavy for a shared filesystem: consider larger chunks.')
    if longest > TBI_MAX:
        print(f'HUGE:  the longest sequence is {longest:,} bp, beyond the 536,870,911 bp limit of .bai/.tbi.\n'
              '       BAMs, GVCFs and VCFs get .csi indexes automatically. Pilot one sample end to end first (skill Huge_Genomes).')
    if a.write:
        out = os.path.join(a.project, 'plan.env')
        with open(out, 'w') as fh:
            fh.write(f'# Written by mapa plan for {n} samples, {cpus} CPUs, {ram:.0f} GB RAM. Settings in project.env win over these.\n')
            fh.writelines(f'{k}={v}\n' for k, v in plan.items())
        print(f'\nWrote {out}')
    else:
        print('\nNothing saved. To use it: mapa plan --write')


if __name__ == '__main__':
    main()
