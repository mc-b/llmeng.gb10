"""Begrenzte HTTP-Abrufe für KB-Webseiten."""
from collections import deque
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from fnmatch import fnmatchcase
import gzip
import io
import ipaddress
import socket
import time
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser

from lxml import etree

from web_content import absolute

BOT = 'KBWebSync'
MAX_FILE = 64 * 1024 * 1024
MAX_XML = 8 * 1024 * 1024


class Blocked(Exception):
    pass


class RateLimit(Exception):
    pass


def matches(path, patterns):
    return any(fnmatchcase(path, p) or (p.endswith('/**') and path == p[:-3]) for p in patterns)


def retry_delay(value):
    if value and value.isdigit():
        return int(value)
    try:
        return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return 5


class Fetcher:
    def __init__(self, client, options):
        self.client, self.options = client, options
        self.root = urlsplit(options['url'])
        self.rules = {}
        self.next_request = 0

    def allowed(self, url, *, control=False, seed=False):
        parsed = urlsplit(url)
        if parsed.netloc.lower() != self.root.netloc.lower() and not self.options['external']:
            return False
        if parsed.scheme not in {'http', 'https'} or (self.root.scheme == 'https' and parsed.scheme == 'http'):
            return False
        if not control and self.options.get('images_only'):
            from web_gallery import is_browse, gallery_url
            if is_browse(self.root) and not gallery_url(self.root, parsed):
                return False
        path = unquote(parsed.path or '/')
        return control or (not matches(path, self.options['exclude']) and
                           (seed or matches(path, self.options['include'])))

    def _request(self, url, headers, limit):
        parsed = urlsplit(url)
        if parsed.netloc.lower() != self.root.netloc.lower():
            addresses = socket.getaddrinfo(parsed.hostname, parsed.port or 443, type=socket.SOCK_STREAM)
            if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
                raise Blocked('Externe Adresse ist nicht öffentlich')
        origin = urljoin(url, '/')
        rules = self.rules.get(origin)
        delay = max(self.options['delay'], (rules.crawl_delay(BOT) if rules else 0) or 0)
        for attempt in range(2):
            time.sleep(max(0, self.next_request - time.monotonic()))
            self.next_request = time.monotonic() + delay
            with self.client.stream('GET', url, headers=headers, follow_redirects=False) as response:
                if response.status_code == 429:
                    pause = retry_delay(response.headers.get('retry-after'))
                    if attempt or pause > 60:
                        raise RateLimit(f'HTTP 429 bei {url}, frühestens in {pause:.0f} s erneut starten')
                    self.next_request = max(self.next_request, time.monotonic() + pause)
                    continue
                body = bytearray()
                if response.status_code == 200:
                    if int(response.headers.get('content-length', '0')) > limit:
                        raise ValueError(f'Datei grösser als {limit} Bytes')
                    for chunk in response.iter_bytes(chunk_size=65536):
                        if len(body) + len(chunk) > limit:
                            raise ValueError(f'Datei grösser als {limit} Bytes')
                        body.extend(chunk)
                return response, bytes(body)

    def robots(self, url):
        origin = urljoin(url, '/')
        if origin not in self.rules:
            robots = urljoin(origin, 'robots.txt')
            rules = RobotFileParser(robots)
            response, body = self.get(robots, kind='robots')
            if response.status_code in (404, 410):
                rules.allow_all = True
            elif response.status_code in (401, 403):
                rules.disallow_all = True
            else:
                response.raise_for_status()
                rules.parse(body.decode('utf-8-sig', errors='replace').splitlines())
            self.rules[origin] = rules
        return self.rules[origin]

    def get(self, url, *, kind='content', previous=None, seed=False):
        for _ in range(8):
            if not self.allowed(url, control=kind != 'content', seed=seed):
                raise Blocked('Ausserhalb des konfigurierten Bereichs')
            if kind != 'robots' and not self.robots(url).can_fetch(BOT, url):
                raise Blocked('robots.txt')
            headers = {}
            if previous and previous.get('url') == url:
                if previous.get('etag'):
                    headers['If-None-Match'] = previous['etag']
                if previous.get('last_modified'):
                    headers['If-Modified-Since'] = previous['last_modified']
            response, data = self._request(url, headers, MAX_FILE if kind == 'content' else MAX_XML)
            if response.status_code not in (301, 302, 303, 307, 308):
                return response, data
            url = absolute(url, response.headers.get('location'))
            if not url:
                raise ValueError('Ungültige HTTP-Weiterleitung')
        raise ValueError('Zu viele HTTP-Weiterleitungen')

    def sitemap(self):
        root = self.options['url']
        pending = deque(self.robots(root).site_maps() or [urljoin(root, '/sitemap.xml')])
        seen = set()
        while pending and len(seen) < 20:
            url = absolute(root, pending.popleft())
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                response, data = self.get(url, kind='sitemap')
                if response.status_code in (404, 410):
                    continue
                response.raise_for_status()
                if data.startswith(b'\x1f\x8b'):
                    with gzip.GzipFile(fileobj=io.BytesIO(data)) as stream:
                        data = stream.read(MAX_XML + 1)
                    if len(data) > MAX_XML:
                        raise ValueError('Sitemap zu gross')
                doc = etree.fromstring(data, etree.XMLParser(no_network=True, resolve_entities=False))
                for el in doc.findall('{*}sitemap/{*}loc'):
                    if el.text:
                        pending.append(el.text.strip())
                for el in doc.findall('{*}url/{*}loc'):
                    if el.text:
                        yield absolute(url, el.text.strip())
            except RateLimit:
                raise
            except Exception as exc:
                print(f'Sitemap {url} übersprungen ({exc})', flush=True)
