from dataclasses import dataclass
from pathlib import PurePosixPath

from .rag_core import timestamp
from .qdrant_api import collection_path, scroll_pages, standalone


@dataclass(frozen=True)
class Selection:
    root: str
    payload_filter: dict | None = None
    path_field: str | None = None
    path_prefixes: tuple = ()
    batch_size: int = 64


def normalized_path(value, root):
    path = PurePosixPath(value.replace('\\', '/'))
    root = PurePosixPath(str(root))
    if path.is_absolute():
        try:
            path = path.relative_to(root)
        except ValueError:
            pass
    return path


def validate_selection(selection):
    if isinstance(selection.path_prefixes, str):
        raise ValueError('path_prefixes must be a tuple or list, not a string')
    if selection.batch_size < 1:
        raise ValueError('batch_size must be positive')
    if not selection.payload_filter and not selection.path_prefixes:
        raise ValueError('Define at least one filter')
    if bool(selection.path_field) != bool(selection.path_prefixes):
        raise ValueError('Set both selection.path_field and selection.path_prefixes')
    if any(not isinstance(p, str) or not p.strip() or normalized_path(p, selection.root) == PurePosixPath('.')
           for p in selection.path_prefixes):
        raise ValueError('Empty/root path prefix is not allowed')


def matches_path(point, selection):
    if not selection.path_prefixes:
        return True
    value = (point.get('payload') or {}).get(selection.path_field)
    values = value if isinstance(value, list) else [value]
    prefixes = tuple(normalized_path(p, selection.root) for p in selection.path_prefixes)
    for item in values:
        if not isinstance(item, str):
            continue
        path = normalized_path(item, selection.root)
        if any(path == prefix or prefix in path.parents for prefix in prefixes):
            return True
    return False


def selected_pages(client, collection, selection, vectors=False):
    for page in scroll_pages(client, collection, selection.payload_filter,
                             vectors=vectors and not selection.path_prefixes, limit=selection.batch_size):
        selected = [point for point in page if matches_path(point, selection)]
        if not selected:
            continue
        if vectors and selection.path_prefixes:
            ids = [point['id'] for point in selected]
            selected = client.request('POST', collection_path(collection) + '/points',
                                      json={'ids': ids, 'with_payload': True, 'with_vector': True})
            if set(ids) != {point['id'] for point in selected}:
                raise RuntimeError('Source changed while retrieving points')
            if not all(matches_path(point, selection) for point in selected):
                raise RuntimeError('Source payload changed while retrieving points')
        yield selected


def selection_preview(client, collection, selection):
    validate_selection(selection)
    samples = []
    count = 0
    if selection.path_prefixes:
        for page in selected_pages(client, collection, selection):
            count += len(page)
            samples.extend(page[:max(0, 5 - len(samples))])
    else:
        count = client.count(collection, selection.payload_filter)
        samples = next(scroll_pages(client, collection, selection.payload_filter, limit=5))
    print(f'Selected: {count:,} points')
    for point in samples:
        payload = point.get('payload') or {}
        print(point['id'], {key: str(value)[:120] for key, value in payload.items()})
    return count

def create_collection_body(info):
    config = info['config']
    params = config['params']
    body = {key: params[key] for key in ('vectors', 'sparse_vectors', 'on_disk_payload')
            if params.get(key) is not None}
    for key in ('hnsw_config', 'optimizer_config', 'wal_config', 'quantization_config'):
        if config.get(key) is not None:
            body['optimizers_config' if key == 'optimizer_config' else key] = config[key]
    # Single-node target. Do not copy distributed cluster topology.
    body.update(shard_number=1, replication_factor=1, write_consistency_factor=1)
    return body


def extract_points(source, target, source_collection, target_collection, selection):
    """Copy selected points into a new or existing compatible collection.

    Upsert preserves unrelated points and replaces matching IDs in the target.
    No source writes or deletes are performed. Run without concurrent writes.
    """
    validate_selection(selection)
    if source.url == target.url:
        raise ValueError('Source and target must be different instances')
    standalone(source)
    standalone(target)
    if source.version().split('.')[:2] != target.version().split('.')[:2]:
        raise ValueError('Use the same Qdrant major/minor version for extraction')
    if target_collection in target.aliases():
        raise ValueError(f'Target name is an alias: {target_collection}')
    exists = target_collection in target.collections()
    expected = (sum(len(page) for page in selected_pages(source, source_collection, selection))
                if selection.path_prefixes else source.count(source_collection, selection.payload_filter))
    if expected == 0:
        print('No points match the selection; target unchanged.')
        return
    source_info = source.info(source_collection)
    path = collection_path(target_collection)
    source_schema = source_info.get('payload_schema', {})
    if exists:
        target_info = target.info(target_collection)
        for key in ('vectors', 'sparse_vectors'):
            src = source_info['config']['params'].get(key) or {}
            dst = target_info['config']['params'].get(key) or {}
            if src != dst:
                raise ValueError(f'Incompatible target {key} configuration: {target_collection}')
        target_schema = target_info.get('payload_schema', {})
        for field in source_schema.keys() & target_schema.keys():
            src = source_schema[field].get('params') or source_schema[field]['data_type']
            dst = target_schema[field].get('params') or target_schema[field]['data_type']
            if src != dst:
                raise ValueError(f'Incompatible payload index: {field}')
        before = target.count(target_collection)
        print(f'Using existing collection: {target_collection} ({before:,} points)')
    else:
        target.request('PUT', path, json=create_collection_body(source_info))
        target_schema = {}
        before = 0
        print(f'Created collection: {target_collection}')
    for field, schema in source_schema.items():
        if field not in target_schema:
            target.request('PUT', path + '/index', params={'wait': 'true'},
                           json={'field_name': field, 'field_schema': schema.get('params') or schema['data_type']})
    copied = new = 0
    for page in selected_pages(source, source_collection, selection, vectors=True):
        points = [{'id': point['id'], 'payload': point.get('payload') or {},
                   'vector': point['vector']} for point in page]
        existing_count = 0
        if exists:
            existing = target.request('POST', path + '/points', json={
                'ids': [point['id'] for point in points],
                'with_payload': False, 'with_vector': False})
            existing_count = len(existing)
        target.request('PUT', path + '/points', params={'wait': 'true'}, json={'points': points})
        copied += len(points)
        new += len(points) - existing_count
        print(f'[{timestamp()}] {copied:,} / {expected:,} points', end='\r', flush=True)
    actual = target.count(target_collection)
    print(f'\nSelected: {expected:,}; copied: {copied:,}; new: {new:,}; updated: {copied-new:,}')
    print(f'Target: {before:,} -> {actual:,} points')
    if expected != copied or actual != before + new:
        raise RuntimeError('Point count mismatch; check concurrent writes and rerun if needed')
    print(f'[{timestamp()}] Copy complete:', target.url, target_collection)


def export_selected(client, collection, match, output, *, batch_size=64):
    """Write selected points including their original IDs, payloads and vectors, in JSONL."""
    import json
    total = 0
    # Read payloads first; retrieve vectors only for matching pages.
    for page in scroll_pages(client, collection, vectors=False, limit=batch_size,
                             payload=["path", "areas", "document_url"]):
        ids = [p['id'] for p in page if match(p.get('payload') or {})]
        if not ids:
            continue
        points = client.request('POST', collection_path(collection) + '/points', json={
            'ids': ids, 'with_payload': True, 'with_vector': True})
        if len(points) != len(ids) or {p['id'] for p in points} != set(ids):
            raise RuntimeError('Quelle während des Exports geändert.')
        for point in points:
            if not match(point.get('payload') or {}) or point.get('vector') is None:
                raise RuntimeError('Quelle während des Exports geändert oder Vektor fehlt.')
            item = {key: point[key] for key in ('id', 'payload', 'vector')}
            output.write(json.dumps(item, ensure_ascii=False, allow_nan=False) + '\n')
            total += 1
        print(f'[{timestamp()}] {total:,} Punkte exportiert', end='\r', flush=True)
    return total


def check_target_schema(target, collection, info):
    """Alle relevanten Kompatibilitätsprüfungen vor dem Löschen durchführen."""
    if collection in target.aliases():
        raise ValueError(f'Zielname ist ein Alias: {collection}')
    if collection not in target.collections():
        return None
    current = target.info(collection)
    for key in ('vectors', 'sparse_vectors'):
        if (current['config']['params'].get(key) or {}) != (info['config']['params'].get(key) or {}):
            raise ValueError(f'Inkompatible {key}-Konfiguration in {collection}')
    original = info.get('payload_schema', {})
    existing = current.get('payload_schema', {})
    for field in original.keys() & existing.keys():
        if (original[field].get('params') or original[field]['data_type']) != (
                existing[field].get('params') or existing[field]['data_type']):
            raise ValueError(f'Inkompatibler Payload-Index: {field}')
    return current


def ensure_target_schema(target, collection, info, existing):
    path = collection_path(collection)
    if existing is None:
        target.request('PUT', path, json=create_collection_body(info))
    target_schema = (existing or {}).get('payload_schema', {})
    for field, schema in info.get('payload_schema', {}).items():
        if field not in target_schema:
            target.request('PUT', path + '/index', params={'wait': 'true'},
                           json={'field_name': field, 'field_schema': schema.get('params') or schema['data_type']})


def selected_ids(client, collection, match, *, batch_size=512):
    """IDs erst vollständig ermitteln, bevor Scope-Punkte gelöscht werden."""
    for page in scroll_pages(client, collection, vectors=False, limit=batch_size,
                             payload=["path", "areas", "document_url"]):
        for point in page:
            if match(point.get('payload') or {}):
                yield point['id']


def delete_selection(target, collection, ids, *, batch_size=512):
    path = collection_path(collection) + '/points/delete'
    for page in _batches(ids, batch_size):
        target.request('POST', path, params={'wait': 'true'}, json={'points': page})


def _batches(items, batch_size):
    page = []
    for item in items:
        page.append(item)
        if len(page) >= batch_size:
            yield page
            page = []
    if page:
        yield page


def import_selected(target, collection, points, *, batch_size=64):
    total = 0
    path = collection_path(collection) + '/points'
    for page in _batches(points, batch_size):
        target.request('PUT', path, params={'wait': 'true'}, json={'points': page})
        total += len(page)
        print(f'[{timestamp()}] {total:,} Punkte importiert', end='\r', flush=True)
    return total
