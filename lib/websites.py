"""Webseiten unabhängig von den Git-Checkouts inkrementell synchronisieren."""
from collections import deque
from contextlib import ExitStack
from email.message import Message
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from urllib.parse import urlsplit, parse_qs

import httpx
import yaml

from rag_core import timestamp
from web_content import absolute, extension, IMAGES, local_name
from web_gallery import extract, checked_image, HARIBU, is_browse
from web_http import Blocked, BOT, Fetcher, RateLimit
from web_sources import DOCUMENTS, website_options

TYPES = {
    'application/pdf': 'pdf', 'application/zip': 'zip', 'application/x-zip-compressed': 'zip',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
    'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
    'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx',
    'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp', 'image/gif': 'gif',
    'image/bmp': 'bmp', 'image/tiff': 'tiff',
}
IGNORE = set('js css svg ico mp3 mp4 avi webm mov wav woff woff2 ttf tar gz rar 7z exe dmg iso'.split())


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            os.chmod(temp, 0o644)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)


def schema_links(root, url):
    """Nur explizite XSD-Dateiverweise vom selben Host in die normale Queue stellen."""
    ns = '{http://www.w3.org/2001/XMLSchema}'
    tags = {ns + name for name in ('include', 'import', 'redefine', 'override')}
    base = urlsplit(url)
    links = {}
    for node in root:
        if node.tag not in tags:
            continue
        target = absolute(url, node.get('schemaLocation'))
        if not target or extension(target) != 'xsd':
            continue
        parts = urlsplit(target)
        if parts.netloc.lower() != base.netloc.lower():
            continue
        # Alte eCH-Schemas verwenden http://www.ech.ch/xmlns/... .
        if base.scheme == 'https' and parts.scheme == 'http':
            target = parts._replace(scheme='https').geturl()
        links[target] = 'schema'
    return list(links.items())


def file_type(response, data, *, links=None):
    mime = response.headers.get('content-type', '').partition(';')[0].strip().lower()
    url = str(response.url)
    ext = extension(url)
    if 'content-disposition' in response.headers:
        message = Message()
        message['Content-Disposition'] = response.headers['content-disposition']
        filename = message.get_filename()
        if filename and extension(filename) in DOCUMENTS | IMAGES:
            ext = extension(filename)
    # Manche Server liefern XML ohne Content-Type oder als einfachen Binärdownload.
    if ext in {'xsd', 'xml'} or mime in {'application/xml', 'text/xml', 'application/xsd+xml',
                                      'application/xsd', 'text/xsd', 'application/xml-schema+xml'}:
        from defusedxml import ElementTree
        root = ElementTree.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
        if root.tag == '{http://www.w3.org/2001/XMLSchema}schema':
            if links is not None:
                links.extend(schema_links(root, url))
            return 'xsd'
        if ext == 'xsd' or root.tag in ('html', '{http://www.w3.org/1999/xhtml}html'):
            raise ValueError('Unerwartetes Wurzelelement im XML-/XSD-Download')
        return 'xml'
    if mime in ('text/html', 'application/xhtml+xml') or (
            not mime and data.lstrip().startswith(b'<')):
        if ext in DOCUMENTS | IMAGES:
            raise ValueError('HTML statt der erwarteten Datei')
        return 'md'
    if mime in ('', 'application/octet-stream', 'binary/octet-stream'):
        return ext if ext in DOCUMENTS | IMAGES else None
    if mime == 'application/zip' and ext in {'docx', 'xlsx', 'pptx'}:
        return ext
    return TYPES.get(mime)


class Crawler:
    def __init__(self, name, options, folder, client, report, *, transport=None):
        self.name = name
        self.opts = website_options(name, options)
        self.seed = absolute(self.opts['url'], self.opts['url'])
        if not self.seed:
            raise ValueError('Ungültige Start-URL')
        self.http = Fetcher(client, self.opts)
        self.transport = transport
        self.completed_at = None
        self.folder = folder
        self.manifest = folder / '.crawler/manifest.json'
        self.queue = deque()
        self.urgent = deque()
        self.pending = {'files': 0, 'pages': 0}
        self.scheduled = set()
        self.visited = set()
        self.report = report
        report.update(pages=0, files=0, new=0, changed=0, unchanged=0, removed=0,
                      blocked=0, errors=0, limited=False, skipped=False)
        self.format = f"md-v1:images={self.opts['images']}"
        self.photos = {}
        self.photo_ids = set()
        self.gallery = is_browse(self.http.root) or self.http.root.hostname in HARIBU
        report.update(images=0)
        if self.opts['images'] and (self.gallery or self.opts['images_only']):
            self.format = f"gallery-v5:only={self.opts['images_only']}"

    def previous_completion(self, state):
        if 'completed_at' in state:
            return state['completed_at']
        # Vor V6 gab es keinen Abschlussstatus. Einzelabrufe und leere
        # Navigationsmanifeste gelten nicht als gespeicherter Bestand.
        seed = self.entries.get(self.seed, {})
        if seed.get('status') not in (200, 304):
            return None
        for entry in self.entries.values():
            path = Path(entry.get('path') or '')
            if (not path.parts or path.parts[0] not in {'pages', 'documents', 'images'}
                    or '..' in path.parts or entry.get('status') not in (200, 304)):
                continue
            if self.opts['images_only'] and path.parts[0] != 'images':
                continue
            if (self.folder / path).is_file():
                return state.get('updated_at') or entry.get('retrieved_at') or 'vor Version 6'
        return None

    def save(self):
        snapshot = dict(url=self.seed, entries=self.entries, updated_at=timestamp(),
                        completed_at=self.completed_at)
        atomic(self.manifest, (json.dumps(snapshot, ensure_ascii=False, indent=1) + '\n').encode())

    def enqueue(self, url, depth, kind='link'):
        if not url or url in self.scheduled or url in self.visited:
            return
        if not self.http.allowed(url, seed=url == self.seed):
            return
        if kind == 'detail':
            parsed = urlsplit(url)
            key = parse_qs(parsed.query).get('pid', [parsed.path])[0]
            if key in self.photo_ids:
                return
        suffix = extension(url)
        if suffix in IGNORE or (suffix in DOCUMENTS and suffix not in self.opts['documents']):
            return
        if (kind in ('image', 'photo') or suffix in IMAGES) and not self.opts['images']:
            return
        is_file = kind in ('image', 'photo') or suffix in DOCUMENTS | IMAGES
        if depth > self.opts['depth'] and not is_file:
            return
        counter = 'files' if is_file else 'pages'
        budget = self.opts['max_' + counter]
        if self.report[counter] >= budget or (kind not in ('photo', 'latest') and self.pending[counter] >= 4 * budget):
            self.report['limited'] = True
            return
        self.pending[counter] += 1
        if kind == 'detail':
            self.photo_ids.add(key)
        if kind in ('photo', 'latest', 'image'):
            self.urgent.appendleft((url, depth, is_file))
        elif kind == 'detail':
            self.urgent.append((url, depth, is_file))
        else:
            self.queue.append((url, depth, is_file))
        self.scheduled.add(url)

    def expand(self, entry, depth):
        links = entry.get('links', [])
        for url, kind in sorted(links, key=lambda x: x[1] not in {'latest', 'photo', 'detail', 'image'}):
            if kind == 'photo':
                self.photos[url] = entry
            self.enqueue(url, depth if kind == 'pagination' else depth + 1, kind)

    def store(self, url, response, data, depth, ext, links):
        if not data:
            raise ValueError('Leere Antwort')
        if ext != 'md' and ext not in self.opts['documents'] and not (self.opts['images'] and ext in IMAGES):
            if depth == 0:
                raise ValueError('Kein unterstützter Inhalt an der Start-URL')
            return
        path = local_name(url, ext)
        target = self.folder / path
        if not target.resolve().is_relative_to(self.folder.resolve()) or target.is_symlink():
            raise ValueError('Ungültiger Zielpfad')
        old = self.entries.get(url, {})
        if target.exists() and old.get('path') != path:
            raise ValueError(f'Fremde Zieldatei {target}')
        entry = dict(url=url, path=path, status=200, last_checked=timestamp(), retrieved_at=timestamp(),
                     content_type=response.headers.get('content-type'), etag=response.headers.get('etag'),
                     last_modified=response.headers.get('last-modified'), format=self.format)
        if ext == 'md':
            text, info, links = extract(data, url, self.opts, response.charset_encoding)
            if not text and not links:
                raise ValueError('Kein lesbarer HTML-Inhalt')
            entry.update(info, links=links)
            if self.opts['images_only'] or (self.gallery and self.opts['images'] and not text):
                entry.pop('path')
                entry['navigation'] = True
                self.entries[url] = entry
                self.expand(entry, depth)
                return
            body = (text + '\n').encode()
            header = dict(source=self.name, source_type='website', url=url, **info, retrieved_at=entry['retrieved_at'])
            data = ('---\n' + yaml.safe_dump(header, sort_keys=False, allow_unicode=True) + '---\n\n').encode() + body
            content = body
        else:
            if ext in IMAGES and (url in self.photos or self.opts['images_only']):
                entry['width'], entry['height'] = checked_image(data)
                page = self.photos.get(url, {})
                if page:
                    entry.update(photo_page=page['url'], image_caption=page.get('title',''),
                                 author=page.get('author',''), license_url=page.get('license_url',''))
            if ext == 'xsd':
                entry['links'] = links
            if ext == 'pdf' and b'%PDF-' not in data[:1024]:
                raise ValueError('PDF-Signatur fehlt')
            if ext in {'zip', 'docx', 'xlsx', 'pptx'} and not data.startswith(b'PK'):
                raise ValueError('ZIP-/Office-Signatur fehlt')
            content = data
        entry['sha256'] = hashlib.sha256(content).hexdigest()
        unchanged = (target.is_file() and old.get('sha256') == entry['sha256']
                     and all(old.get(k) == entry.get(k) for k in ('title', 'language', 'path')))
        if unchanged:
            entry['retrieved_at'] = old['retrieved_at']
            self.report['unchanged'] += 1
        else:
            atomic(target, data)
            self.report['changed' if old.get('path') else 'new'] += 1
        self.entries[url] = entry
        self.expand(entry, depth)

    def visit(self, url, depth, is_file):
        counter = 'files' if is_file else 'pages'
        old = self.entries.get(url, {})
        previous = None
        if old.get('format') == self.format and (old.get('navigation') or
                (old.get('path') and (self.folder / old['path']).is_file())):
            previous = old
        response, data = self.http.get(url, previous=previous, seed=url == self.seed)
        final = str(response.url)
        if final in self.visited:
            return
        self.visited.update([url, final])
        if url in self.photos:
            self.photos[final] = self.photos[url]
        old = self.entries.get(final, {})
        if response.status_code == 304 and previous:
            old.update(status=304, last_checked=timestamp())
            if not old.get('navigation'):
                self.report['unchanged'] += 1
            self.expand(old, depth)
        elif response.status_code in (404, 410):
            if url in self.photos:
                raise ValueError(f'Foto fehlt (HTTP {response.status_code})')
            self.entries[final] = {**old, 'status': response.status_code, 'last_checked': timestamp()}
            self.report['removed'] += 1
            if url == self.start:
                raise ValueError(f'Startseite fehlt (HTTP {response.status_code})')
        else:
            response.raise_for_status()
            if response.status_code != 200:
                raise ValueError(f'Unerwarteter Status {response.status_code}')
            links = []
            typ = file_type(response, data, links=links)
            if url in self.photos and typ not in IMAGES:
                raise ValueError('Die Foto-URL lieferte kein Bild')
            if typ in DOCUMENTS | IMAGES:
                counter = 'files'
            elif typ == 'md':
                counter = 'pages'
            if self.report[counter] >= self.opts['max_' + counter]:
                self.report['limited'] = True
                return
            self.store(final, response, data, depth, typ, links)
        if counter == 'files' and self.entries.get(final, {}).get('path', '').startswith('images/'):
            self.report['images'] += 1
        self.report[counter] += 1

    def run(self, start_url=None):
        # Ein gezielter Lauf teilt das Manifest mit dem normalen Crawl.
        start = self.seed if start_url is None else absolute(self.seed, start_url)
        if not start or not self.http.allowed(start, seed=start == self.seed):
            raise ValueError('Startseite ausserhalb der konfigurierten Webseite oder Pfadfilter')
        self.start = start
        if self.folder.is_symlink() or (self.folder / '.crawler').is_symlink() or self.manifest.is_symlink():
            raise ValueError('Zielverzeichnis oder Manifest ist ein Symlink')
        if (self.folder / '.git').exists() or (self.folder.is_dir() and not self.manifest.exists()
                and any(p.name != '.crawler' for p in self.folder.iterdir())):
            raise ValueError(f'{self.folder}: bestehendes Verzeichnis ohne passendes Web-Manifest')
        self.manifest.parent.mkdir(parents=True, exist_ok=True)
        with (self.manifest.parent / 'lock').open('a') as lock, ExitStack() as stack:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.entries = {}
            if self.manifest.exists():
                state = json.loads(self.manifest.read_text(encoding='utf-8'))
                if state['url'] != self.seed:
                    raise ValueError(f'{self.name}: Start-URL geändert, eigenen Quellnamen wählen')
                self.entries = state['entries']
                self.completed_at = self.previous_completion(state)
                if self.opts['only_once'] and self.completed_at:
                    self.report.update(skipped=True, reason='only_once', completed_at=self.completed_at)
                    return self.report
            # Beim Überspringen weder Netzwerk noch HTTP-Client initialisieren.
            if self.http.client is None:
                self.http.client = stack.enter_context(httpx.Client(
                    headers={'User-Agent': BOT + '/1.0'}, timeout=30, transport=self.transport))
            self.enqueue(self.start, 0)
            if not self.queue:
                raise ValueError('Startseite ausgeschlossen')
            if start_url is None:
                self.completed_at = None
            try:
                steps = 0
                while self.queue or self.urgent:
                    if self.opts['images_only'] and self.report['files'] >= self.opts['max_files']:
                        self.report['limited'] = True
                        break
                    url, depth, is_file = (self.urgent or self.queue).popleft()
                    if (self.report['files'] >= self.opts['max_files'] and self.gallery and
                            self.opts['images'] and urlsplit(url).path.startswith('/coppermine/')):
                        self.report['limited'] = True
                        continue
                    counter = 'files' if is_file else 'pages'
                    self.pending[counter] -= 1
                    if self.report[counter] >= self.opts['max_' + counter]:
                        self.report['limited'] = True
                        continue
                    if url in self.visited:
                        continue
                    try:
                        self.visit(url, depth, is_file)
                    except RateLimit:
                        raise
                    except Blocked as exc:
                        self.report['blocked'] += 1
                        if url == self.start:
                            raise ValueError(f'Startseite ausgeschlossen ({exc})') from exc
                    except Exception as exc:
                        if url == self.start:
                            raise
                        if url in self.photos:
                            page = self.photos[url]
                            alternative = next((link for link in page.get('alternatives', [])
                                                if link not in self.scheduled and self.http.allowed(link)), None)
                            if alternative:
                                self.photos[alternative] = page
                                self.enqueue(alternative, depth, 'photo')
                                continue
                        self.report['errors'] += 1
                        print(f'{self.name} · {url} · {exc}', flush=True)
                    if (start_url is None and steps == 0 and self.opts['sitemap'] and self.opts['depth'] > 0
                            and self.report['pages'] < self.opts['max_pages']):
                        for target in self.http.sitemap():
                            self.enqueue(target, 1)
                    steps += 1
                    if steps % 50 == 0:
                        self.save()
                        print(f'[{timestamp()}]', self.name, self.report, flush=True)
                # Ein regulär erreichtes Seiten-/Dateilimit gehört zum Auftrag.
                # Ein gezielter Abruf darf den ersten Gesamtlauf nicht ersetzen.
                written = sum(self.report[key] for key in ('new', 'changed', 'unchanged'))
                if start_url is None and written and not self.report['errors']:
                    self.completed_at = timestamp()
                    self.report['completed_at'] = self.completed_at
            finally:
                self.save()
        return self.report


def sync_website(name, options, root, *, report=None, transport=None, start_url=None):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or name in {'out', 'project'}:
        raise ValueError(f'Ungültiger Quellenname {name!r}')
    return Crawler(name, options, Path(root) / name, None,
                   report if report is not None else {}, transport=transport).run(start_url)


def sync_websites(config, *, report=None):
    if report is None:
        report = {}
    failed = []
    for name, options in config.WEBSITES.items():
        report[name] = {}
        print(f'[{timestamp()}] {name} · {options["url"]}', flush=True)
        try:
            sync_website(name, options, config.KB_ROOT, report=report[name])
        except Exception as exc:
            report[name]['error'] = str(exc)
            failed.append(name)
            print(f'{name} · {exc}', flush=True)
        if report[name].get('skipped'):
            print(f'[{timestamp()}]', name, '· Übersprungen (only_once) · Stand', report[name]['completed_at'], flush=True)
        else:
            print(f'[{timestamp()}]', name, report[name], flush=True)
    if failed:
        raise RuntimeError(f'Web-Synchronisation abgebrochen für {failed}')
    return report
