"""Web-Konfiguration und Herkunftsdaten ohne HTTP- oder Parser-Abhängigkeiten."""
from functools import lru_cache
import json
import math
from pathlib import Path
from urllib.parse import urlsplit

DEFAULTS = dict(depth=3, include=['/**'], exclude=[], images=False, images_only=False, external=False,
                only_once=False, delay=1, max_pages=1000, max_files=1000, sitemap=True,
                documents=['pdf', 'docx', 'pptx', 'xlsx'], render=False)
DOCUMENTS = {'pdf', 'docx', 'xlsx', 'pptx', 'zip', 'xsd', 'xml'}


def website_options(name, item):
    if not isinstance(item, dict) or not isinstance(item.get('url'), str):
        raise ValueError(f'{name}: url fehlt')
    extra = set(item) - set(DEFAULTS) - {'url'}
    if extra:
        raise ValueError(f'{name}: unbekannte Optionen {extra}')
    result = {**DEFAULTS, **item}
    url = urlsplit(item['url'])
    if (url.scheme not in ('http', 'https') or not url.hostname or url.username is not None
            or url.fragment or url.port == 0 or any(c.isspace() for c in item['url']) or '\\' in item['url']):
        raise ValueError(f'{name}: vollständige HTTP(S)-URL ohne Zugangsdaten oder Fragment erwartet')
    for key in ('depth', 'max_pages', 'max_files'):
        if type(result[key]) is not int or result[key] < int(key == 'max_pages'):
            raise ValueError(f'{name}: ungültiger Wert für {key}')
    delay = result['delay']
    if type(delay) not in (int, float) or not math.isfinite(delay) or delay < 0:
        raise ValueError(f'{name}: delay muss mindestens 0 sein')
    for key in ('only_once', 'images', 'images_only', 'external', 'sitemap', 'render'):
        if type(result[key]) is not bool:
            raise ValueError(f'{name}: {key} muss true oder false sein')
    if result['images_only']:
        result.update(images=True, documents=[], sitemap=False)
    if result['render']:
        raise ValueError(f'{name}: JavaScript-Rendering ist noch nicht verfügbar')
    for key in ('include', 'exclude', 'documents'):
        values = result[key]
        if not isinstance(values, list) or not all(isinstance(x, str) and x for x in values):
            raise ValueError(f'{name}: {key} muss eine Liste von Zeichenketten sein')
        if key != 'documents' and any(not x.startswith('/') for x in values):
            raise ValueError(f'{name}: {key} benötigt Pfade ab /')
    result['documents'] = [ext.lower().lstrip('.') for ext in result['documents']]
    if not set(result['documents']) <= DOCUMENTS:
        raise ValueError(f'{name}: unterstützte Dokumenttypen {sorted(DOCUMENTS)}')
    return result


@lru_cache(maxsize=16)
def _lookup(path, mtime, inode):
    manifest = json.loads(path.read_text(encoding='utf-8'))
    # Die Linklisten können pro Seite Hunderte von Zielen enthalten.
    return {entry['path']: (url, entry['sha256'], entry.get('etag'), entry['retrieved_at'],
                            {key:entry[key] for key in ('photo_page','image_caption','author','license_url') if key in entry})
            for url, entry in manifest['entries'].items() if entry.get('path')}


def provenance(config, relative):
    relative = Path(relative)
    name = relative.parts[0]
    if name not in getattr(config, 'WEBSITES', {}):
        return {}
    manifest = Path(config.KB_ROOT) / name / '.crawler/manifest.json'
    stat = manifest.stat()
    local = relative.relative_to(name).as_posix()
    url, digest, etag, retrieved, photo = _lookup(manifest, stat.st_mtime_ns, stat.st_ino)[local]
    return dict(source=name, source_type='website', source_url=config.WEBSITES[name]['url'],
                document_url=url, relative_path=local, content_hash=digest,
                source_version=etag or digest, retrieved_at=retrieved, **photo)


def with_provenance(table, config, source):
    """Nur Web-Tabellen ergänzen. Die Bildpipeline hat bereits ein Feld source_type."""
    import pyarrow as pa
    fields = provenance(config, source.relative_to(config.KB_ROOT))
    for key, value in fields.items():
        if key == 'source_type' and key in table.column_names:
            table = table.rename_columns(['media_source_type' if k == key else k for k in table.column_names])
        table = table.append_column(key, pa.array([value] * len(table), type=pa.string()))
    return table


def web_files(config, name, extensions):
    folder = Path(config.KB_ROOT) / name
    manifest = folder / '.crawler/manifest.json'
    stat = manifest.stat()
    items = _lookup(manifest, stat.st_mtime_ns, stat.st_ino)
    for path in sorted(items):
        if not selected_web_file(config.WEBSITES[name], path, items[path]):
            continue
        relative = Path(path)
        if (not relative.parts or relative.parts[0] not in {'pages', 'images', 'documents'}
                or '..' in relative.parts or relative.suffix.lower() not in extensions):
            continue
        target = folder / relative
        if target.is_file() and target.resolve().is_relative_to(folder.resolve()):
            yield target


def selected_web_file(options, path, item):
    """Alte HTML-Seiten und Navigationsbilder aus früheren Galerieläufen auslassen."""
    url, _, _, _, photo = item
    parsed = urlsplit(url)
    if parsed.hostname in {'haribu.ch','www.haribu.ch'} and options.get('images'):
        if parsed.path.startswith('/coppermine/') and not photo:
            return False
        if path.startswith('images/') and not photo:
            return False
    if options.get('images_only'):
        if not path.startswith('images/'):
            return False
        if parsed.hostname in {'bahnbilder.ch','www.bahnbilder.ch'}:
            return bool(photo)
    return True

def selected_for_index(config, relative):
    """Auch beim Neuaufbau aus älteren Parquet-Dateien den aktuellen Webfilter anwenden."""
    name = relative.parts[0]
    opts = getattr(config, 'WEBSITES', {}).get(name)
    if not opts or not (opts.get('images_only') or
            (opts.get('images') and urlsplit(opts['url']).hostname in {'haribu.ch', 'www.haribu.ch'})):
        return True
    manifest = Path(config.KB_ROOT) / name / '.crawler/manifest.json'
    if not manifest.is_file():
        return False
    stat = manifest.stat()
    path = relative.relative_to(name).as_posix().removesuffix('.parquet')
    item = _lookup(manifest, stat.st_mtime_ns, stat.st_ino).get(path)
    return bool(item and selected_web_file(opts, path, item))
