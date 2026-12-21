"""Git-Repositories und spezifische Aufbereitung."""
import importlib.util
import os
import re
from pathlib import Path
import subprocess
import sys
from fnmatch import fnmatchcase


def load_source_config(path):
    """Git-Checkouts, Git-Gruppen und Webseiten getrennt lesen."""
    import yaml

    with Path(path).open(encoding='utf-8') as stream:
        document = yaml.safe_load(stream)
    if not isinstance(document, dict) or set(document) - {'repositories', 'groups', 'websites'}:
        raise ValueError('sources.yaml: repositories, groups oder websites erwartet')
    sources, groups = {}, {}

    def mapping(value, label):
        if not isinstance(value, dict):
            raise ValueError(f'{label}: Mapping erwartet')
        return value

    def validate_name(name):
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or name == 'out':
            raise ValueError(f'Ungültiger Verzeichnisname: {name!r}')

    def add(entries, group=None):
        names = []
        for name, item in mapping(entries, 'Repositories').items():
            validate_name(name)
            checkout = f'{group}/{name}' if group else name
            if checkout in sources:
                raise ValueError(f'Doppelter Repository-Pfad: {checkout}')
            if not isinstance(item, dict) or set(item) != {'url'}:
                raise ValueError(f'{checkout}: genau eine vollständige URL erwartet')
            url = item['url']
            if not isinstance(url, str) or not url.strip() or url != url.strip():
                raise ValueError(f'{checkout}: ungültige Git-URL')
            sources[checkout] = url
            names.append(checkout)
        return tuple(names)

    add(document.get('repositories', {}))
    for group, entries in mapping(document.get('groups', {}), 'groups').items():
        validate_name(group)
        if group in sources:
            raise ValueError(f'{group}: Repository und Gruppe dürfen nicht denselben Pfad haben')
        groups[group] = add(entries, group)
        if not groups[group]:
            raise ValueError(f'{group}: keine Repositories konfiguriert')
    websites = {}
    for name, item in mapping(document.get('websites', {}), 'websites').items():
        from web_sources import website_options
        validate_name(name)
        if name in sources or name in groups or name == 'project':
            raise ValueError(f'{name}: Name für Webseite bereits belegt')
        websites[name] = website_options(name, item)
    if not sources and not websites:
        raise ValueError('sources.yaml: keine Quellen konfiguriert')
    return sources, groups, websites


def repository_config(config, name):
    if name in getattr(config, 'WEBSITES', {}):
        return None
    path = Path(config.KB_ROOT) / name / 'scripts/config.py'
    if not path.is_file():
        return None
    spec = importlib.util.spec_from_file_location('kb_config_' + name.replace('-', '_'), path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module

def is_special(config, path):
    rel = path.relative_to(config.KB_ROOT)
    settings = config.KB_SETTINGS.get(rel.parts[0])
    if hasattr(settings, 'owns_source'):
        return settings.owns_source(config, path)
    return any(fnmatchcase(rel.as_posix().casefold(), pattern.casefold()) for pattern in getattr(settings, 'SPECIAL_GLOBS', ()))

def sync_repositories(config, *, report=None):
    """Optionaler Laufbericht bleibt auch bei einem Teilfehler verfügbar."""
    if report is None:
        report = {}
    config.KB_ROOT.mkdir(parents=True, exist_ok=True)
    failures = []
    for name, url in config.REPOSITORIES.items():
        path = config.KB_ROOT / name
        step = "Checkout prüfen"
        try:
            if not path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                step = "Clone"
                subprocess.run(['git', 'clone', url, str(path)], check=True)
            elif not (path / '.git').exists():
                report[name] = 'Übersprungen – lokales Verzeichnis ohne Git'
                print(f'{name}: lokales Verzeichnis ohne Git')
                failures.append(name)
                continue
            else:
                remote = subprocess.check_output(['git', '-C', str(path), 'remote', 'get-url', 'origin'], text=True).strip()
                if remote != url:
                    report[name] = 'Übersprungen – abweichendes origin'
                    print(f'{name}: origin weicht von sources.yaml ab; kein Pull. URL prüfen und bei Bedarf git remote set-url origin verwenden.')
                    failures.append(name)
                    continue
                status = subprocess.check_output(['git', '-C', str(path), 'status', '--porcelain'], text=True)
                if status.strip():
                    report[name] = 'Übersprungen – lokale Änderungen'
                    print(f'{name}: lokale Änderungen; kein Pull')
                    continue
                step = "Pull --ff-only"
                subprocess.run(['git', '-C', str(path), 'pull', '--ff-only'], check=True)
            action, step = step, 'Git LFS Pull'
            subprocess.run(['git', '-C', str(path), 'lfs', 'pull'], check=True)
            report[name] = f'{action} und Git LFS Pull erfolgreich'
        except (OSError, subprocess.CalledProcessError) as exc:
            report[name] = f'{step} fehlgeschlagen ({type(exc).__name__})'
            print(f'{name}: {exc}')
            failures.append(name)
    if failures:
        raise RuntimeError(f'Git-Synchronisation fehlgeschlagen: {failures}')

def run_scripts(config, filename, *, report=None):
    if report is None:
        report = {}
    failures = []
    for name in config.SOURCE_DIRS:
        if name in getattr(config, 'WEBSITES', {}):
            continue
        path = config.KB_ROOT / name / 'scripts' / filename
        if not path.is_file():
            continue
        print(f'{name}: {filename}', flush=True)
        try:
            subprocess.run([sys.executable, str(path)], cwd=path.parent.parent,
                           env={**os.environ, 'PYTHONPATH': os.pathsep.join(filter(None, (str(config.PROJECT_ROOT / 'lib'), os.environ.get('PYTHONPATH'))))}, check=True)
            report[name] = 'erfolgreich'
        except (OSError, subprocess.CalledProcessError) as exc:
            code = getattr(exc, 'returncode', str(exc))
            report[name] = f'Fehler ({code})'
            failures.append((name, code))
    if failures:
        raise RuntimeError(f'Scripts fehlgeschlagen: {failures}')
