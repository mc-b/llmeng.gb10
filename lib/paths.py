"""Dateipfade für Quellen und erzeugte Daten."""
from pathlib import Path, PurePosixPath
from urllib.parse import quote

def logical_path(config, path):
    path = Path(path)
    if path.is_relative_to(config.OUTPUT_ROOT):
        return 'out/' + path.relative_to(config.OUTPUT_ROOT).as_posix()
    return path.relative_to(config.KB_ROOT).as_posix()

def resolve_path(config, value):
    path = PurePosixPath(value)
    if not path.parts or path.is_absolute() or '..' in path.parts:
        raise ValueError(f'Ungültiger relativer Pfad: {value}')
    if path.parts[0] == 'out':
        return Path(config.OUTPUT_ROOT).joinpath(*path.parts[1:])
    return Path(config.KB_ROOT).joinpath(*path.parts)

def file_url(config, value, source_page=None):
    path = PurePosixPath(value)
    resolve_path(config, value)
    if path.parts[0] == 'out':
        relative = Path('kb-output').joinpath(*path.parts[1:])
    else:
        relative = Path('kb').joinpath(*path.parts)
    url = '/files/' + quote(relative.as_posix(), safe='/')
    if source_page and path.suffix.lower() == '.pdf':
        url += '#page=' + str(int(source_page))
    return url
