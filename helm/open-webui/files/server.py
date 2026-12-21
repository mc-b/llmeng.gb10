"""Read-only MCP gateway for the existing KB. No chat model or JupyterLab dependency."""
import os
from functools import lru_cache
from kb_file_links import file_url as url, file_links
from search import hybrid_query, find_areas, resolve_scope
from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from qdrant_client import QdrantClient, models as m

COLLECTION = os.getenv('QDRANT_COLLECTION') or 'kb_chunks'
DENSE = os.getenv('DENSE_NAME') or 'dense'
SPARSE = os.getenv('SPARSE_NAME') or 'bm25'
client = QdrantClient(url=os.environ['QDRANT_URL'], api_key=os.getenv('QDRANT_API_KEY') or None, timeout=120)
server = FastMCP('KB', host='0.0.0.0', port=8000, stateless_http=True, json_response=True,
    instructions='Read-only KB. Use find_sources to discover source areas and file names, search for hybrid retrieval, scroll for exact filters, count for total points, schema for field discovery. Payload arrays match individual values. Never claim a search or one page is exhaustive. Use returned image URLs and Markdown.',
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True,
        allowed_hosts=os.environ.get('MCP_ALLOWED_HOSTS', 'kb-mcp:*,localhost:*,127.0.0.1:*').split(','), allowed_origins=[]))

# Only these functions access the database; no write tools are exposed.
def condition(key, value):
    if isinstance(value, list):
        if not value or not all(isinstance(v, str) for v in value):
            raise ValueError('Array filter requires a nonempty list of strings')
        return m.FieldCondition(key=key, match=m.MatchAny(any=value))
    if not isinstance(value, (str, int, bool)):
        raise ValueError('Use a string, integer, boolean or list of strings')
    return m.FieldCondition(key=key, match=m.MatchValue(value=value))

def make_filter(filters=None, any_of=None):
    must = [condition(k, v) for k, v in (filters or {}).items()]
    should = [condition(k, v) for k, v in (any_of or {}).items()]
    return m.Filter(must=must or None, should=should or None) if must or should else None

def result(point, include_chunk=True):
    payload = dict(point.payload or {})
    payload.pop('embedding_text', None)
    if not include_chunk:
        payload.pop('chunk', None)
    payload.update(file_links(payload))
    out = {'id': str(point.id), 'payload': payload}
    if hasattr(point, 'score'):
        out['score'] = point.score
    return out

@lru_cache(maxsize=1)
def encoders():
    from sentence_transformers import SentenceTransformer
    from fastembed import SparseTextEmbedding
    dense = SentenceTransformer(os.getenv('EMBED_MODEL') or 'BAAI/bge-m3', device='cpu')
    sparse = SparseTextEmbedding(model_name=os.getenv('BM25_MODEL') or 'Qdrant/bm25', cache_dir=os.getenv('FASTEMBED_CACHE_PATH') or None)
    info = client.get_collection(COLLECTION).config.params
    if DENSE not in info.vectors or info.vectors[DENSE].size != dense.get_sentence_embedding_dimension() or SPARSE not in (info.sparse_vectors or {}):
        raise RuntimeError('Collection and embedding configuration do not match')
    return dense, sparse

@server.tool()
def schema() -> dict:
    """List indexed Qdrant fields, vector configuration and important non-indexed fields."""
    info = client.get_collection(COLLECTION)
    return {'collection': COLLECTION, 'points_count': info.points_count,
            'vectors': info.config.params.model_dump(mode='json'),
            'indexed_fields': {k: v.model_dump(mode='json') for k,v in info.payload_schema.items()},
            'fields': {'areas':'relative source prefixes and virtual topics/<name>', 'record_type':'image, vehicle, vehicle_class, vehicle_event, table_row, pdf_text; absent on ordinary documents',
            'vehicle_classes':'canonical class labels', 'vehicle_numbers':'strings, exact vehicle numbers', 'railway':'railway identifier', 'scene_type':'prototype, model, unknown',
            'chunk_type':'e.g. code_symbol', 'call_names':'names called by a code symbol; use to find callers', 'call_sites':'outgoing calls of symbol/qualified_symbol',
            'path':'source path', 'image_path':'original image path', 'thumbnail_path':'preview path', 'original_caption':'caption', 'chunk':'source text',
            'inventory_kind':'collection_item etc.', 'in_collection':'J for owned entries', 'ports':'strings', 'resource_keys':'kind, name or Kind/name', 'language':'programming language'},
            'filter_semantics':'filters = AND; any_of = OR between fields; list of strings = any value within a field'}

@server.tool()
def find_sources(query: str, filters: dict | None = None, limit: int = 5) -> dict:
    """Find virtual topics (preferred for a topic name) or exact source areas by directory name or identifier; otherwise find candidate file names and titles. No embedding search. Use returned area as an exact areas filter in search. Results are bounded."""
    query = query.strip()
    if not query:
        raise ValueError('query must not be empty')
    limit = min(max(limit, 1), 50)
    f = make_filter(filters)
    found = find_areas(client, COLLECTION, query, f, limit)
    if found['areas']:
        return {**found, 'documents': [], 'document_search_performed': False}
    # Dateinamen und Titel nur bei fehlendem Verzeichnistreffer durchsuchen.
    text_filter = m.Filter(should=[m.FieldCondition(key=key, match=m.MatchText(text=query))
                                   for key in ('path', 'title')])
    combined = m.Filter(must=([f] if f is not None else []) + [text_filter])
    documents = {}
    offset = None
    scanned = 0
    while scanned < 5000 and len(documents) < limit:
        points, offset = client.scroll(collection_name=COLLECTION, scroll_filter=combined,
            limit=min(256, 5000-scanned), offset=offset,
            with_payload=['path', 'title', 'doc_id', 'areas'], with_vectors=False)
        scanned += len(points)
        for point in points:
            payload = point.payload or {}
            path = payload.get('path')
            if path and path not in documents and len(documents) < limit:
                documents[path] = {**payload, 'source_url': url(path)}
        if offset is None or not points:
            break
    return {**found, 'documents': list(documents.values()), 'document_search_performed': True,
            'document_search_exhaustive': False, 'scanned_points': scanned}


@server.tool()
def search(query: str, filters: dict | None = None, limit: int = 5, any_of: dict | None = None) -> dict:
    """Hybrid Dense/BM25 RRF search. Exact AND filters and optional OR fields. Use original query and canonical field values. Virtual topics and unique directory identifiers are resolved automatically; use find_sources for ambiguous names. Results are ranked, not exhaustive."""
    if not query.strip():
        raise ValueError('query must not be empty')
    limit = min(max(limit, 1), 30)
    f, area = resolve_scope(client, m, COLLECTION, query, make_filter(filters, any_of))
    dense, sparse = encoders()
    vector = dense.encode([query], normalize_embeddings=True, show_progress_bar=False)[0].tolist()
    sp = next(iter(sparse.embed([query])))
    hits = hybrid_query(client, m, COLLECTION, DENSE, SPARSE,
        {DENSE: vector, SPARSE: m.SparseVector(indices=sp.indices.tolist(), values=sp.values.tolist())}, f, limit, question=query)
    return {'points': [result(p) for p in hits.points], 'limit': limit, 'resolved_scope': area, 'exhaustive': False}

@server.tool()
def scroll(filters: dict | None = None, limit: int = 5, offset: str | int | None = None, any_of: dict | None = None, include_chunk: bool = True) -> dict:
    """Exact payload search without embeddings. To enumerate all records follow next_page_offset until null. Use count separately for total points."""
    limit = min(max(limit, 1), 50)
    points, next_offset = client.scroll(collection_name=COLLECTION, scroll_filter=make_filter(filters, any_of), limit=limit,
        offset=offset, with_payload=True, with_vectors=False)
    return {'points': [result(p, include_chunk) for p in points], 'next_page_offset': next_offset}

@server.tool()
def count(filters: dict | None = None, any_of: dict | None = None) -> dict:
    """Count matching Qdrant points exactly (not distinct documents or images)."""
    return {'count': client.count(collection_name=COLLECTION, count_filter=make_filter(filters, any_of), exact=True).count}

if __name__ == '__main__':
    # Modelle und Collection erst beim ersten Suchaufruf prüfen.
    server.run(transport='streamable-http')
