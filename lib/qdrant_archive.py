"""Dateibasierter Qdrant-Transfer: Vollsnapshots oder ersetzbare Scope-Archive."""
import hashlib
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid
from urllib.parse import quote

if __name__ == '__main__':
    # Projektinterne Module verwenden teilweise direkte Imports aus lib/.
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from kb_scope import matches_scope, resolve_scope
from .qdrant_api import collection_path, scroll_pages, standalone, HTTP_TIMEOUT
from .rag_core import timestamp

FORMAT = 'llmeng-qdrant-archive-v1'


def archive_path(config, scope):
    if scope is None:
        name = 'all'
    else:
        _, name = resolve_scope(config, scope)
    return Path(config.PROJECT_ROOT) / f'qdrant-{name}.tgz'


def _scope_match(config, prefixes):
    return lambda payload: matches_scope(config, prefixes, payload)


def _digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _file_entry(file, count):
    return dict(file=file.name, count=count, size=file.stat().st_size, sha256=_digest(file))


def _version(client, manifest):
    standalone(client)
    if manifest['mode'] != 'snapshots':
        return

    version = manifest['qdrant_version']
    actual = client.version()
    s = tuple(map(int, version.split('.')[:3]))
    t = tuple(map(int, actual.split('.')[:3]))
    if not (
        s[0] == t[0]
        and (t[1] == s[1] + 1 or (t[1] == s[1] and t[2] >= s[2]))
    ):
        raise ValueError(
            f'Inkompatible Snapshot-Version: {version} / {actual}'
        )


def download_snapshot(source, collection, local_file):
    """Create a collection snapshot, download and verify it; delete server copy."""
    path = collection_path(collection)
    expected = source.count(collection)
    snapshot = source.request('POST', path + '/snapshots', params={'wait': 'true'})
    snapshot_path = path + '/snapshots/' + quote(snapshot['name'], safe='')
    checksum = hashlib.sha256()
    try:
        with source.session.get(source.url + snapshot_path, stream=True, timeout=HTTP_TIMEOUT) as response:
            response.raise_for_status()
            with Path(local_file).open('wb') as output:
                for chunk in response.iter_content(8 * 1024 * 1024):
                    output.write(chunk)
                    checksum.update(chunk)
        if snapshot.get('checksum') and checksum.hexdigest() != snapshot['checksum'].lower():
            raise RuntimeError('Snapshot checksum mismatch')
        if snapshot.get('size') is not None and Path(local_file).stat().st_size != snapshot['size']:
            raise RuntimeError('Snapshot file size mismatch')
        if source.count(collection) != expected:
            raise RuntimeError(f'{collection}: point count changed during export')
        return expected
    finally:
        source.request('DELETE', snapshot_path, params={'wait': 'true'})


def restore_snapshot(target, collection, local_file, expected):
    """Restore a verified local snapshot to an absent collection."""
    path = collection_path(collection)
    command = ['curl', '--silent', '--show-error', '--fail-with-body', '--connect-timeout', '10',
               '-X', 'POST', '-F', f'snapshot=@{local_file}',
               target.url + path + '/snapshots/upload?priority=snapshot&wait=true']
    config = None
    if target.api_key:
        command[1:1] = ['--config', '-']
        config = 'header = ' + json.dumps('api-key: ' + target.api_key) + '\n'
    response = subprocess.run(command, input=config, text=True, capture_output=True)
    if response.returncode or json.loads(response.stdout).get('status') != 'ok':
        raise RuntimeError(f'Snapshot restore failed: {response.stderr} {response.stdout[:1000]}')
    actual = target.count(collection)
    if actual != expected:
        raise RuntimeError(f'{collection}: expected {expected}, restored {actual}')
    return actual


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


def export_preview(config, client, scope):
    standalone(client)
    if scope is None:
        names = client.collections()
        if not names:
            raise ValueError('Keine Collections vorhanden.')
        counts = {name: client.count(name) for name in names}
        for name, count in counts.items():
            print(f'{name}: {count:,} Punkte')
        return counts
    prefixes, _ = resolve_scope(config, scope)
    count = sum(1 for _ in selected_ids(client, config.QDRANT_COLLECTION, _scope_match(config, prefixes)))
    print('Scope:', scope, '· physische Präfixe:', ', '.join(prefixes))
    print(f'{config.QDRANT_COLLECTION}: {count:,} Punkte (Vereinigung)')
    return count


def export_archive(config, client, scope, archive, *, batch_size=64):
    """Ein TGZ, lokal geschrieben und geprüft; keine Zielinstanz nötig."""
    archive = Path(archive)
    archive.parent.mkdir(parents=True, exist_ok=True)
    standalone(client)
    manifest = dict(format=FORMAT, qdrant_version=client.version(), scope=scope,
                    mode='snapshots' if scope is None else 'points')
    with tempfile.TemporaryDirectory(prefix='qdrant-export-', dir=archive.parent) as tmp:
        work = Path(tmp)
        if scope is None:
            names = client.collections()
            if not names:
                raise ValueError('Keine Collections vorhanden.')
            entries = []
            for i, name in enumerate(names):
                file = work / f'collection-{i}.snapshot'
                count = download_snapshot(client, name, file)
                entries.append(dict(collection=name, **_file_entry(file, count)))
                print(f'{name}: {count:,} Punkte · Snapshot geprüft')
            manifest['collections'] = entries
            manifest['aliases'] = {a: c for a, c in client.aliases().items() if c in names}
            if set(names) != set(client.collections()):
                raise RuntimeError('Collections während des Exports geändert.')
        else:
            prefixes, _ = resolve_scope(config, scope)
            collection = config.QDRANT_COLLECTION
            info = client.info(collection)
            match = _scope_match(config, prefixes)
            expected = sum(1 for _ in selected_ids(client, collection, match))
            if not expected:
                raise ValueError('Scope enthält keine Punkte; kein Archiv geschrieben.')
            file = work / 'points.jsonl'
            with file.open('w', encoding='utf-8') as output:
                count = export_selected(client, collection, match, output, batch_size=batch_size)
            if count != expected or sum(1 for _ in selected_ids(client, collection, match)) != count:
                raise RuntimeError('Scope während des Exports geändert.')
            _validate_points(file, match, count)
            manifest.update(prefixes=list(prefixes), collection=collection, info={
                'config': info['config'], 'payload_schema': info.get('payload_schema', {})},
                points=_file_entry(file, count))
        (work / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2,
                                                       allow_nan=False) + '\n', encoding='utf-8')
        # Atomar ersetzen: eine frühere TGZ bleibt bei einem Fehler erhalten.
        provisional = work / 'archive.part'
        with tarfile.open(provisional, 'w:gz', compresslevel=3) as tar:
            tar.add(work / 'manifest.json', arcname='manifest.json', recursive=False)
            for file in sorted(work.iterdir()):
                if file.name not in (provisional.name, 'manifest.json'):
                    tar.add(file, arcname=file.name, recursive=False)
        read_archive(config, provisional, verify=True)
        os.replace(provisional, archive)
    print(f'\nExport fertig: {archive} ({archive.stat().st_size / 1024**2:,.1f} MiB)')
    return manifest


def _valid_name(value):
    return (isinstance(value, str) and bool(value) and value not in ('.', '..')
            and '/' not in value and '\\' not in value and '\x00' not in value)


def _entry(entry, filename):
    if (not isinstance(entry, dict) or entry.get('file') != filename
            or type(entry.get('size')) is not int or entry['size'] < 0
            or type(entry.get('count')) is not int or entry['count'] < 0
            or not isinstance(entry.get('sha256'), str) or len(entry['sha256']) != 64):
        raise ValueError(f'Ungültiger Archiveintrag: {filename}')


def _validate_manifest(config, manifest):
    if not isinstance(manifest, dict) or manifest.get('format') != FORMAT:
        raise ValueError('Unbekanntes Qdrant-Archivformat')
    version = manifest.get('qdrant_version')
    if not isinstance(version, str) or len(version.split('.')) < 2:
        raise ValueError('Qdrant-Version fehlt im Archiv')
    if manifest.get('mode') == 'points':
        scope = manifest.get('scope')
        if scope is None:
            raise ValueError('Scope fehlt im Punktarchiv')
        prefixes, _ = resolve_scope(config, scope)
        if list(prefixes) != manifest.get('prefixes'):
            raise ValueError('Archiv-Scope stimmt nicht mit der lokalen Quellen-/Topic-Konfiguration überein.')
        _entry(manifest.get('points'), 'points.jsonl')
        if not manifest['points']['count'] or not _valid_name(manifest.get('collection')):
            raise ValueError('Leere/ungültige Punktauswahl')
        # Prüft auch, ob alle notwendigen Collection-Felder vorhanden sind.
        body = create_collection_body(manifest['info'])
        if 'vectors' not in body and 'sparse_vectors' not in body:
            raise ValueError('Vektor-Konfiguration fehlt im Archiv')
        for schema in manifest['info'].get('payload_schema', {}).values():
            if not (schema.get('params') or schema.get('data_type')):
                raise ValueError('Ungültiger Payload-Index')
        return [manifest['points']]
    if manifest.get('mode') != 'snapshots' or manifest.get('scope') is not None:
        raise ValueError('Ungültiger Archivmodus')
    entries = manifest.get('collections')
    if not isinstance(entries, list) or not entries:
        raise ValueError('Keine Snapshots im Archiv')
    names = []
    for i, entry in enumerate(entries):
        _entry(entry, f'collection-{i}.snapshot')
        if not _valid_name(entry.get('collection')) or not entry['size']:
            raise ValueError('Ungültige Collection im Archiv')
        names.append(entry['collection'])
    if len(set(names)) != len(names):
        raise ValueError('Doppelte Collections im Archiv')
    aliases = manifest.get('aliases')
    if not isinstance(aliases, dict) or any(not _valid_name(a) or a in names or c not in names
                                            for a, c in aliases.items()):
        raise ValueError('Ungültige Aliasse im Archiv')
    return entries


def _points(file, match):
    with Path(file).open(encoding='utf-8') as stream:
        for line in stream:
            point = json.loads(line)
            if not isinstance(point, dict) or set(point) != {'id', 'payload', 'vector'}:
                raise ValueError('Ungültiger Punkt im Archiv')
            ident = point['id']
            if not (type(ident) is int and 0 <= ident < 2**64):
                if not isinstance(ident, str):
                    raise ValueError('Ungültige Punkt-ID')
                uuid.UUID(ident)
            if not isinstance(point['payload'], dict) or not match(point['payload']):
                raise ValueError('Punkt ausserhalb des Archiv-Scopes')
            if not isinstance(point['vector'], (dict, list)):
                raise ValueError('Ungültiger Vektor')
            yield point


def _validate_points(file, match, expected):
    ids = set()
    for point in _points(file, match):
        ident = point['id']
        ident = uuid.UUID(ident) if isinstance(ident, str) else ident
        if ident in ids:
            raise ValueError('Doppelte Punkt-ID im Archiv')
        ids.add(ident)
    if len(ids) != expected:
        raise ValueError('Punktzahl des Archivs stimmt nicht')


def read_archive(config, archive, work=None, *, verify=False):
    """Manifest zuerst, dann reguläre Dateien, Grössen und ggf. SHA256 prüfen.
    Bei Import wird vor dem ersten DELETE auch jede Punktzeile validiert.
    Nur feste Dateinamen werden geschrieben, niemals tar.extractall.
    """
    with gzip.open(archive, 'rb') as compressed:
        with tarfile.open(fileobj=compressed, mode='r|') as tar:
            member = tar.next()
            if (member is None or member.name != 'manifest.json' or not member.isfile()
                    or member.size > 16 * 1024**2):
                raise ValueError('Archiv-Manifest fehlt/ist zu gross')
            with tar.extractfile(member) as stream:
                manifest = json.load(stream)
            files = _validate_manifest(config, manifest)
            expected = {entry['file']: entry for entry in files}
            seen = set()
            while (member := tar.next()) is not None:
                name = member.name
                if not member.isfile() or name not in expected or name in seen:
                    raise ValueError(f'Unerwarteter Archiveintrag: {name}')
                seen.add(name)
                entry = expected[name]
                if member.size != entry['size']:
                    raise ValueError(f'Grösse stimmt nicht: {name}')
                if verify or work is not None:
                    checksum = hashlib.sha256()
                    with tar.extractfile(member) as stream:
                        output = (Path(work) / name).open('xb') if work is not None else None
                        try:
                            for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b''):
                                checksum.update(chunk)
                                if output is not None:
                                    output.write(chunk)
                        finally:
                            if output is not None:
                                output.close()
                    if checksum.hexdigest() != entry['sha256']:
                        raise ValueError(f'Prüfsumme stimmt nicht: {name}')
            if seen != expected.keys():
                raise ValueError('Fehlende Archiveinträge')
        while compressed.read(1024 * 1024):
            pass  # Bis zum Gzip-Ende inkl. CRC-/Längenprüfung.
    if work is not None and manifest['mode'] == 'points':
        match = _scope_match(config, tuple(manifest['prefixes']))
        _validate_points(Path(work) / 'points.jsonl', match, manifest['points']['count'])
    return manifest


def _snapshot_preflight(client, manifest):
    names = {entry['collection'] for entry in manifest['collections']}
    existing = set(client.collections())
    aliases = client.aliases()
    if names & aliases.keys():
        raise ValueError('Ein Collection-Name aus dem Archiv ist im Ziel ein Alias.')
    for alias, collection in manifest['aliases'].items():
        if alias in existing or (alias in aliases and aliases[alias] not in names):
            raise ValueError(f'Alias-Konflikt im Ziel: {alias}')
    return names & existing


def import_preview(config, client, archive):
    manifest = read_archive(config, archive)
    _version(client, manifest)
    print('Archiv:', archive, '· Modus:', manifest['mode'], '· Scope:', manifest['scope'])
    if manifest['mode'] == 'snapshots':
        conflicts = _snapshot_preflight(client, manifest)
        for entry in manifest['collections']:
            name = entry['collection']
            before = client.count(name) if name in conflicts else 0
            print(f'{name}: {before:,} bestehende Punkte -> {entry["count"]:,} Punkte aus Snapshot')
        print('Zu ersetzende Collections:', ', '.join(sorted(conflicts)) or 'keine')
    else:
        name = config.QDRANT_COLLECTION
        existing = check_target_schema(client, name, manifest['info'])
        match = _scope_match(config, tuple(manifest['prefixes']))
        count = sum(1 for _ in selected_ids(client, name, match)) if existing is not None else 0
        print(f'{name}: {count:,} bestehende Scope-Punkte werden gelöscht; '
              f'{manifest["points"]["count"]:,} Punkte werden importiert.')
        print('Physische Präfixe:', ', '.join(manifest['prefixes']))
    print('Noch keine Daten geändert. Vollständige Prüfsummenprüfung erfolgt vor dem Import.')
    return manifest


def import_archive(config, client, archive, *, confirm=False, batch_size=64):
    """Validiert vollständig vor dem ersten DELETE; ersetzt die exportierten Scopes."""
    if confirm is not True:
        raise ValueError('Import mit confirm=True ausdrücklich bestätigen.')
    archive = Path(archive)
    with tempfile.TemporaryDirectory(prefix='qdrant-import-', dir=archive.parent) as tmp:
        work = Path(tmp)
        manifest = read_archive(config, archive, work)
        _version(client, manifest)
        if manifest['mode'] == 'snapshots':
            conflicts = _snapshot_preflight(client, manifest)
            if not shutil.which('curl'):
                raise RuntimeError('curl fehlt; keine Collection geändert.')
            total = 0
            for entry in manifest['collections']:
                name = entry['collection']
                if name in conflicts:
                    client.request('DELETE', collection_path(name), params={'timeout': 120})
                total += restore_snapshot(client, name, work / entry['file'], entry['count'])
            aliases = client.aliases()
            actions = [{'create_alias': {'collection_name': c, 'alias_name': a}}
                       for a, c in manifest['aliases'].items() if aliases.get(a) != c]
            if actions:
                client.request('POST', '/collections/aliases', json={'actions': actions})
            if any(client.aliases().get(a) != c for a, c in manifest['aliases'].items()):
                raise RuntimeError('Alias-Kontrolle fehlgeschlagen.')
            print(f'Import fertig: {total:,} Punkte in {len(manifest["collections"])} Collections')
            return total

        collection = config.QDRANT_COLLECTION
        match = _scope_match(config, tuple(manifest['prefixes']))
        existing = check_target_schema(client, collection, manifest['info'])
        before = client.count(collection) if existing is not None else 0
        # Alle IDs sammeln, bevor gelöscht wird; keine Offset-Pagination über
        # gleichzeitig gelöschte Qdrant-Punkte.
        ids = list(selected_ids(client, collection, match)) if existing is not None else []
        ensure_target_schema(client, collection, manifest['info'], existing)
        delete_selection(client, collection, ids)
        if (client.count(collection) != before - len(ids)
                or any(True for _ in selected_ids(client, collection, match))):
            raise RuntimeError('Scope-Löschung nicht vollständig; Import abgebrochen.')
        expected = manifest['points']['count']
        copied = import_selected(client, collection, _points(work / 'points.jsonl', match), batch_size=batch_size)
        actual = sum(1 for _ in selected_ids(client, collection, match))
        if copied != expected or actual != expected or client.count(collection) != before - len(ids) + expected:
            raise RuntimeError('Punktzahl stimmt nach Import nicht; keine parallelen Schreibzugriffe zulassen.')
        print(f'\nImport fertig: {len(ids):,} Scope-Punkte gelöscht, {copied:,} importiert und geprüft.')
        return copied


def main(argv=None):
    """CLI für den Qdrant-Transfer ohne JupyterLab oder Kubernetes-Zugriff."""
    import argparse

    parser = argparse.ArgumentParser(
        description='Qdrant-Archive (.tgz) exportieren und importieren.',
        epilog='Import ersetzt die im Archiv enthaltenen Collections bzw. Scopes.')
    commands = parser.add_subparsers(dest='command', required=True)

    for command, help_text in (
        ('import', 'Archiv importieren und vorhandene Archiv-Scopes/Collections ersetzen'),
        ('export', 'Archiv exportieren (ohne Scope: alle Collections)'),
    ):
        sub = commands.add_parser(command, help=help_text, description=help_text)
        sub.add_argument('archive', type=Path, help='Pfad zur lokalen TGZ-Datei')
        sub.add_argument('--url', help='Qdrant-HTTP-URL (Standard: Projektkonfiguration)')
        if command == 'export':
            sub.add_argument('--scope', nargs='+', metavar='SCOPE',
                             help='Ein oder mehrere physische Pfade oder topics/<name>')

    args = parser.parse_args(argv)

    from .qdrant_api import Qdrant
    from .rag_core import load_config

    config = load_config()
    client = Qdrant(args.url or config.QDRANT_URL, config.QDRANT_API_KEY)
    archive = args.archive.expanduser().resolve()

    print('Qdrant:', client.url, flush=True)
    print('Archiv:', archive, flush=True)

    if args.command == 'import':
        import_archive(config, client, archive, confirm=True,
                       batch_size=config.UPSERT_BATCH_SIZE)
    else:
        scope = args.scope[0] if args.scope and len(args.scope) == 1 else args.scope
        export_archive(config, client, scope, archive,
                       batch_size=config.UPSERT_BATCH_SIZE)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
