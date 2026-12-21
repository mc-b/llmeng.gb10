"""Fotogalerien als Linkquellen. Nur publizierte Bild-URLs verwenden."""
from io import BytesIO
import re
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup
from PIL import Image

from web_content import absolute, page_content

BAHN = {'bahnbilder.ch', 'www.bahnbilder.ch'}
HARIBU = {'haribu.ch', 'www.haribu.ch'}


def is_browse(seed):
    return seed.hostname in BAHN and seed.path.startswith('/browse/')


def gallery_url(seed, target):
    """Nur Galerien unter dem Einstieg und die zugehörigen Detail- und Bildpfade."""
    start = seed.path.rstrip('/')
    path = target.path.rstrip('/')
    return (target.netloc == seed.netloc and
            (path == start or path.startswith(start + '/') or
             re.fullmatch(r'/[0-9]+', path) or
             re.fullmatch(r'/photos/[\w-]+/[0-9]+\.(?:jpe?g|webp|png)', path, re.I)))


def checked_image(data):
    with Image.open(BytesIO(data)) as im:
        size = im.size
        fmt = im.format
        im.verify()
    if fmt not in {'JPEG', 'PNG', 'WEBP', 'GIF', 'BMP', 'TIFF'} or min(size) < 80:
        raise ValueError(f'Unerwartetes Galeriebild {fmt} {size}')
    return size


def photo_page(soup, url, tag, photo_id=None):
    if tag is None:
        raise ValueError('Hauptfoto fehlt auf der Detailseite')
    caption = ' '.join((tag.get('title') or tag.get('alt') or '').split())
    info = dict(title=caption, photo_page=url)
    for name, selector, attr in [('author', 'meta[name=author]', 'content'),
                                 ('license_url', '#license-content a[href]', 'href')]:
        node = soup.select_one(selector)
        if node:
            info[name] = node.get(attr, '')
    candidates = [(0, tag.get('data-src') or tag.get('src'))]
    for item in tag.get('srcset', '').split(','):
        m = re.fullmatch(r'\s*(\S+)\s+(\d+)w\s*', item)
        if m:
            candidates.append((int(m[2]), m[1]))
    pictures = []
    for _, rel in sorted(candidates, key=lambda item: -item[0]):
        link = absolute(url, rel)
        if not link or urlsplit(link).netloc != urlsplit(url).netloc:
            continue
        path = urlsplit(link).path
        if photo_id and not re.fullmatch(r'/photos/[\w-]+/'+photo_id+r'\.(?:jpe?g|png|webp)',path,re.I):
            continue
        if '/thumb_' not in path and link not in pictures:
            pictures.append(link)
    if not pictures:
        raise ValueError('Keine passende Bild-URL auf der Detailseite')
    info['alternatives'] = pictures[1:]
    return '', info, [(pictures[0], 'photo')]


def bahnbilder(soup, url, seed):
    page = urlsplit(url)
    if re.fullmatch(r'/\d+', page.path):
        return photo_page(soup, url, soup.select_one('img#mainphoto'), page.path[1:])
    links = {}
    for anchor in soup.select('.fleximages a[href]'):
        img = anchor.select_one('img[src]')
        href = absolute(url, anchor['href'])
        if not img or not href or urlsplit(href).netloc != seed.netloc:
            continue
        target = urlsplit(href)
        if not re.fullmatch(r'/\d+', target.path):
            continue
        # Der Galerieeintrag muss zur verlinkten Aufnahme gehören.
        if not urlsplit(img['src']).path.rsplit('/', 1)[-1].startswith(target.path[1:] + '.'):
            continue
        operator = parse_qs(target.query).get('operator')
        start = seed.path.strip('/').split('/')
        if operator and len(start) >= 3 and start[2] not in operator:
            continue
        links[href] = 'detail'
    for anchor in soup.select('.pagechooser a[href]'):
        href = absolute(url, anchor['href'])
        if not href:
            continue
        target = urlsplit(href)
        if (target.path == page.path and target.netloc == seed.netloc and
                re.fullmatch(r'page=[1-9]\d*', target.query)):
            links[href] = 'pagination'
    # Eine reine Verzeichnisübersicht ohne Fotokarten kann Untergalerien enthalten.
    if 'detail' not in links.values():
        for anchor in soup.select('a[href]'):
            href = absolute(url, anchor['href'])
            if href and urlsplit(href).path.startswith(page.path.rstrip('/') + '/'):
                links[href] = 'link'
    return '', {}, list(links.items())


def haribu(soup, url):
    page = urlsplit(url)
    if page.path.endswith('/displayimage.php'):
        return photo_page(soup, url, soup.select_one('.display_media img.image, .display_media img[src]'))
    links = {}
    for anchor in soup.select('a[href]'):
        href = absolute(url, anchor['href'])
        if not href or urlsplit(href).netloc != page.netloc:
            continue
        target = urlsplit(href)
        query = parse_qs(target.query)
        if (target.path.endswith('/displayimage.php') and 'pid' in query and
                'slideshow' not in query and anchor.select_one('img')):
            links[href] = 'detail'
        elif target.path.endswith('/thumbnails.php'):
            album = query.get('album', [''])[0]
            if not (album.isdigit() or album == 'lastup'):
                continue
            if page.path.endswith('/thumbnails.php'):
                if album == parse_qs(page.query).get('album', [''])[0] and 'page' in query:
                    links[href] = 'pagination'
            else:
                links[href] = 'link'
        elif target.path.endswith('/index.php') and 'cat' in query and page.path.endswith('/index.php'):
            links[href] = 'link'
    return '', {}, list(links.items())


def extract(data, url, opts, encoding):
    page, seed = urlsplit(url), urlsplit(opts['url'])
    if opts['images'] and is_browse(seed):
        return bahnbilder(BeautifulSoup(data, 'lxml', from_encoding=encoding), url, seed)
    if opts['images'] and page.hostname in HARIBU:
        if page.path.startswith('/coppermine/'):
            return haribu(BeautifulSoup(data, 'lxml', from_encoding=encoding), url)
        # Die übrigen Haribu-Seiten samt Dokumenten behalten, die Bilder kommen aus dem Archiv.
        text, info, links = page_content(data, url, False, encoding)
        selected = []
        for href, kind in links:
            target = urlsplit(href)
            if target.path.startswith('/coppermine/'):
                if not target.path.endswith(('/index.php','/thumbnails.php','/displayimage.php')):
                    continue
                if 'album=lastup' in target.query:
                    kind = 'latest'
            selected.append((href,kind))
        return text, info, selected
    return page_content(data, url, opts['images'], encoding)
