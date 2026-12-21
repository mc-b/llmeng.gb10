"""Hybride Suche und Verzeichnissuche für MCP."""
import logging
import re
import time
import unicodedata
from collections import OrderedDict
from threading import Lock

LOG = logging.getLogger(__name__)
_CACHE = OrderedDict()
_LOCK = Lock()
_CACHE_SECONDS = 300
_MAX_AREAS = 100_000


def _normalize(value):
    return unicodedata.normalize('NFKC', value).casefold()


def _words(value):
    return re.findall(r'[^\W_]+', _normalize(value), flags=re.UNICODE)


def _identifiers(question):
    # Buchstaben-Zahlen-Bezeichner sowie ausgeschriebene Modul-/Kursnummern.
    # Reine Zahlen werden nicht als Verzeichnisbezeichner interpretiert.
    text = _normalize(question)
    found = set(re.findall(r'(?<![\w])([a-z]{1,12}[- ]?\d{2,}[a-z]?)(?![\w])', text))
    aliases = {re.sub(r'[- ]', '', value) for value in found}
    for match in re.finditer(r'\b(modul|module|kurs|course)\s+(\d{2,}[a-z]?)\b', text):
        word, number = match.groups()
        aliases.discard(word + number)
        aliases.add(word[0] + number)
    return aliases


def _component_ids(component):
    text = _normalize(component)
    ids = {re.sub(r'[- ]', '', value) for value in re.findall(
        r'(?<![\w])([a-z]{1,12}[- ]?\d{2,}[a-z]?)(?![\w])', text.replace('_', ' '))}
    for match in re.finditer(r'\b(modul|module|kurs|course)\s+(\d{2,}[a-z]?)\b', text.replace('_', ' ')):
        word, number = match.groups()
        ids.add(word[0] + number)
    return ids


def _areas(client, collection, filters=None):
    # Nur vorhandene Metadaten lesen; keine Vektoren oder Dokumenttexte laden.
    filter_key = filters.model_dump_json(exclude_none=True) if filters is not None else ''
    key = (client, collection, filter_key)
    with _LOCK:
        entry = _CACHE.get(key)
        if entry and time.monotonic() - entry[0] < _CACHE_SECONDS:
            _CACHE.move_to_end(key)
            return entry[1], entry[2]
    response = client.facet(collection_name=collection, key='areas',
                            facet_filter=filters, limit=_MAX_AREAS + 1, exact=True)
    hits = response.hits
    complete = len(hits) <= _MAX_AREAS
    values = [(hit.value, hit.count) for hit in hits[:_MAX_AREAS]
              if isinstance(hit.value, str) and hit.value]
    with _LOCK:
        _CACHE[key] = (time.monotonic(), values, complete)
        _CACHE.move_to_end(key)
        while len(_CACHE) > 8:
            _CACHE.popitem(last=False)
    return values, complete


def clear_area_cache():
    with _LOCK:
        _CACHE.clear()


def _topic_matches(areas, question):
    """Recognise configured virtual names/identifiers even without a number."""
    text = _normalize(question)
    ids = _identifiers(question)
    found = []
    for area, count in areas:
        if not area.startswith('topics/'):
            continue
        leaf = _normalize(area.split('/', 1)[1])
        if not leaf or '/' in leaf:
            continue
        literal = re.search(r'(?<![\w])' + re.escape(leaf) + r'(?![\w])', text)
        identifier = (re.fullmatch(r'[a-z]{1,12}[- ]?\d{2,}[a-z]?', leaf)
                      and re.sub(r'[- ]', '', leaf) in ids)
        if literal or identifier:
            found.append((area, count))
    return sorted(found, key=lambda item: (-item[1], item[0]))


def _exact_path(areas, question):
    # Eine explizit vollständig benannte Quelle bleibt ein physischer Scope.
    query = _normalize(question.strip().strip('/'))
    return [(area, count) for area, count in areas
            if '/' in query and _normalize(area) == query]


def _has_topic_filter(filters):
    if getattr(filters, 'key', None) == 'areas':
        match = getattr(filters, 'match', None)
        value = getattr(match, 'value', None)
        values = getattr(match, 'any', None) or []
        return any(isinstance(v, str) and v.startswith('topics/')
                   for v in [value, *values])
    for field in ('must', 'should'):
        conditions = getattr(filters, field, None) or []
        if not isinstance(conditions, list):
            conditions = [conditions]
        if any(_has_topic_filter(condition) for condition in conditions):
            return True
    return False


def _minimal_areas(values):
    # Ein Treffer im Elternverzeichnis umfasst bereits alle Unterverzeichnisse.
    selected = {}
    for area, count in sorted(values, key=lambda item: (item[0].count('/'), item[0])):
        parts = area.split('/')
        if any('/'.join(parts[:i]) in selected for i in range(1, len(parts))):
            continue
        selected[area] = count
    return sorted(selected.items(), key=lambda item: (-item[1], item[0]))


def find_areas(client, collection, query, filters=None, limit=20):
    areas, complete = _areas(client, collection, filters)
    query_words = set(_words(query))
    identifiers = _identifiers(query)
    exact = []
    lexical = []
    by_identifier = []
    normalized_query = _normalize(query.strip('/'))
    for area, count in areas:
        leaf = area.rsplit('/', 1)[-1]
        if normalized_query in (_normalize(area), _normalize(leaf)):
            exact.append((area, count))
        elif query_words and query_words <= set(_words(leaf)):
            lexical.append((area, count))
        if identifiers and identifiers <= _component_ids(leaf):
            by_identifier.append((area, count))
    # Vollständiger physischer Pfad ist explizit; bei Modul-/Themenname
    # dagegen zuerst den quellenübergreifenden virtuellen Bereich liefern.
    ranked = _exact_path(areas, query) or _topic_matches(areas, query)
    if not ranked:
        ranked = _minimal_areas(exact or lexical or by_identifier)
    return {'areas': [{'area': area, 'points': count} for area, count in ranked[:limit]],
            'complete': complete and len(ranked) <= limit,
            'matched_areas': len(ranked)}


def resolve_scope(client, models, collection, question, filters=None):
    # Explizite Dokument- und Verzeichnisfilter haben Vorrang.
    if filters is not None:
        for field in ('must', 'should'):
            conditions = getattr(filters, field, None) or []
            if not isinstance(conditions, list):
                conditions = [conditions]
            if any(getattr(c, 'key', '') in ('areas', 'path', 'doc_id', 'title') for c in conditions):
                return filters, None
    # Auch frei benannte Topics ohne Zahlen erkennen. Die Facets sind gecacht.
    try:
        areas, complete = _areas(client, collection, filters)
    except Exception:
        LOG.exception('Metadatensuche fehlgeschlagen; verwende Inhaltssuche ohne automatische Eingrenzung.')
        return filters, None
    if not complete:
        return filters, None
    matches = _exact_path(areas, question) or _topic_matches(areas, question)
    if not matches:
        ids = _identifiers(question)
        if len(ids) != 1:
            return filters, None
        matches = _minimal_areas([(area, count) for area, count in areas
                                   if not area.startswith('topics/')
                                   and ids <= _component_ids(area.rsplit('/', 1)[-1])])
        if len(matches) != 1:
            return filters, None
    names = [area for area, _ in matches]
    match = (models.MatchValue(value=names[0]) if len(names) == 1
             else models.MatchAny(any=names))
    condition = models.FieldCondition(key='areas', match=match)
    combined = models.Filter(must=([filters] if filters is not None else []) + [condition])
    scope = names[0] if len(names) == 1 else names
    LOG.info('Automatischer Suchbereich: %s', scope)
    return combined, scope


def hybrid_query(client, models, collection, dense_name, sparse_name, vectors, filters, limit, *, question=''):
    def query(selected, count):
        return client.query_points(collection_name=collection, prefetch=[
            models.Prefetch(query=vectors[dense_name], using=dense_name, filter=selected, limit=max(20, count * 4)),
            models.Prefetch(query=vectors[sparse_name], using=sparse_name, filter=selected, limit=max(20, count * 4))],
            query=models.FusionQuery(fusion=models.Fusion.RRF), limit=count, with_payload=True, with_vectors=False)

    response = query(filters, limit)
    # Nur bei Topic-Übersichten: nach Möglichkeit mindestens einen Treffer je
    # vorhandener Quellenkategorie liefern. Sonst bleibt die Rangfolge unverändert.
    if (not response.points or not _has_topic_filter(filters)
            or not re.search(r'\b(übersicht|uebersicht|überblick|ueberblick|zusammenfassung|alles|alle informationen)\b',
                             _normalize(question))):
        return response
    try:
        categories = client.facet(collection_name=collection, key='category',
                                  facet_filter=filters, limit=limit + 1, exact=True).hits
        values = [hit.value for hit in categories if isinstance(hit.value, str)]
        # Bei mehr Kategorien als Trefferplätzen keine Vollständigkeit vortäuschen.
        if len(values) <= 1 or len(values) > limit:
            return response
        by_category = {}
        for point in response.points:
            category = (point.payload or {}).get('category')
            if category in values:
                by_category.setdefault(category, point)
        for category in values:
            if category in by_category:
                continue
            condition = models.FieldCondition(key='category', match=models.MatchValue(value=category))
            selected = models.Filter(must=[filters, condition])
            hits = query(selected, 1).points
            if hits:
                by_category[category] = hits[0]
        # Originalrangfolge für die vorhandenen Treffer erhalten, fehlende
        # Kategorien reservieren, anschliessend restliche globale Treffer füllen.
        required = {point.id for point in by_category.values()}
        balanced = [point for point in response.points if point.id in required]
        seen = {point.id for point in balanced}
        for point in by_category.values():
            if point.id not in seen:
                balanced.append(point)
                seen.add(point.id)
        for point in response.points:
            if point.id not in seen and len(balanced) < limit:
                balanced.append(point)
                seen.add(point.id)
        response.points[:] = balanced[:limit]
    except Exception:
        LOG.exception('Quellenverteilung fehlgeschlagen; verwende ursprüngliche Treffer.')
    return response
