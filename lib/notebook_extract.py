"""Lesende Stichproben aus den tatsächlich ausgewählten Parquet-Dateien."""
from collections import Counter
import hashlib
import json
from pathlib import Path

from paths import resolve_path
from rag_structure_search import location


def balance(config, label, result):
    print(f'\n{label}')
    if result is None:
        print('Kein abgeschlossener Lauf in diesem Kernel. Prüfe den gespeicherten Bestand.')
    else:
        names = dict(scanned='geprüft', prepared='erstellt', skipped='übersprungen',
                     empty='leere Quellen', errors='Fehler', fallback='Text statt Struktur',
                     vision_errors='Vision-Fehler', indexed='indexiert', points='Punkte geschrieben',
                     chunks='Chunks geschrieben')
        print(' · '.join(f'{name} {result[key]}' for key, name in names.items() if key in result))
        for key in ('first_error', 'first_empty'):
            if key in result:
                print(result[key])
    print('Parquet', config.OUTPUT_ROOT / 'rag/chunks')


def stored(config, extensions=None, category=None):
    """Bestandskontrolle nach Kernel-Neustart. Fachquellen separat auswählen."""
    from repositories import is_special
    from rag_media import image_selected, IMAGE_EXTENSIONS
    from rag_core import iter_parquet_artifacts
    for artifact, relative, path in iter_parquet_artifacts(config):
        if not relative.parts or relative.parts[0] not in ([category] if category else config.SOURCE_DIRS):
            continue
        if artifact == 'pdf-images':
            if not category and (extensions is None or extensions == IMAGE_EXTENSIONS):
                yield path
            continue
        if artifact == 'special':
            if category or extensions is None:
                yield path
            continue
        if extensions is not None or category:
            src = config.KB_ROOT / relative.with_suffix('')
            if extensions is not None and src.suffix.lower() not in extensions:
                continue
            if extensions == IMAGE_EXTENSIONS and not image_selected(config, src):
                continue
            if bool(category) != bool(is_special(config, src)):
                continue
        yield path


def records(config, paths):
    import pyarrow.parquet as pq
    stats = Counter()
    first = None
    for path in paths:
        first = first or path
        stats['Dateien'] += 1
        try:
            with pq.ParquetFile(path) as file:
                count = file.metadata.num_rows
                if not count:
                    stats['leer'] += 1
                    continue
                metadata = file.metadata.metadata or {}
                for batch in file.iter_batches(batch_size=32):
                    for row in batch.to_pylist():
                        if row.get('path') and str(row.get('chunk') or '').strip():
                            stats['Textzeilen'] += 1
                            yield path, count, row, metadata
        except (ValueError, OSError, TypeError) as exc:
            stats['Lesefehler'] += 1
            if stats['Lesefehler'] <= 3:
                print('Lesefehler', path, exc)
    if not stats['Textzeilen']:
        print('Keine passende Parquet-Datei ausgewählt.' if not first else
              f'Keine lesbare Zeile mit Quelle und Text. Erste Datei {first} · {dict(stats)}')
        print('Quellen', config.KB_ROOT, '· Kategorien', ', '.join(config.SOURCE_DIRS))
        print('Protokoll', config.OUTPUT_ROOT / 'rag/rag.jsonl')


def show_origin(config, sample):
    path, count, row, _ = sample
    print('Quelle', resolve_path(config, row['path']), location(row))
    print('Parquet', path, '· Chunks', count, '· Chunk-ID', row.get('chunk_id'))
    return row


def documents(config, files, result, structured, structure_result, extensions):
    from rag_core import SUPPORTED_EXTENSIONS
    from rag_structures import structured_extensions
    balance(config, 'Dokumente', result)
    if files is None:
        files = stored(config, SUPPORTED_EXTENSIONS - structured_extensions(config))
    sample = next(records(config, files), None)
    if sample:
        row = show_origin(config, sample)
        print('Textanfang (bis 800 Zeichen)\n' + row['chunk'][:800])
    balance(config, 'Strukturanalyse', structure_result)
    if structured is None:
        structured = stored(config, extensions)
    example = None
    for item in records(config, structured):
        example = example or item
        if item[2].get('parse_status') == 'parsed' and item[2].get('chunk_type') != 'config_context':
            example = item
            break
    if example:
        row = show_origin(config, example)
        print('Typ', row.get('chunk_type'), '· Status', row.get('parse_status'))
        for key in ('resource_kind', 'resource_name', 'namespace', 'object_keys', 'xsd_elements', 'references'):
            if row.get(key):
                print(key, row[key][:10] if isinstance(row[key], list) else row[key])
        print(row['chunk'][:400])


def call_excerpt(config, row, metadata, site):
    """Die Zeile kann in einem Folgechunk oder in einer Notebook-Zelle liegen."""
    from rag_encoding import decode_source
    path = resolve_path(config, row['path'])
    raw = path.read_bytes()
    if not metadata.get(b'source_version', b'').endswith(hashlib.sha256(raw).hexdigest().encode()):
        raise ValueError('Quelldatei seit der Analyse geändert')
    text, _ = decode_source(raw, path)
    if row.get('cell_index'):
        cell = json.loads(text)['cells'][row['cell_index'] - 1]
        text = ''.join(cell['source'])
    lines = text.splitlines()
    line = site['line']
    if not 1 <= line <= len(lines):
        raise ValueError('Zeile fehlt')
    return '\n'.join(f'{i:5d}  {lines[i-1]}' for i in range(max(1, line-2), min(len(lines), line+2)+1))


def code(config, files, result, extensions):
    balance(config, 'Sourcecode', result)
    fallback = None
    candidates = files if files is not None else stored(config, extensions)
    if files is not None:
        candidates = sorted(files, key=lambda p: p.with_suffix('').suffix.lower() not in config.CODE_LANGUAGES)
    for item in records(config, candidates):
        row = item[2]
        if fallback is None or (not fallback[2].get('symbol') and row.get('symbol')):
            fallback = item
        if row.get('chunk_type') != 'code_symbol' or not row.get('call_sites'):
            continue
        site = row['call_sites'][0]
        try:
            excerpt = call_excerpt(config, row, item[3], site)
        except (ValueError, OSError, KeyError, IndexError) as exc:
            print('Original nicht verifizierbar', row['path'], exc)
            continue
        show_origin(config, item)
        print('Symbol', row['qualified_symbol'], '· Aufruf', site['target'], '· Zeile', site['line'])
        print(excerpt)
        return
    if fallback:
        row = show_origin(config, fallback)
        print('Kein belegter Aufruf mit passender Quellzeile. Gespeicherter Ausschnitt', row.get('chunk_type'))
        print(row['chunk'][:600])


def images(config, files, result):
    from rag_media import IMAGE_EXTENSIONS
    from IPython.display import Image, display
    balance(config, 'Bilder', result)
    candidates = files if files is not None else stored(config, IMAGE_EXTENSIONS)
    best, score, seen = None, -1, 0
    for item in records(config, candidates):
        row = item[2]
        if row.get('record_type') != 'image':
            continue
        seen += 1
        rank = sum(bool(row.get(k)) for k in ('original_caption', 'ocr_text', 'description'))
        if rank > score:
            best, score = item, rank
        if score == 3 or seen >= 24:
            break
    if best:
        row = show_origin(config, best)
        print('Originalname', Path(row['path']).name)
        thumb = row.get('thumbnail_path')
        if thumb:
            path = resolve_path(config, thumb)
            print('Thumbnail', path)
            if path.is_file():
                display(Image(filename=str(path), width=360))
            else:
                print('Vorschaudatei fehlt.')
        else:
            print('Kein Thumbnail hinterlegt.')
        for key, label in [('original_caption', 'Legende'), ('ocr_text', 'OCR-Text'),
                           ('description', 'Beschreibung'), ('analysis_status', 'Prüfstatus')]:
            print(label, str(row.get(key) or 'nicht vorhanden')[:800])
        return
    print('Kein Bilddatensatz im ausgewählten Bestand. Vorschauen', config.OUTPUT_ROOT / 'images/thumbnails')


def special(config, scripts):
    print('Ausgeführte Fachskripte', len(scripts))
    if not scripts:
        print('Kein Fachskript ausgeführt. Erwartete Skripte')
        for name in config.SOURCE_DIRS:
            print(config.KB_ROOT / name / 'scripts/extract.py')
        return
    for name, status in scripts.items():
        print('\n', config.KB_ROOT / name / 'scripts/extract.py', '·', status)
        print('Fachbestand', config.OUTPUT_ROOT / 'rag/chunks' / name, '· Ergänzungen', config.OUTPUT_ROOT / 'rag/special' / name)
        best = None
        score = -1
        # Unter den Fachquellen zuerst Tabellen und Dokumente prüfen.
        sources = sorted(stored(config, category=name),
                         key=lambda p: p.with_suffix('').suffix.lower() not in {'.csv', '.pdf', '.xlsx'})
        for number, item in enumerate(records(config, sources), 1):
            row = item[2]
            rank = 2 if row.get('converted_from') or row.get('previous_number') else int(bool(row.get('vehicle_number')))
            if rank > score:
                best, score = item, rank
            if score == 2 or number >= 2048:
                break
        if not best:
            print('Keine zugeordnete Fachzeile. owns_source oder SPECIAL_GLOBS in scripts/config.py prüfen.')
            continue
        row = show_origin(config, best)
        for field, label in (('record_type', 'Datensatz'), ('railway', 'Bahn'), ('vehicle_class', 'Baureihe'),
                             ('vehicle_number', 'Nummer'), ('converted_from', 'Umgebaut aus'),
                             ('previous_number', 'Frühere Nummer'), ('raw_row', 'Originalzeile')):
            if row.get(field):
                print(label, str(row[field])[:350])
        print(row['chunk'][:700])


def index(config, files, result, client=None):
    from rag_core import _generation, _point_id, artifact_relative, artifact_doc_id
    balance(config, 'Index', result)
    print('Qdrant', config.QDRANT_URL, '/', config.QDRANT_COLLECTION)
    print('Indexprotokoll', config.OUTPUT_ROOT / 'qdrant/qdrant.jsonl')
    candidates = files if files is not None else stored(config)
    for item in records(config, candidates):
        path, _, row, metadata = item
        try:
            generation = _generation(config, metadata[b'source_version'].decode())
            artifact, relative = artifact_relative(config, path)
            logical = relative.with_suffix('').as_posix()
            doc_id = row['doc_id'] if artifact == 'chunks' else artifact_doc_id(logical, artifact)
            expected = _point_id(doc_id, generation, row['chunk_id'])
        except (ValueError, KeyError, TypeError) as exc:
            print('Ungültige Indexdaten', path, exc)
            continue
        show_origin(config, item)
        print('Erwartete Punkt-ID', expected)
        try:
            if client is None:
                from qdrant_client import QdrantClient
                client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=15)
            points = client.retrieve(collection_name=config.QDRANT_COLLECTION, ids=[expected],
                                     with_payload=True, with_vectors=False)
        except Exception as exc:
            print('Rücklesen fehlgeschlagen', exc)
            return
        if not points:
            print('Punkt fehlt in dieser Collection. Generation und Indexprotokoll prüfen.')
            return
        point = points[0]
        payload = point.payload or {}
        print('Gelesene Punkt-ID', point.id, '· Pfad', payload.get('path'))
        checks = {'Punkt-ID': str(point.id) == expected,
                  'Parquet-Pfad': logical == row['path']}
        checks.update({k: payload.get(k) == row[k] for k in ('path', 'chunk_id', 'chunk')})
        checks['doc_id'] = payload.get('doc_id') == doc_id
        print(' · '.join(f'{k} {"OK" if ok else "ABWEICHUNG"}' for k, ok in checks.items()))
        print('Qdrant-Text', str(payload.get('chunk') or '')[:500])
        if not checks['chunk']:
            print('Parquet-Text', row['chunk'][:500])
        return
    print('Keine nicht leere, erfolgreich indexierte Quelle für die Stichprobe.')

