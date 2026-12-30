#!/usr/bin/env python3
"""The status board: what is done, what runs, what failed, what waits for a person, and the next command.

  mapa status            the board
  mapa status --brief    a few plain lines (used by the agent's hooks)
  mapa status --line     one short line (used as Claude's status line)
"""
import argparse
import glob
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config                                                             # noqa: E402

PER_PROJECT = ['index', 'fetch', 'ranges', 'trim', 'persample', 'align', 'hc', 'reblock']
PER_CALLSET = ['import', 'genotype', 'sampleqc', 'sitestats', 'thresholds', 'filter', 'finalqc']
WHAT = {'index': 'reference index', 'fetch': 'public reads', 'ranges': 'genome chunks', 'trim': 'read QC, trimming',
        'align': 'alignment, BAM QC', 'persample': 'sample by sample', 'hc': 'HaplotypeCaller', 'reblock': 'ReblockGVCF', 'import': 'GenomicsDBImport',
        'genotype': 'GenotypeGVCFs', 'sampleqc': 'sample QC', 'sitestats': 'filter metrics', 'thresholds': 'YOUR thresholds',
        'filter': 'VCF filtering', 'finalqc': 'final QC'}
GROW = ['seed', 'sprout', 'leaf', 'bud', 'flower', 'pod', 'harvest']


class Style:
    def __init__(self):
        self.on = sys.stdout.isatty() and 'NO_COLOR' not in os.environ
        self.utf = 'utf' in (sys.stdout.encoding or '').lower()

    def c(self, code, text):
        return f'\033[{code}m{text}\033[0m' if self.on else text


def alive(pid):
    try:
        os.kill(pid, 0)
        if os.path.isdir('/proc/self'):            # after a restart the number may belong to another program
            with open(f'/proc/{pid}/cmdline', 'rb') as fh:
                return b'pipeline/' in fh.read()
        return True
    except OSError as e:
        return isinstance(e, PermissionError)


def dur(sec):
    m = int(sec // 60)
    return f'{m} min' if m < 90 else f'{m // 60} h {m % 60:02d}' if m < 2880 else f'{m // 1440} d {m % 1440 // 60} h'


def disk(path):
    try:
        s = os.statvfs(path)
        return s.f_bavail * s.f_frsize / 2**30
    except OSError:
        return float('nan')


def running(project, sid):
    """(state, text) for a step with a .running file."""
    try:
        pid, t0, stamp = open(f'{project}/state/{sid}.running').read().split()
    except (OSError, ValueError):
        return None
    if not alive(int(pid)):
        return 'dead', 'the process is gone (killed or server restart). Finished outputs are kept: run it again'
    total = done = failed = 0
    try:
        total = sum(1 for _ in open(f'{project}/logs/{sid}/jobs.{stamp}.tsv'))
        for ln in open(f'{project}/logs/{sid}/joblog.{stamp}.tsv').read().splitlines()[1:]:
            f = ln.split('\t')
            done += 1
            failed += f[6] != '0' or f[7] != '0'
    except OSError:
        pass
    sec = time.time() - int(t0)
    try:
        nj = open(f'{project}/logs/{sid}/parallel_jobs').read().strip()
    except OSError:
        nj = '?'
    left = f', about {dur(sec * (total - done) / done)} left' if done >= max(1, int(nj) if nj.isdigit() else 1) and total > done else ''
    return 'running', (done, total, f'running {dur(sec)}{left}, {nj} at a time' + (f', {failed} FAILED' if failed else ''))


def one_line(project):
    cfg, parts = config.load(project), []
    for f in sorted(glob.glob(f'{project}/state/*.running')):
        sid = os.path.basename(f)[:-len('.running')]
        run = running(project, sid)
        if run and run[0] == 'running' and sid != 'auto':
            d, t, x = run[1]
            parts.append(f'{sid} {d:,}/{t:,}' + (' FAILED JOBS' if 'FAILED' in x else ''))
    parts += [os.path.basename(f)[:-7] + ' FAILED' for f in sorted(glob.glob(f'{project}/state/*.failed'))]
    root, low = disk('/'), float(cfg.get('MIN_ROOT_FREE_GB') or 5)
    return ' | '.join([f"{cfg.get('PROJECT_NAME')}"] + (parts or ['nothing running'])
                      + [f"/ {root:.0f} GB free{' LOW' if root < low else ''}", f'data {disk(project):,.0f} GB free'])


def collect(project):
    cfg = config.load(project)
    fps = {}
    try:
        r = subprocess.run(['bash', os.path.join(config.HOME, 'pipeline', 'fingerprints.sh')], capture_output=True, text=True,
                           timeout=60, env=dict(os.environ, MAPA_HOME=config.HOME, MAPA_PROJECT=project))
        fps = dict(ln.split() for ln in r.stdout.splitlines() if len(ln.split()) == 2)
    except (OSError, subprocess.SubprocessError):
        pass
    callsets = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob(f'{project}/joint/*/samples.txt'))
    rows = []
    for cs, steps in [(None, PER_PROJECT)] + [(c, PER_CALLSET) for c in callsets]:
        for step in steps:
            if step == 'fetch' and not cfg.get('MANIFEST'):
                continue
            if step == 'persample' and not glob.glob(f'{project}/state/persample.[rf]*'):
                continue
            sid = step if cs is None else f'{step}@{cs}'
            row = dict(step=step, cs=cs, sid=sid, state='todo', text='')
            ok, fail = f'{project}/state/{sid}.ok', f'{project}/state/{sid}.failed'
            run = running(project, sid)
            if step == 'thresholds':
                if os.path.isfile(f'{project}/joint/{cs}/filter_params.env'):
                    kv = config.read_env(f'{project}/joint/{cs}/filter_params.env')
                    row.update(state='ok', text=' '.join(f'{k}={v}' for k, v in kv.items()))
                elif os.path.isfile(f'{project}/state/sitestats@{cs}.ok'):
                    row.update(state='wait', text=f'look at joint/{cs}/stats/filter_metrics.png, then: mapa thresholds')
            elif run:
                row.update(state=run[0], text=run[1])
            elif os.path.isfile(fail):
                row.update(state='failed', text=open(fail).read().strip() + f'   (mapa log {step})')
            elif os.path.isfile(ok):
                kv = dict(ln.rstrip('\n').split('=', 1) for ln in open(ok) if '=' in ln)
                row.update(state='ok', text=f"{kv.get('date', '')[:16]}  {kv.get('summary', '')}")
                if fps.get(sid) and fps[sid] != kv.get('fingerprint'):
                    row.update(state='stale', text='inputs changed since it was checked: run it again (only missing parts are made)')
            rows.append(row)
    return cfg, callsets, rows


def next_step(rows, callsets):
    for r in rows:
        opt = f" --callset {r['cs']}" if r['cs'] else ''
        if r['state'] == 'running':
            return None, f"{r['sid']} is running"
        if r['state'] == 'wait':
            return f"mapa plot{opt} --set QD_MIN=...", 'a person chooses the thresholds'
        if r['state'] != 'ok':
            if r['step'] == 'thresholds':
                continue
            return f"mapa run {r['step']}{opt}", WHAT[r['step']]
    if not callsets:
        return 'mapa callset NAME SAMPLE_LIST', 'define the samples of the joint call'
    return None, 'everything is done'


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', default=os.environ.get('MAPA_PROJECT', '.'))
    ap.add_argument('--brief', action='store_true')
    ap.add_argument('--line', action='store_true')
    a = ap.parse_args()
    if a.line:
        print(one_line(a.project))
        return
    cfg, callsets, rows = collect(a.project)
    n = len(config.list_of(os.path.join(a.project, cfg.get('SAMPLES', 'samples.txt'))))
    nr = sum(1 for x in open(f'{a.project}/RANGES') if x.strip()) if os.path.isfile(f'{a.project}/RANGES') else 0
    root, data = disk('/'), disk(a.project)
    cmd, why = next_step(rows, callsets)
    limit = float(cfg.get('MIN_ROOT_FREE_GB') or 5)
    alarm = f'ROOT DISK LOW: {root:.0f} GB free on /, containers need {limit:.0f} GB' if root < limit else ''

    if a.brief:
        print(f"Project {cfg.get('PROJECT_NAME')} in {a.project}: {n} samples, {nr} ranges, call sets: {', '.join(callsets) or 'none'}")
        print(f'Free: {root:.0f} GB on /, {data:,.0f} GB on the project disk')
        for r in rows:
            if r['state'] == 'running':
                d, t, x = r['text']
                print(f"  {r['sid']}: running, {d}/{t} jobs, {x}")
            elif r['state'] != 'todo':
                print(f"  {r['sid']}: {r['state']}. {r['text']}")
        print(f'Next: {cmd or "-"} ({why})')
        if alarm:
            print(alarm)
        return

    st = Style()
    tick = dict(ok='✔', running='▶', failed='✘', dead='✘', stale='↻', wait='★', todo='·') if st.utf else \
        dict(ok='+', running='>', failed='X', dead='X', stale='~', wait='*', todo='.')
    col = dict(ok='32', running='36', failed='31', dead='31', stale='33', wait='35', todo='90')
    main_rows = [r for r in rows if r['cs'] in (None, callsets[-1] if callsets else None)]
    share = sum(r['state'] == 'ok' for r in main_rows) / max(1, len(PER_PROJECT) - 1 - (not cfg.get('MANIFEST')) + len(PER_CALLSET))
    stage = min(int(share * (len(GROW) - 1) + 1e-9), len(GROW) - 1)
    print()
    print('  ' + st.c('1;35', 'MAPPING AGENT') + f"   {cfg.get('PROJECT_NAME')}   {n} samples, {nr or 'no'} ranges, ploidy {cfg.get('PLOIDY') or '?'}")
    print('  ' + (' ' if st.utf else '-').join(st.c('1;32', g) if i == stage else st.c('32' if i < stage else '90', g)
                                             for i, g in enumerate(GROW)))
    last = 0
    for r in rows:
        if r['cs'] != last:
            print('\n  ' + st.c('1', 'Samples' if r['cs'] is None else f"Joint call: {r['cs']} ({len(config.list_of(os.path.join(a.project, 'joint', r['cs'], 'samples.txt')))} samples)"))
            last = r['cs']
        text = r['text']
        if r['state'] == 'running':
            d, t, x = text
            w = 20
            k = int(w * d / t) if t else 0
            text = (('█' * k + '░' * (w - k)) if st.utf else '#' * k + '-' * (w - k)) + f' {d:,}/{t:,}  {x}'
        print(f"  {st.c(col[r['state']], tick[r['state']])} {r['step']:<11}{st.c('90', WHAT[r['step']].ljust(19))} {text}")
    print(f'\n  Free disk: {data:,.0f} GB project, ' + (st.c('1;31', f'{root:.0f} GB on /') if alarm else f'{root:.0f} GB on /'))
    if alarm:
        print('  ' + st.c('1;31', alarm))
    print('  ' + st.c('1', 'Next: ') + (f'{cmd}   ({why})' if cmd else why) + '\n')


if __name__ == '__main__':
    main()
