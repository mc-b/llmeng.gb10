"""Virtuelle Themenbereiche: Quellen zuordnen, ohne Chunks oder Vektoren zu ändern."""
from collections import defaultdict
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

TOPIC_PREFIX = 'topics/'


def load_topics(config):
    """Lese die optionale, eigenständige Themenkonfiguration.

    Die Konfiguration ist massgebend für alle virtuellen Bereiche in der
    Collection. Ein fehlendes/entferntes Topic wird beim Abgleich entfernt.
    """
    import yaml
    if TOPIC_PREFIX.rstrip('/') in config.SOURCE_DIRS:
        raise ValueError('Der Quellenname topics ist für virtuelle Themenbereiche reserviert')
    path = Path(config.PROJECT_ROOT) / 'config/topics.yaml'
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'topics'} or not isinstance(data['topics'], dict):
        raise ValueError('topics.yaml: Mapping topics erwartet (für keine Themen: topics: {})')
    result = {}
    for name, options in data['topics'].items():
        if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name):
            raise ValueError(f'topics.yaml: ungültiger Themenname {name!r}')
        key = name.casefold()
        if key in result:
            raise ValueError(f'topics.yaml: doppeltes Thema {name!r}')
        if not isinstance(options, dict) or set(options) != {'sources'}:
            raise ValueError(f'{name}: genau sources erwartet')
        sources = options['sources']
        if not isinstance(sources, list) or not sources:
            raise ValueError(f'{name}: sources muss eine nichtleere Liste sein')
        clean = []
        for value in sources:
            if not isinstance(value, str) or not value or value != value.strip() or '\\' in value:
                raise ValueError(f'{name}: ungültiger Quellenpfad {value!r}')
            value = value.rstrip('/')
            if any(part in ('', '.', '..') for part in value.split('/')) or value.split('/')[0] == 'topics':
                raise ValueError(f'{name}: relativer physischer Quellenpfad erwartet: {value!r}')
            clean.append(value)
        result[key] = tuple(dict.fromkeys(clean))
    return result


def _is_topic(value):
    return isinstance(value, str) and value.startswith(TOPIC_PREFIX)


def _within(path, prefix):
    return path == prefix or path.startswith(prefix + '/')


def source_paths(config, payload):
    """Physischer Pfad/Bereich und für Webquellen der ursprüngliche URL-Pfad."""
    paths = []
    path = payload.get('path')
    if isinstance(path, str) and path and not _is_topic(path):
        paths.append(path)
        # Webseiten werden mit gehashten Dateinamen abgelegt. Die in topics.yaml
        # angegebene logische URL-Struktur bleibt unabhängig vom Crawl-Pfad.
        source = path.split('/', 1)[0]
        document_url = payload.get('document_url')
        if source in getattr(config, 'WEBSITES', {}) and not document_url:
            # Auch ältere indexierte Web-Payloads ohne document_url unterstützen.
            from web_sources import provenance
            try:
                document_url = provenance(config, path)['document_url']
            except (OSError, ValueError, KeyError):
                pass
        if source in getattr(config, 'WEBSITES', {}) and isinstance(document_url, str):
            try:
                url = urlsplit(document_url)
                if url.scheme in ('http', 'https') and url.hostname:
                    parts = [unquote(part) for part in url.path.split('/') if part]
                    if all('/' not in part and part not in ('.', '..') for part in parts):
                        paths.append('/'.join([source, *parts]))
            except ValueError:
                pass
    areas = payload.get('areas') or []
    if isinstance(areas, list):
        paths.extend(area for area in areas if isinstance(area, str) and not _is_topic(area))
    return tuple(dict.fromkeys(paths))


def match_topics(config, topics, payload):
    """Alle passenden Themen und ihre passenden Quellen; kein unscharfes Matching."""
    paths = source_paths(config, payload)
    result = {}
    for topic, sources in topics.items():
        matched = tuple(source for source in sources if any(_within(path, source) for path in paths))
        if matched:
            result[topic] = matched
    return result


def prepare_topics(config):
    """05-special: Regeln validieren und Parquet-Kandidaten je Quelle anzeigen.

    Die Parquet-Dateien bleiben unverändert. 06-index wertet die Regeln mit den
    tatsächlich indexierten Payloads erneut aus; kein veralteter Zwischenstand.
    """
    from web_sources import selected_for_index
    topics = load_topics(config)
    counts = {topic: dict.fromkeys(sources, 0) for topic, sources in topics.items()}
    from rag_core import iter_parquet_artifacts
    candidates = {relative for _, relative, _ in iter_parquet_artifacts(config)} if topics else ()
    for relative in sorted(candidates):
        if relative.parts[0] not in config.SOURCE_DIRS or not selected_for_index(config, relative):
            continue
        path = relative.as_posix().removesuffix('.parquet')
        payload = {'path': path}
        for topic, sources in match_topics(config, topics, payload).items():
            for source in sources:
                counts[topic][source] += 1
    print('Virtuelle Themenbereiche (Parquet-Kandidaten, keine Chunk-Anzahl)')
    if not topics:
        print('Keine Topics konfiguriert.')
    for topic, sources in counts.items():
        print(TOPIC_PREFIX + topic)
        for source, count in sources.items():
            warning = '' if count else ' – keine passenden Parquet-Dateien; Pfad/Import prüfen'
            print(f'  {source}: {count}{warning}')
    return counts


def sync_topics(config, *, client=None):
    """06-index: virtuellen areas-Anteil inkrementell auf Payload-Ebene abgleichen.

    Nur path, document_url und areas werden gelesen. Vektoren, Texte,
    Originalpfade, Chunk-IDs und Generationen bleiben unverändert. Entfernte
    Themen/Quellen werden ebenfalls bereinigt. Ein erneuter Lauf ist idempotent.
    Nicht gleichzeitig mit Indexierung oder Cleanup derselben Collection ausführen.
    """
    topics = load_topics(config)  # ungültige Konfiguration vor jeder Änderung abweisen
    if client is None:
        from qdrant_client import QdrantClient
        client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=120)
    collection = config.QDRANT_COLLECTION
    result = {'scanned': 0, 'updated': 0, 'invalid_areas': 0,
              'topics': dict.fromkeys(topics, 0),
              'sources': {topic: dict.fromkeys(sources, 0) for topic, sources in topics.items()}}
    offset = None
    while True:
        points, next_offset = client.scroll(
            collection_name=collection, offset=offset, limit=512,
            with_payload=['path', 'document_url', 'areas'], with_vectors=False,
        )
        changes = defaultdict(list)
        for point in points:
            result['scanned'] += 1
            payload = point.payload or {}
            current = payload.get('areas')
            if current is None:
                current = []
            if not isinstance(current, list) or not all(isinstance(value, str) for value in current):
                result['invalid_areas'] += 1
                continue  # fremde/fehlerhafte Payloads nicht überschreiben
            matched = match_topics(config, topics, payload)
            for topic, sources in matched.items():
                result['topics'][topic] += 1
                for source in sources:
                    result['sources'][topic][source] += 1
            physical = [value for value in current if not _is_topic(value)]
            desired = [*physical, *(TOPIC_PREFIX + key for key in sorted(matched))]
            if desired != current:
                changes[tuple(desired)].append(point.id)
        for areas, ids in changes.items():
            client.set_payload(collection_name=collection, payload={'areas': list(areas)},
                               points=ids, wait=True)
            result['updated'] += len(ids)
        if next_offset is None or not points:
            break
        offset = next_offset
    # Im selben Jupyter-Kernel keine veralteten Facet-Werte wiederverwenden.
    from search import clear_area_cache
    clear_area_cache()
    print(f"Topics: {result['scanned']} Punkte geprüft, {result['updated']} geändert, "
          f"{result['invalid_areas']} ungültige areas übersprungen")
    for topic, count in result['topics'].items():
        print(f'{TOPIC_PREFIX}{topic}: {count} Punkte')
        for source, hits in result['sources'][topic].items():
            print(f'  {source}: {hits}' + (' – keine Treffer' if not hits else ''))
    return result
