#!/usr/bin/env python3
"""PreToolUse guard for the Mapping Agent: stops the commands that have hurt us before, and asks a person before
anything that destroys data or makes a scientific decision. Reads the hook JSON on stdin, prints a decision.

deny   raw docker run; conda without -p; output, temp or TMPDIR on the system disk; .bai/.tbi on huge genomes;
       hand-written state files
ask    docker pull/rmi/prune/kill; rm of results; kill; mapa stop; mapa thresholds; config changes once GVCFs exist

It is a safety net against accidents, not a security boundary: the pipeline scripts carry the same checks themselves.
"""
import json
import os
import re
import shlex
import sys

HOME = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
WRAPPERS = {'sudo', 'nohup', 'time', 'setsid', 'env', 'command', 'exec', 'nice', 'ionice', 'then', 'do', 'else', '!', '{'}
RESULTS = re.compile(r'(^|/)(BAM|GVCF|GVCF_reblock|joint|reference|state|RANGES|intervals|TRIMMED|RAW_PUB|reads\.tsv|samples\.txt|project\.env)(/|$|\*)')
OUT_OPTS = {'-o', '-O', '--output', '--out', '--outdir', '--tmp-dir', '--TMP_DIR', '--tmpdir', '-T', '-C', '--directory', '--dir', '-P'}


def project():
    p = os.environ.get('MAPA_PROJECT')
    f = os.path.join(HOME, '.active_project')
    if not p and os.path.isfile(f):
        p = open(f).read().strip()
    return p if p and os.path.isfile(os.path.join(p, 'project.env')) else None


def setting(p, key):
    val = ''
    for f in (os.path.join(HOME, 'config', 'defaults.env'), os.path.join(p, 'project.env')):
        if os.path.isfile(f):
            for ln in open(f):
                m = re.match(key + r'=([^#]*)', ln)
                if m and m[1].strip():
                    val = m[1].strip()
    return val


def huge(p):
    try:
        with open(os.path.join(p, setting(p, 'REF') + '.fai')) as fh:
            return any(int(ln.split('\t')[1]) > 536870911 for ln in fh)
    except (OSError, ValueError, IndexError):
        return False


def on_root_disk(path, cwd):
    """Would writing here land on the system disk of a server whose project lives on another disk?"""
    if sys.platform != 'linux' and not os.environ.get('MAPA_TEST_ROOT_DEV'):
        return False
    if '$' in path or path.startswith(('/dev/', '/proc/', '&', '-')) or not path:
        return False
    path = os.path.join(cwd, os.path.expanduser(path))
    while not os.path.exists(path):
        path = os.path.dirname(path)
    p = project()
    try:
        root = os.stat('/').st_dev
        if p and os.stat(p).st_dev == root:
            return False                      # single-disk machine: nothing to protect
        return os.stat(path).st_dev == root
    except OSError:
        return False


def simple_commands(text):
    """Split shell text into commands (lists of words). Heredoc bodies are data, not commands."""
    text = re.sub(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n.*?\n\s*\2\b", ' ', text, flags=re.S)
    text = text.replace('\\\n', ' ').replace('\n', ' ; ')
    lex = shlex.shlex(text, posix=True, punctuation_chars='();<>|&')
    lex.whitespace_split, lex.commenters = True, ''
    out, cur = [], []
    for tok in lex:
        if tok and set(tok) <= set('();|&'):
            out.append(cur)
            cur = []
        else:
            cur.append(tok)
    return [c for c in out + [cur] if c]


def strip(cmd):
    while cmd and (cmd[0] in WRAPPERS or re.match(r'^[A-Za-z_]\w*=', cmd[0])):
        cmd = cmd[1:]
    return cmd


def judge(text, cwd, depth=0):
    """Yield (decision, reason) for everything in the command that matters."""
    try:
        cmds = simple_commands(text)
    except ValueError:
        if re.search(r'\bdocker\s+(run|create)\b', text):
            yield 'deny', 'This command cannot be parsed and contains docker run. Start containers through mapa.'
        return
    p = project()
    for raw in cmds:
        for w in raw:
            m = re.match(r'^(TMPDIR|TMP|CONDA_PKGS_DIRS|DOCKER_TMPDIR)=(.+)', w)
            if m and on_root_disk(m[2], cwd):
                yield 'deny', f'{m[1]} would point to the system disk. Temporary files belong in the project: TEMP/'
        for i, w in enumerate(raw):
            if set(w) <= set('<>&') and '>' in w and i + 1 < len(raw) and on_root_disk(raw[i + 1], cwd):
                yield 'deny', f'"{raw[i + 1]}" is on the system disk (/), which is nearly full on our server. Write into the project folder (TEMP/ for temporary files).'
        c = strip(raw)
        if not c:
            continue
        prog, args = os.path.basename(c[0]), c[1:]
        if prog in ('bash', 'sh', 'zsh') and '-c' in args and depth < 3:
            k = args.index('-c')
            if k + 1 < len(args):
                yield from judge(args[k + 1], cwd, depth + 1)
            continue
        if prog == 'cd' and args:
            cwd = os.path.join(cwd, os.path.expanduser(args[0]))
        sub = next((a for a in args if not a.startswith('-')), '')

        if prog in ('docker', 'podman'):
            if sub in ('run', 'create', 'compose'):
                yield 'deny', ('Raw "docker run" is how our system disk was filled twice (json logs, silent image pulls). '
                               'Use the mapa steps; pipeline/lib/docker.sh adds the safety options.')
            elif sub in ('pull', 'load', 'build', 'import'):
                yield 'ask', 'This writes an image to the disk that Docker uses. Check first: df -h "$(docker info -f {{.DockerRootDir}})". Never while a step is running.'
            elif sub in ('rmi', 'prune', 'kill', 'stop', 'rm', 'system', 'image', 'volume', 'builder', 'container') and (
                    sub in ('rmi', 'kill', 'stop', 'rm') or {'prune', 'rm', 'remove'} & set(args)):
                yield 'ask', 'This removes images or stops containers, perhaps of other people. To stop our own step: mapa stop STEP.'
        elif prog in ('conda', 'mamba', 'micromamba') and {'create', 'install', 'update'} & set(args) and not {'-p', '--prefix'} & set(args):
            yield 'deny', 'conda without -p installs into the home folder on the system disk. Use: mapa setup-env (or -p DIR with CONDA_PKGS_DIRS on the data disk).'
        elif prog in ('pip', 'pip3') and 'install' in args and not {'--target', '--prefix', '-t'} & set(args):
            yield 'ask', 'pip may install into the home folder on the system disk. The tools env is described in envs/tools.yml.'
        elif prog in ('kill', 'pkill', 'killall'):
            yield 'ask', 'To stop a pipeline step use: mapa stop STEP. It also stops the containers; kill alone leaves them running.'
        elif prog == 'rm':
            files = [a for a in args if not a.startswith('-')]
            rec = any(re.match(r'^-\w*[rR]', a) or a == '--recursive' for a in args)
            for f in files:
                full = os.path.normpath(os.path.join(cwd, os.path.expanduser(f)))
                if full in ('/', os.path.expanduser('~')) or (p and full in (p, os.path.dirname(p))):
                    yield 'deny', f'rm of {full} would delete the whole project or more.'
                elif RESULTS.search(f) or (rec and not re.search(r'(^|/)TEMP(/|$)', full)):
                    yield 'ask', f'This deletes results: {f}. Look at it first; every step can be re-run without deleting anything.'
        elif prog == 'mapa':
            if sub == 'stop':
                yield 'ask', 'Stops a running step. Finished outputs are kept, running jobs start over (a stopped GenomicsDBImport range restarts from zero).'
            elif sub == 'thresholds' and any(re.match(r'^[A-Z_]+=', a) for a in args):
                yield 'ask', 'Filter thresholds are a scientific decision. Confirm that you have seen the distribution plot and want these values.'
        elif p and prog in ('tabix', 'samtools', 'bcftools') and huge(p):
            short = ''.join(a[1:] for a in args if re.match(r'^-[A-Za-z]+$', a))
            if (prog == 'tabix' and '--csi' not in args and 'C' not in short and {'-p', '-f', '--preset'} & set(args)) \
                    or (prog == 'samtools' and sub == 'index' and 'c' not in short and '--csi' not in args) \
                    or (prog == 'bcftools' and sub == 'index' and ('t' in short or '--tbi' in args)):
                yield 'deny', ('This genome has a chromosome longer than 536,870,911 bp: .bai and .tbi cannot hold it. '
                               'Use .csi: samtools index -c, tabix --csi, bcftools index -c.')
        if prog in ('cp', 'mv', 'rsync', 'ln') and len(args) > 1 and ':' not in args[-1] and on_root_disk(args[-1], cwd):
            yield 'deny', f'The target {args[-1]} is on the system disk (/). Keep everything in the project folder.'
        if prog == 'tee':
            for a in args:
                if on_root_disk(a, cwd):
                    yield 'deny', f'{a} is on the system disk (/). Write into the project folder.'
        if prog not in ('df', 'ls', 'grep', 'ps', 'stat', 'findmnt', 'sort') or prog == 'sort':
            for i, a in enumerate(args):
                val = args[i + 1] if a in OUT_OPTS and i + 1 < len(args) else a.split('=', 1)[1] if a.split('=')[0] in OUT_OPTS and '=' in a else ''
                if val.startswith(('/', '~')) and prog not in ('git', 'find', 'ssh', 'curl') and on_root_disk(val, cwd) or \
                        (prog in ('curl', 'wget') and a in ('-o', '-O', '-P', '--output') and val and on_root_disk(val, cwd)):
                    yield 'deny', f'{val} is on the system disk (/). Use the project folder, TEMP/ for temporary files.'


def judge_file(path, cwd):
    p = project()
    full = os.path.normpath(os.path.join(cwd, os.path.expanduser(path)))
    if on_root_disk(full, cwd):
        yield 'deny', f'{full} is on the system disk (/). Keep files in the project or pipeline folder.'
    if p and full.startswith(os.path.join(HOME, 'pipeline') + os.sep) and any(
            f.endswith('.running') for f in (os.listdir(os.path.join(p, 'state')) if os.path.isdir(os.path.join(p, 'state')) else [])):
        yield 'ask', 'A step is running. bash reads its script while it runs, so changing it now can break the running step. Better wait until it is done.'
    if p and full.startswith(p + os.sep):
        rel = os.path.relpath(full, p)
        if rel.startswith('state' + os.sep):
            yield 'deny', 'State files are written only by "mapa check", after every output was verified.'
        called = os.path.isdir(os.path.join(p, 'GVCF')) and any(True for _ in os.scandir(os.path.join(p, 'GVCF')))
        if called and (rel in ('project.env', 'plan.env', 'RANGES') or rel.startswith('intervals')):
            yield 'ask', f'GVCFs exist already. Changing {rel} (ploidy, reference, ranges, image) can make them unusable. Is this change wanted?'
        if rel.endswith('filter_params.env'):
            yield 'ask', 'Thresholds are set with "mapa thresholds", which records who chose them and keeps the old ones.'


def main():
    d = json.load(sys.stdin)
    t, cwd = d.get('tool_input', {}), d.get('cwd') or os.getcwd()
    found = list(judge(t['command'], cwd)) if 'command' in t else list(judge_file(t.get('file_path') or t.get('notebook_path') or '', cwd))
    for level in ('deny', 'ask'):
        why = [r for k, r in found if k == level]
        if why:
            print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': level,
                                                     'permissionDecisionReason': 'Mapping Agent guard: ' + ' | '.join(dict.fromkeys(why))}}))
            return


if __name__ == '__main__':
    main()
