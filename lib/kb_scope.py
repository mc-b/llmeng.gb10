"""Gemeinsame physische Scope-Regeln für KB, Qdrant und Statistik."""
from pathlib import PurePosixPath
import re

from rag_topics import load_topics, source_paths


def relative_path(value):
    if not isinstance(value, str) or not value or '\\' in value or '\x00' in value:
        raise ValueError(f'Ungültiger relativer Pfad: {value!r}')
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in ('', '.', '..') for p in value.split('/')):
        raise ValueError(f'Ungültiger relativer Pfad: {value!r}')
    return path


def under(path, prefix):
    return path == prefix or path.startswith(prefix + '/')


def resolve_scope(config, scope):
    """Physische Präfixe aus einem Scope oder der Vereinigung mehrerer Topics."""
    if scope is None:
        return tuple(config.SOURCE_DIRS), 'kb-all'
    scopes = [scope] if isinstance(scope, str) else scope
    if not isinstance(scopes, (list, tuple)) or not scopes:
        raise ValueError('SCOPE: relativer Pfad, topics/<name>, topics, Liste oder None')
    topics = load_topics(config)
    prefixes, names = [], []
    for item in scopes:
        path = relative_path(item)
        if item == 'topics':
            if not topics:
                raise ValueError('Keine Topics in config/topics.yaml konfiguriert.')
            prefixes.extend(p for paths in topics.values() for p in paths)
            names.append('topics')
        elif path.parts[0] == 'topics':
            if len(path.parts) != 2 or path.parts[1].casefold() not in topics:
                raise ValueError(f'Unbekanntes Topic: {item}')
            name = path.parts[1].casefold()
            prefixes.extend(topics[name])
            names.append('topic-' + name)
        else:
            prefixes.append(item)
            names.append(item.replace('/', '-'))
    for prefix in prefixes:
        if relative_path(prefix).parts[0] not in config.SOURCE_DIRS:
            raise ValueError(f'Nicht konfigurierte Quelle: {prefix}')
    reduced = []
    for prefix in sorted(set(prefixes), key=lambda p: (p.count('/'), p)):
        if not any(under(prefix, p) for p in reduced):
            reduced.append(prefix)
    name = re.sub(r'[^A-Za-z0-9_.-]', '_', names[0]) if len(names) == 1 else 'kb-selection'
    return tuple(reduced), name


def matches_scope(config, prefixes, payload):
    """Prüft physische Pfade, ursprüngliche Web-URL-Pfade und physische areas."""
    path = payload.get('path')
    if isinstance(path, str) and any(under(path, prefix) for prefix in prefixes):
        return True
    return any(under(candidate, prefix) for candidate in source_paths(config, payload)
               for prefix in prefixes)
