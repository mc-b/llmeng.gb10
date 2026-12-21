"""Decode source files without changing the original bytes or discarding characters."""
import codecs
import io
import json
from pathlib import Path
import re
import tokenize


_XML_ENCODING = re.compile(br'^<\?xml\s+[^?]*?\bencoding\s*=\s*([\'"])([A-Za-z0-9._-]+)\1', re.I)


def decode_source(raw, path):
    """Return (Unicode text, encoding). Legacy Western European fallback is heuristic."""
    suffix = Path(path).suffix.lower()
    # UTF-32 BOM must be checked before UTF-16 (the prefixes overlap).
    for bom, encoding in ((codecs.BOM_UTF32_LE, 'utf-32'), (codecs.BOM_UTF32_BE, 'utf-32'),
                          (codecs.BOM_UTF16_LE, 'utf-16'), (codecs.BOM_UTF16_BE, 'utf-16'),
                          (codecs.BOM_UTF8, 'utf-8-sig')):
        if raw.startswith(bom):
            return raw.decode(encoding), encoding
    # JSON and Jupyter are Unicode formats, including BOM-less UTF-16/32.
    if suffix in {'.json', '.ipynb'}:
        encoding = json.detect_encoding(raw)
        return raw.decode(encoding), encoding
    # XML can declare its encoding or signal UTF-16/32 with its opening bytes.
    if suffix in {'.xml', '.xsd'}:
        for prefix, encoding in ((b'\x00\x00\x00<', 'utf-32-be'), (b'<\x00\x00\x00', 'utf-32-le'),
                                 (b'\x00<\x00?', 'utf-16-be'), (b'<\x00?\x00', 'utf-16-le')):
            if raw.startswith(prefix):
                return raw.decode(encoding), encoding
        match = _XML_ENCODING.match(raw)
        if match:
            encoding = codecs.lookup(match.group(2).decode('ascii')).name
            try:
                return raw.decode(encoding), encoding
            except UnicodeDecodeError:
                # Broken UTF-8 declarations occur in legacy repositories.
                if encoding != 'utf-8':
                    raise
    if suffix == '.py':
        try:
            encoding, _ = tokenize.detect_encoding(io.BytesIO(raw).readline)
        except SyntaxError:
            # No valid Python encoding detected. Do not override an explicit cookie.
            first = raw.split(b'\n', 2)[:2]
            if any(re.match(br'^[ \t\f]*#.*?coding[:=][ \t]*[-\w.]+', line) for line in first):
                raise
        else:
            if encoding != 'utf-8':
                return raw.decode(encoding), encoding
    if b'\x00' in raw:
        raise ValueError('Unexpected NUL byte in text source; check encoding or file type')
    for encoding in ('utf-8', 'cp1252', 'iso-8859-1'):
        try:
            return raw.decode(encoding), encoding
        except UnicodeDecodeError:
            continue
    raise AssertionError('ISO-8859-1 can decode every byte')
