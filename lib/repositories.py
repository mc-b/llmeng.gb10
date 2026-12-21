"""Git-Repositories und spezifische Aufbereitung."""
import importlib.util
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys
from fnmatch import fnmatchcase
from urllib.parse import urlsplit, unquote


def load_source_config(path, *, with_options=False):
    """Git-Checkouts, Git-Gruppen und Webseiten getrennt lesen."""
    import yaml

    with Path(path).open(encoding='utf-8') as stream:
        document = yaml.safe_load(stream)
    if not isinstance(document, dict) or set(document) - {'repositories', 'groups', 'websites'}:
        raise ValueError('sources.yaml: repositories, groups oder websites erwartet')
    sources, groups, options = {}, {}, {}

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
            if not isinstance(item, dict) or 'url' not in item or set(item) - {'url', 'include', 'exclude', 'pdf_images'}:
                raise ValueError(f'{checkout}: url, optional include, exclude und pdf_images erwartet')
            url = item['url']
            if not isinstance(url, str) or url != url.strip():
                raise ValueError(f'{checkout}: ungültige URL')
            if url.startswith('file:'):
                external_url_path(url)
            opts = {}
            for key in ('exclude', 'pdf_images'):
                if key in item:
                    opts[key] = patterns(item[key], f'{checkout}.{key}')
            if 'include' in item:
                if url.startswith('file:'):
                    raise ValueError(f'{checkout}: include bei file:// nicht zulässig (externes Verzeichnis bleibt unverändert)')
                opts['include'] = include_paths(item['include'], f'{checkout}.include')
            sources[checkout] = '' if url == '-' else url
            options[checkout] = opts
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
    return (sources, groups, websites, options) if with_options else (sources, groups, websites)


def external_path(value):
    """Absolute lokale Verzeichnisse, keine relativen Pfade oder Globs."""
    if (not isinstance(value, str) or value != value.strip() or not value.startswith('/')
            or value.startswith('//') or '\\' in value
            or any(ord(char) < 32 or ord(char) == 127 for char in value)
            or any(part == '..' for part in value.split('/'))):
        raise ValueError(f'Ungültiges externes Verzeichnis: {value!r}')
    path = Path(value)
    if path == Path('/'):
        raise ValueError('Das Root-Verzeichnis darf nicht eingebunden werden')
    return path


def include_paths(values, label):
    """Liste mit jeweils einem relativen Linkpfad -> absolutes Originalverzeichnis."""
    if not isinstance(values, list):
        raise ValueError(f'{label}: Liste mit je einer Linkpfad-Zuordnung erwartet')

    links = {}
    for entry in values:
        if not isinstance(entry, dict) or len(entry) != 1:
            raise ValueError(f'{label}: pro Listeneintrag genau eine Linkpfad-Zuordnung erwartet')
        alias, value = next(iter(entry.items()))
        target = external_path(value)
        if (not isinstance(alias, str) or not alias or alias != alias.strip()
                or '\\' in alias or any(ord(char) < 32 or ord(char) == 127 for char in alias)
                or any(not part or part.startswith('.') or part == '__pycache__' for part in alias.split('/'))
                or alias.split('/')[0] in {'scripts', 'prompts'}):
            raise ValueError(f'{label}: ungültiger relativer Linkpfad {alias!r}')
        if any(alias == other or alias.startswith(other + '/') or other.startswith(alias + '/')
               for other in links):
            raise ValueError(f'{label}: doppelter oder überlappender Linkpfad {alias!r}')
        links[alias] = target.as_posix()
    return links


def external_url_path(url):
    parsed = urlsplit(url)
    if parsed.scheme != 'file' or parsed.netloc or parsed.query or parsed.fragment or not url.startswith('file:///'):
        raise ValueError(f'Lokale URL file:///absoluter/pfad erwartet: {url!r}')
    return external_path(unquote(parsed.path))


def patterns(values, label):
    if not isinstance(values, list):
        raise ValueError(f'{label}: Liste relativer Pfade oder Glob-Muster erwartet')
    result = []
    for value in values:
        if not isinstance(value, str) or not value or value != value.strip() or '\\' in value or '\x00' in value:
            raise ValueError(f'{label}: ungültiges Muster {value!r}')
        value = value.rstrip('/')
        if any(part in ('', '.', '..') for part in value.split('/')):
            raise ValueError(f'{label}: relativer Pfad erwartet: {value!r}')
        result.append(value)
    return tuple(dict.fromkeys(result))


def repository_options(config, path):
    """Regeln beziehen sich auf den Checkout, auch innerhalb einer Gruppe."""
    rel = Path(path).relative_to(config.KB_ROOT)
    for count in range(len(rel.parts), 0, -1):
        name = '/'.join(rel.parts[:count])
        options = getattr(config, 'REPOSITORY_OPTIONS', {})
        if name in options:
            return options[name], PurePosixPath(*rel.parts[count:])
    return {}, PurePosixPath(*rel.parts)


def matches_patterns(relative, rules):
    # Verzeichnispräfixe und Globs gelten auch für sämtliche Nachkommen.
    candidates = [relative.as_posix(), *(p.as_posix() for p in relative.parents if p.parts)]
    return any(fnmatchcase(candidate, rule) or
               (rule.startswith('**/') and fnmatchcase(candidate, rule[3:]))
               for candidate in candidates for rule in rules)


def pdf_images_selected(config, path):
    if Path(path).suffix.lower() != '.pdf' or is_special(config, path):
        return False
    opts, relative = repository_options(config, path)
    return matches_patterns(relative, opts.get('pdf_images', ()))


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
    opts, relative = repository_options(config, path)
    # Eine explizite exclude-Liste ist massgebend für diesen Checkout.
    # Ohne Liste bleiben historische Fachkonfigurationen unverändert.
    if 'exclude' in opts:
        return matches_patterns(relative, opts['exclude'])
    rel = Path(path).relative_to(config.KB_ROOT)
    settings = getattr(config, 'KB_SETTINGS', {}).get(rel.parts[0])
    if hasattr(settings, 'owns_source'):
        return settings.owns_source(config, path)
    return any(fnmatchcase(rel.as_posix().casefold(), pattern.casefold()) for pattern in getattr(settings, 'SPECIAL_GLOBS', ()))


def ensure_link(path, target):
    """Idempotent: nur neue Links anlegen, niemals Daten oder fremde Links ersetzen."""
    target = Path(target)
    if not target.is_dir():
        raise OSError(f'Externes Verzeichnis fehlt oder ist nicht eingehängt: {target}')
    if path.is_symlink():
        if path.resolve() == target.resolve():
            return
        raise ValueError(f'Link zeigt auf ein anderes Ziel: {path}')
    if path.exists():
        raise ValueError(f'Zielpfad existiert bereits: {path}')
    if target.resolve().is_relative_to(path.resolve()):
        raise ValueError(f'Zyklische Einbindung: {path} -> {target}')
    if path.parent.resolve().is_relative_to(target.resolve()):
        raise ValueError(f'Zyklische Einbindung: {path} -> {target}')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.symlink_to(target, target_is_directory=True)


def include_links(config, name, path):
    links = getattr(config, 'REPOSITORY_OPTIONS', {}).get(name, {}).get('include', {})
    if links:
        # Auch ein Gruppenverzeichnis kann bereits ein Symlink sein.
        for parent in (path, *path.parents):
            if parent == Path(config.KB_ROOT):
                break
            if parent.is_symlink():
                raise ValueError(f'Keine include-Links in externem Checkout anlegen: {parent}')
    return links


def ensure_include_link(checkout, alias, target):
    """Eltern innerhalb des Checkouts dürfen keine symbolischen Links sein."""
    if checkout.is_symlink():
        raise ValueError(f'Keine include-Links in externem Checkout anlegen: {checkout}')
    parent = checkout
    for part in PurePosixPath(alias).parts[:-1]:
        parent = parent / part
        if parent.is_symlink() or (parent.exists() and not parent.is_dir()):
            raise ValueError(f'Kein reguläres include-Elternverzeichnis: {parent}')
    ensure_link(checkout / alias, target)


def git_dirty(path, links):
    # Nur exakt konfigurierte, unverfolgte und korrekt verlinkte Pfade ignorieren.
    # Kein gitignore und keine Änderungen an versionierten Dateien.
    status = subprocess.check_output(['git', '-C', str(path), 'status', '--porcelain', '-z', '--untracked-files=all'])
    entries = status.split(b'\0')
    for entry in entries:
        if not entry:
            continue
        if entry.startswith(b'?? '):
            name = os.fsdecode(entry[3:])
            if name in links and (path / name).is_symlink() and (path / name).resolve() == Path(links[name]).resolve():
                continue
        return True
    return False


def sync_repositories(config, *, report=None):
    """Git, bestehende Daten und explizite lokale Verzeichnisse synchronisieren."""
    if report is None:
        report = {}
    config.KB_ROOT.mkdir(parents=True, exist_ok=True)
    failures = []
    for name, url in config.REPOSITORIES.items():
        path = config.KB_ROOT / name
        step = 'Checkout prüfen'
        try:
            links = include_links(config, name, path)
            if url in ('', '-'):
                if not path.is_dir():
                    raise OSError(f'Lokales Verzeichnis fehlt: {path}')
                action = 'Lokales Verzeichnis (kein Git)'
            elif url.startswith('file:'):
                step = 'Externe Quelle einbinden'
                ensure_link(path, external_url_path(url))
                action = 'Externes Verzeichnis (kein Git)'
            else:
                if path.is_symlink():
                    raise ValueError(f'Git-Checkout darf kein Symlink sein: {path}')
                if not path.exists():
                    path.parent.mkdir(parents=True, exist_ok=True)
                    step = 'Clone'
                    subprocess.run(['git', 'clone', url, str(path)], check=True)
                elif not (path / '.git').exists():
                    raise ValueError(f'Lokales Verzeichnis ohne Git: {path}')
                else:
                    remote = subprocess.check_output(['git', '-C', str(path), 'remote', 'get-url', 'origin'], text=True).strip()
                    if remote != url:
                        raise ValueError('origin weicht von sources.yaml ab; kein Pull')
                    if git_dirty(path, links):
                        report[name] = 'Übersprungen – lokale Änderungen'
                        print(f'{name}: lokale Änderungen; kein Pull')
                        # Links sind unabhängig von Git, nichts überschreiben.
                        for alias, target in links.items():
                            ensure_include_link(path, alias, target)
                        continue
                    step = 'Pull --ff-only'
                    subprocess.run(['git', '-C', str(path), 'pull', '--ff-only'], check=True)
                action, step = step, 'Git LFS Pull'
                subprocess.run(['git', '-C', str(path), 'lfs', 'pull'], check=True)
                action += ' und Git LFS Pull erfolgreich'
            step = 'Include-Verzeichnisse einbinden'
            for alias, target in links.items():
                ensure_include_link(path, alias, target)
            report[name] = action + (f'; {len(links)} lokale Links' if links else '')
        except (OSError, ValueError, subprocess.CalledProcessError) as exc:
            report[name] = f'{step} fehlgeschlagen ({exc})'
            print(f'{name}: {exc}')
            failures.append(name)
    if failures:
        raise RuntimeError(f'Quellen-Synchronisation fehlgeschlagen: {failures}')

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
                           env={**os.environ, 'LLMENG_SPECIAL_EXTRACT': '1', 'PYTHONPATH': os.pathsep.join(filter(None, (str(config.PROJECT_ROOT / 'lib'), os.environ.get('PYTHONPATH'))))}, check=True)
            report[name] = 'erfolgreich'
        except (OSError, subprocess.CalledProcessError) as exc:
            code = getattr(exc, 'returncode', str(exc))
            report[name] = f'Fehler ({code})'
            failures.append((name, code))
    if failures:
        raise RuntimeError(f'Scripts fehlgeschlagen: {failures}')
