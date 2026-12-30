#!/usr/bin/env python3
"""Checks of .claude/hooks/guard.py.  python3 tests/test_guard.py DIR   (DIR: an empty folder on another disk than /)"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
proj = os.path.abspath(sys.argv[1])
for d in ('reference', 'GVCF', 'TEMP', 'state', 'joint/all'):
    os.makedirs(f'{proj}/{d}', exist_ok=True)
open(f'{proj}/project.env', 'w').write('REF=reference/x.fa\n')
open(f'{proj}/GVCF/a.g.vcf.gz', 'w').write('x')


def ask(tool, cwd=proj, **inp):
    r = subprocess.run([sys.executable, f'{HERE}/.claude/hooks/guard.py'], text=True, capture_output=True,
                       input=json.dumps(dict(tool_name=tool, tool_input=inp, cwd=cwd)), env=dict(os.environ, MAPA_PROJECT=proj))
    if r.returncode:
        return 'CRASH ' + r.stderr[-300:]
    return json.loads(r.stdout)['hookSpecificOutput']['permissionDecision'] if r.stdout.strip() else 'pass'


CASES = [
    # everyday work must pass untouched
    ('pass', 'mapa status'), ('pass', 'mapa run hc --pilot'), ('pass', 'df -h / && docker ps'), ('pass', 'docker image inspect x'),
    ('pass', 'docker system df'), ('pass', 'ls /tmp; cat /etc/os-release > TEMP/os.txt'), ('pass', 'mapa thresholds --callset all'),
    ('pass', 'mapa plan 2>/dev/null | head'), ('pass', 'grep -c . RANGES 2>&1'), ('pass', 'rm -f TEMP/x.txt'), ('pass', 'rm -rf TEMP/partial'),
    ('pass', 'tail -n 5 logs/hc/run.log | grep "docker run"'), ('pass', "python3 - <<'X'\nprint('docker run > /tmp/x')\nX"),
    ('pass', 'conda create -y -p envs/x bcftools'), ('pass', 'sort -T TEMP a > b'), ('pass', 'echo "a > /tmp/x"'), ('pass', 'ls >/dev/null'),
    # denied
    ('deny', 'docker run --rm ubuntu ls'), ('deny', 'cd x && sudo docker run ubuntu'), ('deny', 'bash -c "docker run ubuntu"'),
    ('deny', 'nohup docker run ubuntu &'), ('deny', 'x=$(docker run ubuntu)'), ('deny', 'for i in 1; do docker run u; done'),
    ('deny', 'conda create -n vcf bcftools'), ('deny', 'mamba install bcftools'), ('deny', 'echo a > /tmp/x'), ('deny', 'echo a >/tmp/x'),
    ('deny', 'echo a >> ~/log.txt'), ('deny', 'export TMPDIR=/tmp'), ('deny', 'TMPDIR=/tmp sort a'), ('deny', 'sort -T /tmp a'),
    ('deny', 'cp a.vcf /root/'), ('deny', 'ls | tee /tmp/out'), ('deny', 'curl -o /tmp/f https://x.y/z'), ('deny', f'rm -rf {proj}'), ('deny', 'rm -rf /'),
    # a person decides
    ('ask', 'docker pull broadinstitute/gatk:4.7.0.0'), ('ask', 'docker rmi x'), ('ask', 'docker system prune -a'), ('ask', 'docker kill x'),
    ('ask', 'docker container prune'), ('ask', 'rm -rf BAM'), ('ask', 'rm GVCF/a.g.vcf.gz'), ('ask', 'rm -r joint/all/DBI'), ('ask', 'kill 123'),
    ('ask', 'mapa stop hc'), ('ask', '/x/Mapping_Agent/mapa thresholds QD_MIN=20 MQ_MIN=50'), ('ask', 'pip install multiqc'),
]
HUGE = [('deny', 'samtools index BAM/a.bam'), ('deny', 'samtools index -@ 8 BAM/a.bam'), ('pass', 'samtools index -c BAM/a.bam'), ('deny', 'tabix -p vcf a.vcf.gz'),
        ('pass', 'tabix --csi -p vcf a.vcf.gz'), ('deny', 'bcftools index -t a.vcf.gz'), ('pass', 'bcftools index a.vcf.gz'), ('pass', 'tabix a.vcf.gz chr1:1-5')]
FILES = [('ask', 'project.env'), ('ask', 'RANGES'), ('deny', 'state/hc.ok'), ('deny', '/tmp/x.sh'), ('pass', 'notes.md'), ('ask', 'joint/all/filter_params.env')]
bad = 0


def check(want, got, what):
    global bad
    if want != got:
        bad += 1
        print(f'WRONG  want {want}, got {got}: {what}')


from concurrent.futures import ThreadPoolExecutor                         # noqa: E402
with ThreadPoolExecutor(8) as ex:
    open(f'{proj}/reference/x.fa.fai', 'w').write('chr1\t1000\t0\t60\t61\n')
    small = [('pass', 'samtools index BAM/a.bam')]
    for (w, c), g in zip(CASES + small, ex.map(lambda x: ask('Bash', command=x[1]), CASES + small)):
        check(w, g, c)
    for (w, f), g in zip(FILES, ex.map(lambda x: ask('Write', file_path=x[1]), FILES)):
        check(w, g, 'write ' + f)
    step = f'{HERE}/pipeline/steps/hc.sh'
    check('pass', ask('Edit', file_path=step), 'edit a step, nothing running')
    open(f'{proj}/state/hc.running', 'w').write('1 1 x')
    check('ask', ask('Edit', file_path=step), 'edit a step while one is running')
    os.remove(f'{proj}/state/hc.running')
    open(f'{proj}/reference/x.fa.fai', 'w').write('chr1\t600000000\t0\t60\t61\n')
    for (w, c), g in zip(HUGE, ex.map(lambda x: ask('Bash', command=x[1]), HUGE)):
        check(w, g, 'huge genome: ' + c)
n = len(CASES) + 1 + len(FILES) + len(HUGE) + 2
print(f'guard: {n - bad} of {n} checks right')
sys.exit(bool(bad))
