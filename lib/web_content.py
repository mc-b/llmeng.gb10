"""HTML in Markdown überführen und Ziele für den nächsten Abruf bestimmen."""
import hashlib
from pathlib import PurePosixPath
import re
from urllib.parse import unquote, urljoin, urlsplit

import httpx
from bs4 import BeautifulSoup
from markdownify import MarkdownConverter

IMAGES = {'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tiff', 'tif'}
DECORATION = re.compile(r'(^|[\W_])(logo|icon|sprite|tracking|spacer|pixel|favicon|avatar|banner|emoji|button|flag)([\W_]|$)', re.I)


def absolute(base, link):
    if not link or not isinstance(link, str) or link.strip().startswith('#'):
        return None
    try:
        url = urljoin(base, link.strip()).partition('#')[0]
        parts = urlsplit(url)
        if (parts.scheme not in ('http', 'https') or not parts.hostname or parts.username is not None
                or '\\' in url or len(url) > 4096 or parts.port == 0):
            return None
        normalized = httpx.URL(url)
        return str(normalized if parts.path else normalized.copy_with(path='/'))
    except (ValueError, httpx.InvalidURL, UnicodeError):
        return None


def extension(url):
    return PurePosixPath(unquote(urlsplit(url).path)).suffix.lower().lstrip('.')


def local_name(url, ext):
    """URL-Hash trennt gleichnamige Downloads, Query-Parameter und Pfadvarianten."""
    path = urlsplit(url).path
    parts = [re.sub(r'[^a-zA-Z0-9_-]+', '-', unquote(x)).strip('-')[:42] or 'page'
             for x in path.split('/') if x]
    leaf = 'index' if path.endswith('/') or not parts else parts.pop()
    if ext != 'md':
        leaf = leaf.removesuffix('-' + ext)
    key = hashlib.sha256(url.encode()).hexdigest()[:16]
    folder = ['pages', *parts[:6]] if ext == 'md' else ['images' if ext in IMAGES else 'documents']
    return '/'.join([*folder, f'{leaf}-{key}.{ext}'])


def useful_image(tag, url):
    if not url or tag.get('role') == 'presentation' or tag.get('aria-hidden') == 'true':
        return False
    for attr in ('width', 'height'):
        size = re.fullmatch(r'(\d+)(?:px)?', str(tag.get(attr, '')))
        if size and int(size[1]) < 80:
            return False
    return not DECORATION.search(' '.join([unquote(urlsplit(url).path), tag.get('id', ''), *tag.get('class', [])]))


def page_content(data, url, images, encoding=None):
    soup = BeautifulSoup(data, 'lxml', from_encoding=encoding)
    base_tag = soup.select_one('base[href]')
    base = (absolute(url, base_tag['href']) if base_tag else None) or url
    title = soup.title or soup.find('h1')
    info = {'title': title.get_text(' ', strip=True) if title else '',
            'language': (soup.html or {}).get('lang', '')}
    # Auch Navigation und ältere Frames erschliessen, bevor die Navigation entfällt.
    links = {}
    for tag in soup.select('a[href],area[href],frame[src],iframe[src]'):
        attr = 'href' if tag.has_attr('href') else 'src'
        target = absolute(base, tag[attr])
        if target:
            tag[attr] = target
            if extension(target) not in IMAGES:
                links[target] = 'link'
        elif not tag[attr].startswith('#'):
            del tag[attr]
    # Ein fehlerhaft geschlossenes <header> kann sogar <main> enthalten.
    root = soup.select_one('main,[role=main]') or soup.select_one('#content') or soup.body or soup
    for node in root.select('script,style,noscript,nav,footer,aside,form,svg,iframe,'
                            '[hidden],[role=navigation],[role=banner],[role=contentinfo],'
                            '.breadcrumb,.advertisement,.ads,.sidebar,.menu,.navbar,.footer,'
                            '#cookie-banner,.cookie-banner,#onetrust-banner-sdk,#cookie-notice,'
                            '.cookie-consent,.eu-cookie-compliance-banner,body > header'):
        node.decompose()
    for img in root.select('img'):
        target = absolute(base, img.get('data-src') or img.get('data-original') or img.get('src'))
        if not images or not useful_image(img, target):
            img.decompose()
            continue
        parent = img.find_parent('a', href=True)
        if parent and extension(parent['href']) in IMAGES:
            target = parent['href']
        img['src'] = target
        links[target] = 'image'
    if images:
        for tag in root.select('a[href]'):
            if extension(tag['href']) in IMAGES and useful_image(tag, tag['href']):
                links[tag['href']] = 'image'
    text = MarkdownConverter(heading_style='ATX', bullets='-', table_infer_header=True,
                             escape_underscores=False).convert_soup(root).strip()
    if info['title'] and not root.find('h1'):
        text = ('# ' + info['title'] + '\n\n' + text).strip()
    return text, info, list(links.items())
