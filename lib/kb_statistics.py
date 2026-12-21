"""Kompakte Offline-Statistik für die bestehenden RAG- und Qdrant-JSONL-Logs."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from html import escape
from math import isfinite
import json
from pathlib import Path, PurePosixPath
from statistics import median

import pandas as pd

_CONFIG_EXTENSIONS = {'.yaml', '.yml', '.json', '.xml', '.xsd'}
_ORDER = ('Dokumente', 'Sourcecode', 'Images', 'Spezial', 'Struktur unklar', 'RAG total', 'Qdrant')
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
    from rag_topics import load_topics, source_paths
    scopes = [scope] if isinstance(scope, str) else scope
    if not isinstance(scopes, (list, tuple)) or not scopes:
        raise ValueError('scope muss None, ein relativer Pfad oder eine nicht leere Liste sein.')
    topics = load_topics(config) if any(isinstance(s, str) and
                                       (s == 'topics' or s.startswith('topics/')) for s in scopes) else {}
    prefixes = []
    for item in scopes:
        if not isinstance(item, str) or not item or '\\' in item or any(
                part in ('', '.', '..') for part in item.split('/')):
            raise ValueError(f'Ungültiger Scope: {item!r}')
        if item == 'topics':
            if not topics:
                raise ValueError('Keine Topics konfiguriert.')
            prefixes.extend(p for paths in topics.values() for p in paths)
        elif item.startswith('topics/'):
            name = item.split('/', 1)[1].casefold()
            if name not in topics:
                raise ValueError(f'Unbekanntes Topic: {item}')
            prefixes.extend(topics[name])
        else:
            prefixes.append(item)
    prefixes = tuple(dict.fromkeys(prefixes))
    if any(p.split('/')[0] not in config.SOURCE_DIRS for p in prefixes):
        raise ValueError(f'Unbekannte Quelle im Scope: {prefixes}')
    def matches(path):
        if not path:
            return False
        # URL-Pfade bei Webquellen werden aus dem lokalen Crawler-Manifest aufgelöst.
        # Direkte Treffer benötigen keinen Manifestzugriff.
        def within(candidate):
            return any(candidate == p or candidate.startswith(p + '/') for p in prefixes)
        if within(path):
            return True
        if not any(p.startswith(path.split('/', 1)[0] + '/') for p in prefixes):
            return False
        return any(within(candidate) for candidate in source_paths(config, {'path': path}))
    return matches


def _classify(status, qdrant, path):
    """Return report label, event kind and independent timing activity."""
    if qdrant:
        kind = {'INDEXED': 'success', 'ERROR': 'error'}.get(status)
        return ('Qdrant', kind, 'index') if kind else (None, None, None)
    if status in ('PREPARED', 'ERROR'):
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
                return 'Dokumente', kind, 'config'
            if ext:
                return 'Sourcecode', kind, 'source'
            # Old directory-level error logs have no identifiable file type.
            return 'Struktur unklar', kind, 'unknown_structure'
    if status.startswith('MEDIA_'):
        kind = {'MEDIA_PREPARED': 'success', 'MEDIA_ERROR': 'error',
                'MEDIA_VISION_ERROR': 'partial_error', 'MEDIA_WARNING': 'info'}.get(status)
        if kind:
            return 'Images', kind, 'images'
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
    stages = tuple(stage for stage in _ORDER if stage != 'RAG total')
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
                stage, kind, activity = _classify(status, qdrant, path)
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

    if not qdrant and stats:
        total = _Stats()
        for item in stats.values():
            total.merge(item)
        stats['RAG total'] = total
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
    """Eine kompakte Tabelle und ein Laufzeitdiagramm ohne zusätzliche Pakete."""
    from IPython.display import HTML, display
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

    detail = report.drop(index='RAG total', errors='ignore')
    finite = detail.Dauer_s.dropna()
    if not finite.empty:
        max_seconds = max(float(finite.max()), 1)
        bars = []
        for name, row in detail.iterrows():
            value = row.Dauer_s
            width = 0 if pd.isna(value) else 100 * float(value) / max_seconds
            bars.append(
                '<div style="display:flex;align-items:center;gap:12px;margin:6px 0">'
                f'<span style="width:110px">{escape(name)}</span>'
                '<div style="height:18px;flex:1;background:#8882;border-radius:3px">'
                f'<div style="width:{width:.2f}%;height:100%;background:#5786c2;border-radius:3px"></div></div>'
                f'<span style="width:92px;text-align:right">{duration(value)}</span></div>')
        display(HTML('<div style="max-width:680px;margin:10px 0"><b>Geschätzte Laufzeit (h:mm:ss)</b>'
                     + ''.join(bars) + '</div>'))

    print('Dateien = protokollierte Bearbeitungen (Wiederholungen zählen); Fehler = Meldungen.')
    print('Zeitbasis = verwendbare Zeitintervalle / Bearbeitungen; RAG total zählt parallele Zeiten nur einmal.')
    limits = {stage: frame.attrs['gap_minutes'][stage] for frame in frames
              for stage in frame.index if stage != 'RAG total'}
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
        if 'Chunks_unbekannt' in frame and frame.drop(index='RAG total', errors='ignore').Chunks_unbekannt.sum():
            print(Path(meta['logfile']).name + ': Chunkzahlen bei einzelnen Bearbeitungen fehlen.')
    return report
