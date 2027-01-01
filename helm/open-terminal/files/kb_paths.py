"""Zugriff auf die in Open Terminal eingebundenen KB-Dateien."""
import argparse
import json
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

KB_ROOT = Path('/kb-files/kb')
IMAGES_ROOT = Path('/kb-files/kb-output/images')


def resolve_kb_url(url, *, check_readable=True):
    """Liefert Original-URL, lokalen Pfad und optional die PDF-Seitenzahl."""
    if not isinstance(url, str) or not url or url != url.strip():
        raise ValueError('Eine KB-URL wird benötigt')
    parts = urlsplit(url)
    if parts.scheme not in ('', 'http', 'https') or (parts.netloc and not parts.scheme):
        raise ValueError('Ungültige KB-URL')
    if parts.scheme and not parts.netloc:
        raise ValueError('Ungültige KB-URL')
    decoded = unquote(parts.path, errors='strict')
    roots = (('/kb-files/kb-output/images/', IMAGES_ROOT), ('/kb-files/kb/', KB_ROOT))
    for prefix, root in roots:
        if decoded.startswith(prefix):
            relative = decoded[len(prefix):]
            break
    else:
        raise ValueError('URL verweist nicht auf einen unterstützten KB-Mount')
    segments = relative.split('/')
    if any(not part or part in ('.', '..') or '\\' in part or
           any(ord(c) < 32 or ord(c) == 127 for c in part) for part in segments):
        raise ValueError('Ungültiger KB-Dateipfad')
    path = root.joinpath(*segments)
    page = None
    if path.suffix.lower() == '.pdf':
        values = parse_qs(parts.fragment).get('page', [])
        if values and values[0].isdigit() and int(values[0]) > 0:
            page = int(values[0])
    if check_readable:
        if not path.is_file():
            raise FileNotFoundError(f'Datei fehlt oder ist keine reguläre Datei: {path}')
        try:
            with path.open('rb'):
                pass
        except OSError as exc:
            raise OSError(f'Datei ist nicht lesbar: {path}: {exc}') from exc
    return {'url': url, 'path': str(path), 'page': page}


def main():
    parser = argparse.ArgumentParser(description='KB-URL als lesbaren Terminal-Pfad ausgeben')
    parser.add_argument('url', help='source_url oder image_url aus der KB')
    args = parser.parse_args()
    try:
        print(json.dumps(resolve_kb_url(args.url), ensure_ascii=False))
    except (ValueError, OSError, UnicodeError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
