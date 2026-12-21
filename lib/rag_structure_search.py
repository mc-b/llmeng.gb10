"""Exact Qdrant payload queries; no embedding models, no LLM."""
from html import escape

FIELDS = {
    'symbol': ('symbol', 'qualified_symbol'),
    'command': ('commands',),
    'resource': ('resource_keys',),
    'ref': ('references',),
    'image': ('images',),
    'port': ('ports',),
    'section': ('heading_path',),
    'table': ('tables',),
    'key': ('object_keys',),
    'selector': ('selector_labels',),
    'pod_label': ('pod_labels',),
    'xsd_element': ('xsd_elements',),
    'xsd_attribute': ('xsd_attributes',),
    'xsd_type': ('xsd_types',),
    'xsd_type_ref': ('xsd_type_refs',),
    'xsd_enum': ('xsd_enumerations',),
    'xsd_schema_location': ('xsd_schema_locations',),
    'xsd_import': ('xsd_import_namespaces',),
}
PAYLOAD_INDEXES = tuple(sorted({key for fields in FIELDS.values() for key in fields} |
                               {'language', 'origin', 'namespace', 'resource_kind', 'cell_type'}))


class StructureSearch:
    def __init__(self, config, client=None):
        from qdrant_client import QdrantClient, models
        self.config, self.models = config, models
        self.client = client if client is not None else QdrantClient(
            url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=120)

    def find(self, field, value, category=None, scope=None, origin=None, language=None, namespace=None):
        if field not in FIELDS:
            raise ValueError(f'Unknown structure field: {field}')
        m = self.models
        def match(key, value):
            return m.FieldCondition(key=key, match=m.MatchValue(value=str(value)))
        must = [match(k, v) for k, v in (('category', category), ('areas', scope.strip('/') if scope else None),
                    ('origin', origin), ('language', language), ('namespace', namespace)) if v is not None]
        if field == 'symbol':
            must.append(match('chunk_type', 'code_symbol'))
        query = m.Filter(must=must, should=[match(key, value) for key in FIELDS[field]])
        hits, offset = [], None
        while True:
            points, offset = self.client.scroll(collection_name=self.config.QDRANT_COLLECTION,
                scroll_filter=query, offset=offset, limit=256, with_payload=True, with_vectors=False)
            hits.extend(point.payload for point in points if point.payload)
            if offset is None:
                break
        return sorted(hits, key=lambda h: (h.get('path',''), h.get('cell_index') or 0, h.get('start_line') or 0,
                                           h.get('chunk_id') or 0))


def structure_result(config, field, value, category=None, scope=None, origin=None, language=None, namespace=None, searcher=None):
    searcher = searcher or StructureSearch(config)
    hits = searcher.find(field, value, category, scope, origin, language, namespace)
    return dict(question=value, structure_field=field, sources=hits)


def location(hit):
    parts = []
    if hit.get('source_page') is not None:
        parts.append(f'Seite {hit["source_page"]}')
    if hit.get('analysis_status'):
        parts.append(hit['analysis_status'])
    if hit.get('cell_index') is not None:
        parts.append(f'Zelle {hit["cell_index"]}')
    if hit.get('block_index') is not None:
        parts.append(f'Codeblock {hit["block_index"]}')
    if hit.get('start_line') is not None:
        end = hit.get('end_line') or hit['start_line']
        parts.append(f'Zeilen {hit["start_line"]}–{end}')
    elif hit.get('block_start_line') is not None:
        parts.append(f'Codeblock ab Zeile {hit["block_start_line"]}')
    if hit.get('config_path'):
        parts.append(hit['config_path'])
    if hit.get('heading_path'):
        parts.append(' > '.join(hit['heading_path']))
    if hit.get('origin'):
        parts.append(hit['origin'])
    return ' · '.join(parts)


def display_structure_result(config, result, show_chunks=False):
    from IPython.display import HTML, display
    from rag_core import document_url
    hits = result['sources']
    print(f'{len(hits)} exakte Treffer: {result["structure_field"]} = {result["question"]!r}')
    lines = []
    for hit in hits:
        path = hit['path']
        url = escape(document_url(config, path, hit.get('source_page')), quote=True)
        title = hit.get('qualified_symbol') or ' / '.join(filter(None, (hit.get('resource_kind'), hit.get('resource_name')))) or hit.get('heading') or hit.get('chunk_type') or path
        details = []
        for key in ('namespace', 'references', 'images', 'ports', 'commands', 'tables', 'selector_labels', 'pod_labels',
                    'xsd_elements', 'xsd_attributes', 'xsd_types', 'xsd_type_refs', 'xsd_enumerations',
                    'xsd_schema_locations', 'xsd_import_namespaces', 'xsd_constraints'):
            value = hit.get(key)
            if value:
                details.append(f'{key}: ' + (', '.join(value) if isinstance(value,list) else str(value)))
        excerpt = str(hit.get('chunk') or '') if show_chunks else ''
        lines.append(f'<p><strong>{escape(title)}</strong> – <a href="{url}" target="_blank" rel="noopener">{escape(path)}</a><br>{escape(location(hit))}</p>' +
                     (f'<p>{escape(" · ".join(details))}</p>' if details else '') +
                     (f'<pre style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(excerpt)}</pre>' if excerpt else ''))
    if lines:
        display(HTML(''.join(lines)))
