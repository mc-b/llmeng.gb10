"""Instanzpfade aus der gemeinsamen Helm-/Python-Konfiguration."""
import argparse
from pathlib import Path
import re
import yaml


def load_shared(project_root=None):
    project = Path(project_root or Path(__file__).resolve().parents[1])
    with (project / 'config/config.yaml').open() as stream:
        return yaml.safe_load(stream)['global']


def storage_root(shared):
    base = Path(shared['root'])
    if not base.is_absolute() or '..' in base.parts or base == Path('/'):
        raise ValueError('global.root: absoluter Basispfad erforderlich')
    return base


def hf_cache_path(shared):
    return storage_root(shared) / 'vllm/huggingface'


def instance_paths(namespace, shared):
    if not re.fullmatch(r'[a-z0-9](?:[-a-z0-9]{0,61}[a-z0-9])?', namespace):
        raise ValueError(f'Ungültiger Kubernetes-Namespace: {namespace}')
    data = storage_root(shared) / namespace
    return data, data / 'project'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('namespace')
    parser.add_argument('field', choices=('data-root', 'project-root', 'llm-profile', 'hf-cache'))
    args = parser.parse_args()
    shared = load_shared()
    data, project = instance_paths(args.namespace, shared)
    print({'data-root': data, 'project-root': project, 'llm-profile': shared['llm']['profile'], 'hf-cache': hf_cache_path(shared)}[args.field])
