"""RAG- und Qdrant-Statistik: Logs, Bestandsvergleich und lesende Detailansichten."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from html import escape
from datetime import datetime, timedelta, timezone
from math import isfinite
import json
from pathlib import Path, PurePosixPath
from statistics import median

import pandas as pd

from rag_structures import CONFIG_EXTENSIONS as _CONFIG_EXTENSIONS
_GROUPS = ('Dokumente', 'Strukturierter Text', 'Sourcecode', 'Bilder', 'Spezial')
_ORDER = (*_GROUPS, 'Struktur unklar', 'RAG Total', 'Qdrant Total')
_COLUMNS = ('Dateien', 'Chunks', 'Dauer_s', 'Sek_pro_Datei', 'Median_s',
            'Dateien_pro_h', 'Chunks_pro_s', 'Fehler', 'Zeitbasis',
            'Chunks_Zeitbasis', 'Chunks_unbekannt')


def _path(config, value, *, qdrant_error=False):
    if not isinstance(value, str) or not value:
        return ''
    value = value.replace('\\', '/')
    p = PurePosixPath(value)
    if p.is_absolute():
        try:
            p = p.relative_to(PurePosixPath(str(config.KB_ROOT)).as_posix())
        except ValueError:
            return ''
    if '..' in p.parts or not p.parts:
        return ''
    value = p.as_posix()
    return value.removesuffix('.parquet') if qdrant_error else value


def _scope(config, scope):
    """None = alle. Physische Präfixe sowie topics/<name> und topics."""
    if scope is None:
        return None
    from kb_scope import resolve_scope, matches_scope
    prefixes, _ = resolve_scope(config, scope)
    return lambda path: bool(path) and matches_scope(config, prefixes, {'path': path})


def _classify(status, qdrant, path, config=None):
    """Return report label, event kind and independent timing activity."""
    if qdrant:
        kind = {'INDEXED': 'success', 'ERROR': 'error'}.get(status)
        return ('Qdrant Total', kind, 'index') if kind else (None, None, None)
    if status in ('PREPARED', 'ERROR'):
        # Fachskripte dürfen die gemeinsamen Logger verwenden.
        if config is not None and path and path.split('/')[0] in config.SOURCE_DIRS:
            from repositories import is_special
            if is_special(config, Path(config.KB_ROOT) / path):
                return 'Spezial', 'success' if status == 'PREPARED' else 'error', 'special'
        return 'Dokumente', 'success' if status == 'PREPARED' else 'error', 'documents'
    if status.startswith(('SOURCE_', 'STRUCTURE_')):
        suffix = status.split('_', 1)[1]
        kind = {'PREPARED': 'success', 'ERROR': 'error',
                'ENCODING': 'info', 'FALLBACK': 'info'}.get(suffix)
        if kind:
            # New NB03 SOURCE is unambiguous. Old NB03 STRUCTURE is identified
            # by the very same extension filter used in NB02/NB03.
            if status.startswith('SOURCE_'):
                return 'Sourcecode', kind, 'source'
            ext = PurePosixPath(path).suffix.lower()
            if ext in _CONFIG_EXTENSIONS:
                return 'Strukturierter Text', kind, 'config'
            if ext:
                from rag_structures import structured_extensions
                if config is None or ext in structured_extensions(config):
                    return 'Sourcecode', kind, 'source'
            # Old directory-level error logs have no identifiable file type.
            return 'Struktur unklar', kind, 'unknown_structure'
    if status.startswith('MEDIA_'):
        kind = {'MEDIA_PREPARED': 'success', 'MEDIA_ERROR': 'error',
                'MEDIA_VISION_ERROR': 'partial_error', 'MEDIA_WARNING': 'info'}.get(status)
        if kind:
            return 'Bilder', kind, 'images'
    # Special preparation scripts may log their own statuses.
    if status.endswith('_PREPARED'):
        return 'Spezial', 'success', status.removesuffix('_PREPARED')
    if status.endswith('_ERROR'):
        return 'Spezial', 'error', status.removesuffix('_ERROR')
    return None, None, None


def _union_seconds(intervals):
    """Vergangene Zeit über mehrere gleichzeitig laufende Phasen nur einmal zählen."""
    if not intervals:
        return 0
    intervals = sorted(intervals)
    start, end = intervals[0]
    seconds = 0
    for next_start, next_end in intervals[1:]:
        if next_start <= end:
            end = max(end, next_end)
        else:
            seconds += (end - start).total_seconds()
            start, end = next_start, next_end
    return seconds + (end - start).total_seconds()


class _Stats:
    def __init__(self):
        self.files = self.chunks = self.errors = self.unknown_chunks = 0
        self.timed_chunks = 0
        self.intervals = []
        self.chunk_intervals = []

    def add(self, count, interval):
        self.files += 1
        if count is None:
            self.unknown_chunks += 1
        else:
            self.chunks += count
        if interval is not None:
            self.intervals.append(interval)
            if count is not None:
                self.timed_chunks += count
                self.chunk_intervals.append(interval)

    def merge(self, other):
        self.files += other.files
        self.chunks += other.chunks
        self.errors += other.errors
        self.unknown_chunks += other.unknown_chunks
        self.timed_chunks += other.timed_chunks
        self.intervals.extend(other.intervals)
        self.chunk_intervals.extend(other.chunk_intervals)

    def row(self):
        n = len(self.intervals)
        seconds = _union_seconds(self.intervals)
        chunk_seconds = _union_seconds(self.chunk_intervals)
        durations = [(end - start).total_seconds() for start, end in self.intervals]
        return {
            'Dateien': self.files,
            'Chunks': self.chunks if self.files > self.unknown_chunks or not self.files else None,
            'Dauer_s': seconds if n else None,
            'Sek_pro_Datei': seconds / n if n else None,
            'Median_s': median(durations) if n else None,
            'Dateien_pro_h': n * 3600 / seconds if seconds > 0 else None,
            'Chunks_pro_s': self.timed_chunks / chunk_seconds if chunk_seconds > 0 else None,
            'Fehler': self.errors,
            'Zeitbasis': n,
            'Chunks_Zeitbasis': self.timed_chunks,
            'Chunks_unbekannt': self.unknown_chunks,
        }


def _gap_limits(gap_minutes):
    """Standard: Sourcecode höchstens 1 min, andere Phasen höchstens 30 min."""
    stages = tuple(stage for stage in _ORDER if stage != 'RAG Total')
    if isinstance(gap_minutes, dict):
        limits = {stage: (1 if stage == 'Sourcecode' else 30) for stage in stages}
        for stage, value in gap_minutes.items():
            if stage not in limits:
                raise ValueError(f'Unbekannte Aufbereitung: {stage}')
            limits[stage] = value
    else:
        if isinstance(gap_minutes, bool) or not isinstance(gap_minutes, (int, float)):
            raise ValueError('gap_minutes muss eine Zahl oder ein Mapping je Phase sein.')
        limits = {stage: min(gap_minutes, 1) if stage == 'Sourcecode' else gap_minutes
                  for stage in stages}
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not isfinite(v) or v <= 0
           for v in limits.values()):
        raise ValueError('gap_minutes muss positiv und endlich sein.')
    return limits


def _statistics(config, *, qdrant, scope, days, gap_minutes):
    if days is not None and (isinstance(days, bool) or days <= 0):
        raise ValueError('days muss positiv oder None sein.')
    limits = _gap_limits(gap_minutes)
    match = _scope(config, scope)
    cutoff = datetime.now(timezone.utc) - timedelta(days=days) if days is not None else None
    logfile = Path(config.OUTPUT_ROOT) / ('qdrant/qdrant.jsonl' if qdrant else 'rag/rag.jsonl')
    stats = defaultdict(_Stats)
    warnings = Counter()
    unknown_statuses = Counter()
    # Phasen dürfen gleichzeitig laufen und in derselben JSONL verschachtelt sein.
    # Zeitdifferenzen stets vor der Scope-Filterung pro Phase bestimmen.
    previous = {}
    if not logfile.is_file():
        print(f'Protokoll fehlt: {logfile}')
    else:
        with logfile.open(encoding='utf-8', errors='replace') as stream:
            for line in stream:
                if not line.strip():
                    continue
                try:
                    item = json.loads(line)
                    stamp = datetime.fromisoformat(item['time'].replace('Z', '+00:00'))
                    if stamp.tzinfo is None:
                        stamp = stamp.replace(tzinfo=timezone.utc)
                    status = item['status']
                    if not isinstance(status, str):
                        raise ValueError('Status fehlt')
                except (ValueError, TypeError, KeyError, AttributeError):
                    warnings['Ungültige Zeilen'] += 1
                    previous.clear()
                    continue
                path = _path(config, item.get('path'), qdrant_error=qdrant and status == 'ERROR')
                stage, kind, activity = _classify(status, qdrant, path, config)
                if stage is None:
                    unknown_statuses[status] += 1
                    continue
                selected = (cutoff is None or stamp >= cutoff) and (match is None or match(path))

                if kind in ('error', 'partial_error'):
                    if selected:
                        stats[stage].errors += 1
                    if kind == 'error':
                        previous.pop(activity, None)  # Nur die betroffene Phase unterbrechen.
                        if activity == 'unknown_structure':
                            # Ohne Dateiendung lässt sich ein historischer Fehler
                            # nicht eindeutig einer der beiden Strukturphasen zuordnen.
                            previous.pop('source', None)
                            previous.pop('config', None)
                    continue
                if kind != 'success':
                    continue  # Warnungen/Teil-Vision-Fehler sind keine Dateiabschlüsse

                interval = None
                previous_stamp = previous.get(activity)
                if previous_stamp is not None and (cutoff is None or previous_stamp >= cutoff):
                    delta = (stamp - previous_stamp).total_seconds()
                    limit = min(limits[stage], 1) if activity == 'config' else limits[stage]
                    if 0 <= delta <= limit * 60:
                        interval = (previous_stamp, stamp)
                    elif selected:
                        warnings['Zeitlücken ausserhalb der Zeitbasis'] += 1
                previous[activity] = stamp
                if not selected:
                    continue
                count = item.get('chunks')
                if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                    count = None
                stats[stage].add(count, interval)

    if logfile.is_file():
        for stage in (('Qdrant Total',) if qdrant else _GROUPS):
            stats[stage]
    if not qdrant and stats:
        total = _Stats()
        for item in stats.values():
            total.merge(item)
        stats['RAG Total'] = total
    report = pd.DataFrame.from_dict({stage: stats[stage].row() for stage in _ORDER if stage in stats},
                                    orient='index', columns=_COLUMNS)
    report.index.name = 'Aufbereitung'
    report.attrs.update(logfile=str(logfile), warnings=dict(warnings),
                        unknown_statuses=dict(unknown_statuses), gap_minutes=limits,
                        scope=scope, days=days)
    return report


def rag_statistics(config, scope=None, days=None, gap_minutes=30):
    """Dateien/Chunks und geschätzte Zeiten der RAG-Aufbereitung (nur JSONL lesen)."""
    return _statistics(config, qdrant=False, scope=scope, days=days, gap_minutes=gap_minutes)


def qdrant_statistics(config, scope=None, days=None, gap_minutes=30):
    """Dateien/Chunks und geschätzte Zeiten der Indexierung (kein Qdrant-Zugriff)."""
    return _statistics(config, qdrant=True, scope=scope, days=days, gap_minutes=gap_minutes)


def show_statistics(rag, qdrant):
    """Eine kompakte Tabelle mit den Totals je Verarbeitung."""
    from IPython.display import display
    frames = (rag, qdrant)
    # DataFrame.attrs enthalten je Log eigene Metadaten; nicht zusammenführen.
    copies = [frame.copy() for frame in frames]
    for frame in copies:
        frame.attrs = {}
    report = pd.concat(copies)
    if report.empty:
        print('Keine passenden protokollierten Bearbeitungen.')
        for frame in frames:
            meta = frame.attrs
            if meta.get('warnings') or meta.get('unknown_statuses'):
                print(Path(meta['logfile']).name + ':', meta.get('warnings'),
                      'Nicht ausgewertete Status:', meta.get('unknown_statuses'))
        return report

    def duration(value):
        if pd.isna(value):
            return '–'
        seconds = round(value)
        hours, seconds = divmod(seconds, 3600)
        minutes, seconds = divmod(seconds, 60)
        return f'{hours:d}:{minutes:02d}:{seconds:02d}'

    def number(value, decimals=0):
        if pd.isna(value):
            return '–'
        return f'{value:,.{decimals}f}'.replace(',', '’')

    table = pd.DataFrame(index=report.index)
    for key in ('Dateien', 'Chunks'):
        table[key] = report[key].map(number)
    table['Dauer ≈ (h:mm:ss)'] = report.Dauer_s.map(duration)
    table['Sek./Datei ≈'] = report.Sek_pro_Datei.map(lambda x: number(x, 3 if pd.notna(x) and x < 0.1 else 1))
    table['Dateien/h ≈'] = report.Dateien_pro_h.map(lambda x: number(x, 1))
    table['Chunks/s ≈'] = report.Chunks_pro_s.map(lambda x: number(x, 1))
    table['Fehler'] = report.Fehler.map(number)
    table['Zeitbasis'] = [f'{number(n)}/{number(total)}' for n, total in zip(report.Zeitbasis, report.Dateien)]
    display(table)

    print('Dateien = protokollierte Bearbeitungen (Wiederholungen zählen); Fehler = Meldungen.')
    print('Zeitbasis = verwendbare Zeitintervalle / Bearbeitungen; RAG Total zählt parallele Zeiten nur einmal.')
    limits = {stage: frame.attrs['gap_minutes'][stage] for frame in frames
              for stage in frame.index if stage != 'RAG Total'}
    print('Geschätzt pro Phase aus aufeinanderfolgenden Abschlüssen (Konfigurationsdateien max. 1 min). Maximale Lücke: '
          + ', '.join(f'{stage} {value} min' for stage, value in limits.items()) + '.')
    print('Start- und Endzeiten der Läufe, Fehlerzeiten und übersprungene Dateien sind nicht messbar.')
    for frame in frames:
        meta = frame.attrs
        warnings = meta.get('warnings', {})
        unknown = meta.get('unknown_statuses', {})
        if warnings or unknown:
            print(Path(meta['logfile']).name + ':', warnings,
                  ('Nicht ausgewertete Status: ' + str(unknown)) if unknown else '')
        if 'Chunks_unbekannt' in frame and frame.drop(index='RAG Total', errors='ignore').Chunks_unbekannt.sum():
            print(Path(meta['logfile']).name + ': Chunkzahlen bei einzelnen Bearbeitungen fehlen.')
    return report

# Aktueller Bestand. Kein Embedding, keine Extraktion, keine Qdrant-Schreibzugriffe.
_STOCK_OTHER = 'Nicht zugeordnet'
_STOCK_COLUMNS = ('Quellen', 'Parquet Dok.', 'Qdrant Dok.', 'Δ Dok.',
                  'Parquet Chunks', 'Qdrant Punkte', 'Δ Chunks', 'Abweichende Pfade')


def source_groups(config, path):
    """Soll-Verarbeitung gemäss denselben Filtern wie NB 02–05."""
    from rag_core import SUPPORTED_EXTENSIONS
    from rag_structures import structured_extensions
    from rag_media import IMAGE_EXTENSIONS, image_selected
    from repositories import is_special, pdf_images_selected

    if not path or path.split('/')[0] not in config.SOURCE_DIRS:
        return ()
    source = Path(config.KB_ROOT) / path
    ext = source.suffix.lower()
    if is_special(config, source):
        return ('Spezial',)
    if ext in _CONFIG_EXTENSIONS:
        groups = ('Strukturierter Text',)
    elif ext in structured_extensions(config):
        groups = ('Sourcecode',)
    elif ext in SUPPORTED_EXTENSIONS:
        groups = ('Dokumente',)
    elif ext in IMAGE_EXTENSIONS and image_selected(config, source):
        groups = ('Bilder',)
    else:
        groups = ()
    if getattr(config, 'PDF_EXTRACT_IMAGES', True) and pdf_images_selected(config, source):
        groups += ('Bilder',)
    return groups


def artifact_group(config, path, artifact):
    """Zusatzartefakte haben Vorrang; chunks folgen der aktuellen Konfiguration."""
    if artifact == 'special':
        return 'Spezial'
    if artifact == 'pdf-images':
        return 'Bilder'
    groups = source_groups(config, path)
    return groups[0] if groups else _STOCK_OTHER


def point_group(config, path, payload):
    """NB 06 verwendet eigene deterministische doc_ids für Zusatzartefakte."""
    from rag_core import artifact_doc_id
    for artifact in ('pdf-images', 'special'):
        if payload.get('doc_id') == artifact_doc_id(path, artifact):
            return artifact_group(config, path, artifact)
    # Legacy-PDF-Bilder aus älteren Indexgenerationen ohne getrennte doc_id.
    if payload.get('origin') == 'pdf_image':
        return 'Bilder'
    return artifact_group(config, path, 'chunks')


def _counts(keys, sources, parquet, points):
    keys = set(keys)
    q = {path for g, path in keys if (g, path) in sources and path}
    p = {path for g, path in keys if (g, path) in parquet and path}
    d = {path for g, path in keys if (g, path) in points and path}
    pc = sum(parquet[k] for k in keys)
    qc = sum(points[k] for k in keys)
    bad = {path for g, path in keys if ((g, path) in parquet) != ((g, path) in points)
           or parquet[g, path] != points[g, path]
           or ((g, path) in sources and (g, path) not in parquet)}
    return (len(q), len(p), len(d), len(p)-len(d), pc, qc, pc-qc, len(bad))


def compare_stock(sources, parquet, points):
    """Dateiendungen innerhalb jeder Gruppe, deduplizierte Pfad-Totale."""
    keys = set(sources) | set(parquet) | set(points)
    rows, labels, details = [], [], []
    for group in (*_GROUPS, _STOCK_OTHER):
        subset = {k for k in keys if k[0] == group}
        if group == _STOCK_OTHER and not subset:
            continue
        for ext in sorted({PurePosixPath(k[1]).suffix.lower() or '(ohne Endung)' for k in subset}):
            selected = {k for k in subset if (PurePosixPath(k[1]).suffix.lower() or '(ohne Endung)') == ext}
            labels.append((group, ext))
            rows.append(_counts(selected, sources, parquet, points))
        labels.append((group, 'Total'))
        rows.append(_counts(subset, sources, parquet, points))
    labels.append(('Gesamttotal', ''))
    rows.append(_counts(keys, sources, parquet, points))
    for group, path in sorted(keys):
        details.append((group, path, PurePosixPath(path).suffix.lower() or '(ohne Endung)',
                        int((group, path) in sources), int((group, path) in parquet),
                        int((group, path) in points), parquet[group, path], points[group, path]))
    table = pd.DataFrame(rows, index=pd.MultiIndex.from_tuples(labels, names=['Verarbeitung', 'Dateityp']),
                         columns=_STOCK_COLUMNS, dtype='int64')
    detail = pd.DataFrame(details, columns=['Verarbeitung', 'Quellpfad', 'Dateityp', 'Quellen',
                                          'Parquet Dok.', 'Qdrant Dok.', 'Parquet Chunks', 'Qdrant Punkte'])
    detail['Δ Dok.'] = detail['Parquet Dok.'] - detail['Qdrant Dok.']
    detail['Δ Chunks'] = detail['Parquet Chunks'] - detail['Qdrant Punkte']
    # Auch unverarbeitete, aber zugewiesene Quellen sichtbar machen.
    diff = (detail['Δ Dok.'].ne(0) | detail['Δ Chunks'].ne(0)
            | (detail['Quellen'].eq(1) & detail['Parquet Dok.'].eq(0)))
    return table, detail.loc[diff].copy(), detail


def compare_topics(topics, expected_sources, expected_parquet, actual_points, missing_live, wrong_live):
    """Topic-Soll aus Konfiguration, Ist aus den tatsächlichen Qdrant-areas."""
    rows, details = [], []
    names = sorted(set(topics) | (set(actual_points) - {None}) | set(missing_live) | set(wrong_live))
    columns = (*_STOCK_COLUMNS, 'Fehlende Topic-Zuordnungen', 'Falsche Topic-Zuordnungen')
    union_sources, union_parquet, union_points = set(), Counter(), Counter()
    missing_union, wrong_union = Counter(), Counter()
    for name in names:
        src = expected_sources.get(name, set())
        par = expected_parquet.get(name, Counter())
        pts = actual_points.get(name, Counter())
        missing = missing_live.get(name, Counter())
        wrong = wrong_live.get(name, Counter())
        keys = set(src) | set(par) | set(pts) | set(missing) | set(wrong)
        rows.append((*_counts(keys, src, par, pts), sum(missing.values()), sum(wrong.values())))
        union_sources.update(src)
        union_parquet |= par
        union_points |= pts
        missing_union += missing
        wrong_union += wrong
        for group, path in sorted(keys):
            k = group, path
            if ((k in par) != (k in pts) or par[k] != pts[k] or missing[k] or wrong[k]
                    or (k in src and k not in par)):
                details.append((f'topics/{name}', group, path, int(k in src), int(k in par),
                                int(k in pts), par[k], pts[k], par[k]-pts[k], missing[k], wrong[k]))
    # Counter-Max je Pfad wäre bei partiell unterschiedlichen Point-IDs nicht exakt.
    # Die echten Vereinigungen werden vom Leser separat in einem reservierten Schlüssel geliefert.
    if None in actual_points:
        union_points = actual_points[None]
    if None in expected_sources:
        union_sources = expected_sources[None]
    if None in expected_parquet:
        union_parquet = expected_parquet[None]
    rows.append((*_counts(set(union_sources) | set(union_parquet) | set(union_points),
                          union_sources, union_parquet, union_points),
                 sum(missing_union.values()), sum(wrong_union.values())))
    table = pd.DataFrame(rows, index=pd.Index([f'topics/{t}' for t in names] + ['Total eindeutig'],
                                              name='Topic'), columns=columns, dtype='int64')
    detail = pd.DataFrame(details, columns=['Topic', 'Verarbeitung', 'Quellpfad', 'Quellen',
                                           'Parquet Dok.', 'Qdrant Dok.', 'Parquet Chunks',
                                           'Qdrant Punkte', 'Δ Chunks', 'Fehlende Topic-Zuordnungen',
                                           'Falsche Topic-Zuordnungen'])
    return table, detail


def read_stock(config, scope=None, *, client=None):
    """Bestandsvergleich mit Metadaten, Qdrant-Paginierung und Topic-Abgleich.

    Aktuelle Regeln bestimmen die erwartete Phase. Auch veraltete Artefakte und
    Qdrant-Punkte werden im Bestand gezeigt; sie werden weder geändert noch gelöscht.
    """
    import pyarrow.parquet as pq
    from rag_core import iter_source_files, iter_parquet_artifacts
    from rag_topics import load_topics, match_topics
    from kb_scope import resolve_scope, matches_scope
    from web_sources import selected_for_index
    from functools import lru_cache

    root = Path(config.KB_ROOT)
    for directory in (root, Path(config.OUTPUT_ROOT) / 'rag'):
        if not directory.is_dir():
            raise FileNotFoundError(directory)
    topics = load_topics(config)
    prefixes = None if scope is None else resolve_scope(config, scope)[0]
    sources, parquet, points = set(), Counter(), Counter()
    topic_sources, topic_parquet, topic_points = defaultdict(set), defaultdict(Counter), defaultdict(Counter)
    missing_live, wrong_live = defaultdict(Counter), defaultdict(Counter)
    hints = []
    def warning(path, detail):
        hints.append((str(path), str(detail)))
    def match(payload):
        return prefixes is None or matches_scope(config, prefixes, payload)

    @lru_cache(maxsize=100000)
    def point_phase(path, doc_id, origin):
        return point_group(config, path, {'doc_id': doc_id, 'origin': origin})

    # Auch Fachdateien mit für die Standardpipeline unbekannten Endungen zählen.
    for file in iter_source_files(config, on_error=warning, all_extensions=True):
        path = file.relative_to(root).as_posix()
        payload = {'path': path}
        if not match(payload):
            continue
        groups = source_groups(config, path)
        if not groups:
            continue
        matched = match_topics(config, topics, payload)
        for group in groups:
            key = group, path
            sources.add(key)
            for name in matched:
                topic_sources[name].add(key)
            if matched:
                topic_sources[None].add(key)

    for artifact, relative, file in iter_parquet_artifacts(config):
        path = relative.as_posix().removesuffix('.parquet')
        payload = {'path': path}
        if not match(payload):
            continue
        group = artifact_group(config, path, artifact)
        key = group, path
        try:
            count = pq.read_metadata(file).num_rows
            parquet[key] += count
        except Exception as exc:
            warning(file, exc)
            continue
        # Topic-Soll wie NB 05/06: nur aktuell indexierbare Parquet-Kandidaten.
        try:
            valid = relative.parts[0] in config.SOURCE_DIRS and selected_for_index(config, relative)
        except Exception as exc:
            warning(file, exc)
            valid = False
        if not valid:
            warning(file, 'Parquet gemäss aktueller Konfiguration nicht zur Indexierung ausgewählt.')
            continue
        matched = match_topics(config, topics, payload)
        if artifact == 'special' and (root / path).is_file():
            sources.add(key)
            for name in matched:
                topic_sources[name].add(key)
            if matched:
                topic_sources[None].add(key)
        for name in matched:
            topic_parquet[name][key] += count
        if matched:
            topic_parquet[None][key] += count

    owned_client = client is None
    if owned_client:
        from qdrant_client import QdrantClient
        client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=120)
    unknown_points = 0
    try:
        offset = None
        while True:
            page, next_offset = client.scroll(collection_name=config.QDRANT_COLLECTION,
                limit=1000, offset=offset,
                with_payload=['path', 'doc_id', 'origin', 'areas', 'document_url'], with_vectors=False)
            for point in page:
                payload = dict(point.payload or {})
                path = _path(config, payload.get('path'))
                if not path:
                    unknown_points += 1
                payload['path'] = path
                if not match(payload):
                    continue
                group = (point_phase(path, str(payload.get('doc_id')), str(payload.get('origin')))
                         if path else _STOCK_OTHER)
                key = group, path
                points[key] += 1
                wanted = set(match_topics(config, topics, payload))
                areas = payload.get('areas') or []
                if not isinstance(areas, list) or not all(isinstance(a, str) for a in areas):
                    warning(path or config.QDRANT_COLLECTION, 'Ungültige Qdrant-areas')
                    areas = []
                actual = {a.removeprefix('topics/') for a in areas if a.startswith('topics/')}
                for name in actual:
                    topic_points[name][key] += 1
                if actual:
                    topic_points[None][key] += 1
                # Pro Punkt statt über aggregierte Pfade: balancierte Fehler nicht verdecken.
                for name in wanted - actual:
                    missing_live[name][key] += 1
                for name in actual - wanted:
                    wrong_live[name][key] += 1
            if next_offset is None:
                break
            if next_offset == offset or not page:
                raise RuntimeError('Qdrant-Paginierung unvollständig.')
            offset = next_offset
    finally:
        if owned_client:
            client.close()
    if unknown_points:
        warning(config.QDRANT_COLLECTION, f'{unknown_points} Punkte ohne zuordenbaren Pfad (bei SCOPE=None in Nicht zugeordnet enthalten)')
    stock, deviations, paths = compare_stock(sources, parquet, points)
    topic_table, topic_detail = compare_topics(topics, topic_sources, topic_parquet, topic_points,
                                               missing_live, wrong_live)
    return stock, deviations, paths, topic_table, topic_detail, pd.DataFrame(hints, columns=['Pfad / Collection', 'Hinweis'])


# Detailansichten für NB 08c. Bestehende read_stock-API bleibt kompatibel.
EMPTY_PARQUET = "Leeres Parquet – keine Punkte erwartet"


def _classify_detail(frame):
    def status(row):
        src, par, qdr = (int(row[k]) for k in ("Quellen", "Parquet Dok.", "Qdrant Dok."))
        chunks, points = (int(row[k]) for k in ("Parquet Chunks", "Qdrant Punkte"))
        missing = int(row.get("Fehlende Topic-Zuordnungen", 0))
        wrong = int(row.get("Falsche Topic-Zuordnungen", 0))
        if src and par and not qdr and chunks == points == missing == wrong == 0:
            return EMPTY_PARQUET
        reasons = []
        if src and not par:
            reasons.append("Parquet fehlt")
        if not src and (par or qdr):
            reasons.append("Keine aktuell zugeordnete Quelle")
        if qdr and not par:
            reasons.append("Qdrant ohne Parquet")
        if chunks > points:
            reasons.append(f"{chunks - points} Qdrant-Punkte fehlen")
        elif points > chunks:
            reasons.append(f"{points - chunks} zusätzliche Qdrant-Punkte")
        if missing:
            reasons.append(f"{missing} fehlende Topic-Zuordnung(en)")
        if wrong:
            reasons.append(f"{wrong} falsche Topic-Zuordnung(en)")
        return "; ".join(reasons) or "Dokumentpräsenz unterschiedlich"
    result = frame.copy()
    result["Status"] = [status(row) for _, row in result.iterrows()]
    return result

def _status_summary(table, empty, errors, *, topics=False):
    # Eindeutige Pfade je Gruppe, Dateiendung bzw. Topic; auch bei Überlappungen.
    result = table.copy()
    def select(frame, index):
        if topics:
            return frame if index == "Total eindeutig" else frame[frame["Topic"] == index]
        group, ext = index
        if group == "Gesamttotal":
            return frame
        rows = frame[frame["Verarbeitung"] == group]
        return rows if ext == "Total" else rows[rows["Dateityp"] == ext]
    result["Abweichende Pfade"] = [select(errors, i)["Quellpfad"].nunique() for i in result.index]
    result["Leere Parquet-Dok."] = [select(empty, i)["Quellpfad"].nunique() for i in result.index]
    return result


@dataclass
class StockReport:
    """Aufbereitete Bestandsstatistik mit unveränderten Rohzahlen zur Nachkontrolle."""
    stock: pd.DataFrame
    topics: pd.DataFrame
    paths: pd.DataFrame
    deviations: pd.DataFrame
    empty_parquets: pd.DataFrame
    topic_deviations: pd.DataFrame
    empty_topics: pd.DataFrame
    hints: pd.DataFrame
    raw_stock: pd.DataFrame
    raw_topics: pd.DataFrame
    raw_deviations: pd.DataFrame
    raw_topic_deviations: pd.DataFrame


def read_stock_report(config, scope=None, *, client=None):
    """Unterscheidet leere Parquets von Bestands- und Topic-Abweichungen."""
    stock, deviations, paths, topics, topic_deviations, hints = read_stock(config, scope, client=client)
    classified = _classify_detail(deviations)
    classified_topics = _classify_detail(topic_deviations)
    empty = classified[classified["Status"] == EMPTY_PARQUET].copy()
    errors = classified[classified["Status"] != EMPTY_PARQUET].copy()
    empty_topics = classified_topics[classified_topics["Status"] == EMPTY_PARQUET].copy()
    topic_errors = classified_topics[classified_topics["Status"] != EMPTY_PARQUET].copy()
    return StockReport(
        stock=_status_summary(stock, empty, errors),
        topics=_status_summary(topics, empty_topics, topic_errors, topics=True),
        paths=paths, deviations=errors, empty_parquets=empty,
        topic_deviations=topic_errors, empty_topics=empty_topics, hints=hints,
        raw_stock=stock, raw_topics=topics, raw_deviations=deviations,
        raw_topic_deviations=topic_deviations)


def _show_table(frame, *, all_rows=False, max_colwidth=None):
    from IPython.display import display
    with pd.option_context("display.max_rows", None if all_rows else 60,
                           "display.max_columns", None, "display.max_colwidth", max_colwidth):
        display(frame)


def show_stock_report(config, report, scope=None):
    print("Collection:", config.QDRANT_COLLECTION, "· Scope:", scope or "alle")
    if not report.hints.empty:
        print("Hinweise zum Bestand:", len(report.hints), "· alle Meldungen stehen in report.hints")
        _show_table(report.hints.head(20))
    _show_table(report.stock, all_rows=True)


def show_topic_report(report):
    _show_table(report.topics, all_rows=True)


def _valid_path(path):
    p = PurePosixPath(path)
    if not p.parts or p.is_absolute() or ".." in p.parts or "\x00" in path:
        raise ValueError(f"Ungültiger relativer Quellpfad: {path!r}")
    return p.as_posix()

def _source_link(config, path):
    from paths import file_url
    if path and (Path(config.KB_ROOT) / _valid_path(path)).is_file():
        return f'<a href="{escape(file_url(config, path), quote=True)}" target="_blank" rel="noopener noreferrer">{escape(path)}</a>'
    return escape(path or "(kein zuordenbarer Quellpfad)")

def _parquet_files(config, path, group=None):
    from rag_core import ARTIFACTS, artifact_root
    if not path:
        return []
    path = _valid_path(path)
    files = []
    for artifact in ARTIFACTS:
        file = artifact_root(config, artifact) / (path + ".parquet")
        if file.is_file() and (group is None or artifact_group(config, path, artifact) == group):
            files.append((artifact, file))
    return files

def _parquet_link(config, artifact, path):
    from paths import file_url
    url = file_url(config, f"out/rag/{artifact}/{_valid_path(path)}.parquet")
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{escape(artifact)}</a>'

def display_paths(config, frame, paths, *, max_rows=50):
    """Quellpfade und Artefakte verlinken; IDs stammen aus dem vollständigen Bestand."""
    from IPython.display import HTML, display
    if frame.empty:
        print("Keine Einträge.")
        return
    if len(frame) > max_rows:
        print(f"Anzeige: {max_rows} von {len(frame)} Zeilen. Weitere Pfade über die Suche oder den DataFrame auswählen.")
    frame = frame.head(max_rows)
    ids = {(r["Verarbeitung"], r["Quellpfad"]): i for i, r in paths.iterrows()}
    # Alle Daten escapen; nur selbst erzeugte Dateilinks als HTML darstellen.
    visible = frame.apply(lambda col: col.map(lambda v: escape(str(v))))
    visible.insert(0, "Datei-ID", [ids.get((r["Verarbeitung"], r["Quellpfad"]), "")
                                  for _, r in frame.iterrows()])
    visible["Quellpfad"] = [_source_link(config, r["Quellpfad"]) for _, r in frame.iterrows()]
    visible.insert(visible.columns.get_loc("Quellpfad") + 1, "Parquet", [
        " · ".join(_parquet_link(config, artifact, r["Quellpfad"])
                   for artifact, _ in _parquet_files(config, r["Quellpfad"], r["Verarbeitung"])) or "–"
        for _, r in frame.iterrows()])
    with pd.option_context("display.max_colwidth", None, "display.max_columns", None):
        display(HTML(visible.to_html(escape=False, index=False, max_rows=None, max_cols=None)))


def show_stock_details(config, report, *, max_rows=50):
    """Bestandsabweichungen, leere Parquets und Topic-Details getrennt anzeigen."""
    for label, frame in (
        ("Bestandsabweichungen ohne leere Parquets", report.deviations.sort_values("Δ Chunks", key=abs, ascending=False)),
        ("leere Parquet-Dokumente – keine Qdrant-Punkte erwartet", report.empty_parquets),
        ("Topic-Abweichungen ohne leere Parquets", report.topic_deviations.sort_values("Δ Chunks", key=abs, ascending=False)),
        ("Topic-Zuordnungen leerer Parquets (ggf. Mehrfachzuordnung)", report.empty_topics),
    ):
        print(len(frame), label)
        display_paths(config, frame, report.paths, max_rows=max_rows)


def search_stock_paths(config, report, query, *, max_rows=50):
    """Case-insensitive Teilpfadsuche im gesamten Bestand des gewählten Scope."""
    if not query:
        print("SUCHBEGRIFF setzen, um im gesamten Bestand zu suchen.")
        return report.paths.iloc[:0].copy()
    results = report.paths[report.paths["Quellpfad"].str.contains(query, case=False, regex=False)]
    print(len(results), "Treffer")
    display_paths(config, results, report.paths, max_rows=max_rows)
    return results


def _validate_page(limit, offset):
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("LIMIT muss eine positive Ganzzahl sein.")
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise ValueError("OFFSET muss eine nicht negative Ganzzahl sein.")


def select_stock_file(config, report, *, file_id=None, path="", group=None):
    """Pfad und Verarbeitung auswählen und mit Dateilinks bestätigen."""
    from IPython.display import HTML, display
    if path:
        selected_path = _valid_path(path)
        selected_group = group
    else:
        if file_id is None:
            candidates = next((frame for frame in (report.deviations, report.empty_parquets, report.paths)
                               if not frame.empty and frame["Quellpfad"].ne("").any()), None)
            if candidates is None:
                raise ValueError("Kein Quellpfad vorhanden.")
            file_id = candidates[candidates["Quellpfad"].ne("")].index[0]
        if file_id not in report.paths.index:
            raise ValueError(f"Datei-ID nicht im aktuellen Bestand: {file_id}")
        row = report.paths.loc[file_id]
        selected_path = _valid_path(row["Quellpfad"])
        selected_group = group or row["Verarbeitung"]
    print("Verarbeitung:", selected_group or "alle", "· Collection:", config.QDRANT_COLLECTION)
    display(HTML("Quelle: " + _source_link(config, selected_path)))
    print("Parquet-Artefakte:", [artifact for artifact, _ in _parquet_files(config, selected_path, selected_group)])
    return selected_path, selected_group


def parquet_preview(config, path, group=None, *, limit=10, offset=0):
    """Liest und zeigt Parquet-Metadaten, gefolgt von einer begrenzten Zeilenauswahl."""
    import pyarrow.parquet as pq
    from IPython.display import HTML, display
    _validate_page(limit, offset)
    frames = []
    files = _parquet_files(config, path, group)
    for artifact, file in files:
        pf = pq.ParquetFile(file)
        display(HTML("Parquet: " + _parquet_link(config, artifact, path)))
        print(file, "·", pf.metadata.num_rows, "Zeilen")
        metadata = {k.decode(errors="replace"): v.decode(errors="replace")
                    for k, v in (pf.metadata.metadata or {}).items() if k != b"ARROW:schema"}
        print("Schema:", pf.schema_arrow.names)
        if metadata:
            print("Metadaten:", metadata)
        rows, skip = [], offset
        for batch in pf.iter_batches(batch_size=max(1, min(512, limit))):
            if skip >= len(batch):
                skip -= len(batch)
                continue
            rows.extend(batch.slice(skip, limit-len(rows)).to_pylist())
            skip = 0
            if len(rows) >= limit:
                break
        frame = pd.DataFrame(rows, columns=pf.schema_arrow.names)
        frame.insert(0, "Artefakt", artifact)
        frames.append(frame)
    if not files:
        print("Kein passendes Parquet vorhanden.")
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def qdrant_preview(config, path, group=None, *, limit=10, offset=0, vectors=False, client=None):
    """Liest Qdrant-Payloads nach Quellpfad und Artefakt-ID (ohne Schreibzugriff)."""
    from qdrant_client import QdrantClient, models
    from rag_core import ARTIFACTS, artifact_doc_id
    _validate_page(limit, offset)
    path = _valid_path(path)
    absolute = (Path(config.KB_ROOT) / path).as_posix()
    variants = list(dict.fromkeys([path, absolute, path.replace("/", "\\"), absolute.replace("/", "\\")]))
    doc_ids = [artifact_doc_id(path, artifact) for artifact in ARTIFACTS]
    query = models.Filter(should=[
        models.FieldCondition(key="path", match=models.MatchAny(any=variants)),
        models.FieldCondition(key="doc_id", match=models.MatchAny(any=doc_ids)),
    ])
    owned = client is None
    if owned:
        client = QdrantClient(url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=120)
    rows, skipped, cursor = [], 0, None
    try:
        while len(rows) < limit:
            points, next_cursor = client.scroll(
                collection_name=config.QDRANT_COLLECTION, scroll_filter=query,
                offset=cursor, limit=min(256, max(32, limit)), with_payload=True, with_vectors=vectors)
            for point in points:
                payload = dict(point.payload or {})
                if _path(config, payload.get("path")) != path and payload.get("doc_id") not in doc_ids:
                    continue
                phase = point_group(config, path, payload)
                if group is not None and phase != group:
                    continue
                if skipped < offset:
                    skipped += 1
                    continue
                row = {**payload, "Qdrant-ID": str(point.id), "Verarbeitung": phase}
                if vectors:
                    row["Vektor"] = point.vector
                rows.append(row)
                if len(rows) == limit:
                    break
            if next_cursor is None:
                break
            if next_cursor == cursor or not points:
                raise RuntimeError("Qdrant-Paginierung unvollständig.")
            cursor = next_cursor
    finally:
        if owned:
            client.close()
    frame = pd.DataFrame(rows)
    priority = [k for k in ("Qdrant-ID", "Verarbeitung", "path", "doc_id", "chunk_id", "generation", "areas", "chunk") if k in frame]
    return frame[priority + [k for k in frame if k not in priority]]


def show_parquet_preview(config, path, group=None, *, limit=10, offset=0):
    frame = parquet_preview(config, path, group, limit=limit, offset=offset)
    print(len(frame), "angezeigte Parquet-Zeilen")
    _show_table(frame, all_rows=True, max_colwidth=160)
    return frame


def show_qdrant_preview(config, path, group=None, *, limit=10, offset=0, vectors=False, client=None):
    frame = qdrant_preview(config, path, group, limit=limit, offset=offset, vectors=vectors, client=client)
    print(len(frame), "angezeigte Qdrant-Punkte")
    if frame.empty:
        print("Keine passenden Qdrant-Punkte auf dieser Seite vorhanden.")
    _show_table(frame, all_rows=True, max_colwidth=160)
    return frame


def show_record(frame, row=0):
    """Einen Datensatz der Vorschau als vollständiges JSON ausgeben."""
    if frame.empty:
        print("Keine Datensätze vorhanden.")
    elif not 0 <= row < len(frame):
        print("ZEILE ausserhalb der geladenen Vorschau.")
    else:
        print(json.dumps(frame.iloc[row].to_dict(), ensure_ascii=False, indent=2, default=str))
