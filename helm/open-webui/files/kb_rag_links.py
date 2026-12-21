"""Enrich native Open WebUI external Qdrant results at retrieval time.

The upstream retrieval, authorization, embedding, ranking and citation IDs
remain unchanged. Only the configured KB connection's metadata is enriched.
"""
import inspect
import os
from functools import wraps

from kb_file_links import file_links


def is_kb(connection, knowledge):
    external = (knowledge.meta or {}).get('external') or {}
    source = external.get('source') or {}
    config = source.get('config') or {}
    return (
        connection.get('provider') == 'qdrant'
        and (connection.get('endpoint') or '').rstrip('/') == os.getenv('QDRANT_URL', '').rstrip('/')
        and source.get('name') == os.getenv('QDRANT_COLLECTION')
        and config.get('content_field') == 'payload.chunk'
        and config.get('metadata_field') == 'payload'
    )


def enrich_results(result):
    """The external retrieval API returns rows of documents, metadatas and distances."""
    if not isinstance(result.get('metadatas'), list):
        raise RuntimeError('KB: Open WebUI external retrieval metadata format changed')
    rows = []
    for group in result['metadatas']:
        row = []
        for metadata in group:
            links = file_links(metadata)
            # url is the native external knowledge citation field.
            if links.get('source_url'):
                links['url'] = links['source_url']
            row.append({**metadata, **links})
        rows.append(row)
    return {**result, 'metadatas': rows}


def install(module):
    """Wrap the external retrieval entry point after Open WebUI loads it."""
    original = getattr(module, 'retrieve_external_knowledge_for_connection', None)
    if not inspect.iscoroutinefunction(original):
        raise RuntimeError('KB: Open WebUI external retrieval API incompatible')
    if getattr(original, '_kb_file_links', False):
        return
    signature = inspect.signature(original)
    if not {'connection', 'knowledge'} <= signature.parameters.keys():
        raise RuntimeError('KB: Open WebUI external retrieval parameters changed')

    @wraps(original)
    async def retrieve(*args, **kwargs):
        params = signature.bind(*args, **kwargs).arguments
        result = await original(*args, **kwargs)
        if is_kb(params['connection'], params['knowledge']):
            return enrich_results(result)
        return result

    retrieve._kb_file_links = True
    module.retrieve_external_knowledge_for_connection = retrieve
    print('[OK] KB: native RAG file-link enrichment installed', flush=True)
