"""Portable KB paths -> same-origin Open WebUI URLs, at response time only."""
from urllib.parse import quote

URL_PREFIX = '/kb-files'
JPEG_SUFFIXES = ('.jpg', '.jpeg')
PAYLOAD_PATHS = (
    ('path', 'source_url'), ('image_path', 'image_url'),
    ('thumbnail_path', 'thumbnail_url'), ('caption_path', 'caption_url'),
)


def path_parts(path):
    if not isinstance(path, str) or '\\' in path:
        return None
    parts = path.split('/')
    if any(not part or part.startswith('.') or any(ord(c) < 32 or ord(c) == 127 for c in part)
           for part in parts):
        return None
    return parts


def output_allowed(parts):
    # Only generated images and previews, not caches or other pipeline data.
    return len(parts) >= 2 and parts[0] == 'images' and 'vision_cache' not in parts


def file_url(path, source_page=None):
    parts = path_parts(path)
    if not parts:
        return None
    if parts[0] == 'out':
        parts = parts[1:]
        if not output_allowed(parts):
            return None
        root = 'kb-output'
    else:
        root = 'kb'
    url = URL_PREFIX + '/' + root + '/' + quote('/'.join(parts), safe='/')
    if source_page and parts[-1].lower().endswith('.pdf'):
        try:
            page = int(source_page)
            if page > 0:
                url += '#page=' + str(page)
        except (TypeError, ValueError, OverflowError):
            pass
    return url


def file_links(payload):
    links = {}
    for path_key, url_key in PAYLOAD_PATHS:
        if value := file_url(payload.get(path_key), payload.get('source_page') if path_key == 'path' else None):
            links[url_key] = value
    # Manche ältere Bildtreffer haben nur den Quellpfad.
    if links.get('source_url', '').lower().endswith(JPEG_SUFFIXES):
        links.setdefault('image_url', links['source_url'])
    if original := links.get('image_url'):
        if original.lower().endswith(JPEG_SUFFIXES):
            # Den langen SHA-256-Dateinamen muss das Modell nicht wiedergeben.
            links['thumbnail_url'] = original + '?thumbnail=1'
        thumb = links.get('thumbnail_url', original)
        links['image_markdown'] = f'[![Bild]({thumb})]({original})'
    return links
