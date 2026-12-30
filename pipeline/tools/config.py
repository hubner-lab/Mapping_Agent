"""Read the pipeline settings in the same order as common.sh (literal KEY=VALUE files)."""
import os
import re

HOME = os.environ.get('MAPA_HOME') or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def read_env(path):
    out = {}
    if os.path.isfile(path):
        with open(path) as fh:
            for line in fh:
                m = re.match(r'\s*([A-Za-z_]\w*)=([^#]*)', line)
                if m:
                    out[m[1]] = m[2].strip().strip('"\'')
    return out


def load(project, with_plan=True):
    cfg = read_env(os.path.join(HOME, 'config', 'defaults.env'))
    layers = [read_env(os.path.join(project, 'plan.env'))] if with_plan else []
    layers.append(read_env(os.path.join(project, 'project.env')))
    layers.append(dict(kv.split('=', 1) for kv in os.environ.get('MAPA_SET', '').split() if '=' in kv))
    for layer in layers:
        cfg.update({k: v for k, v in layer.items() if v != '' or k not in cfg})
    return cfg


def list_of(path):
    if not os.path.isfile(path):
        return []
    with open(path) as fh:
        return [ln.split()[0] for ln in fh if ln.strip() and not ln.lstrip().startswith('#')]
