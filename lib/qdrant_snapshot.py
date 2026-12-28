import hashlib
import json
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote

from .rag_core import timestamp
from .qdrant_api import collection_path, standalone, HTTP_TIMEOUT

def snapshot_copy(source, target, collections=None, *, snapshot_dir, copy_aliases=True,
                  allow_overwrite=False, keep_snapshots=False):
    snapshot_dir = Path(snapshot_dir)
    standalone(source)
    standalone(target)
    if source.url == target.url:
        raise ValueError('Source and target must be different instances')
    source_version, target_version = source.version(), target.version()
    if source_version.split('.')[:2] != target_version.split('.')[:2]:
        raise ValueError(f'Incompatible versions: {source_version} / {target_version}')

    source_names = source.collections()
    names = list(dict.fromkeys(source_names if collections is None else collections))
    if not names or not set(names) <= set(source_names):
        raise ValueError(f'Invalid collection selection: {names}')
    target_names = set(target.collections())
    target_aliases = target.aliases()
    conflicts = set(names) & target_names
    if set(names) & target_aliases.keys():
        raise ValueError('A destination collection name is already an alias')
    if conflicts and not allow_overwrite:
        raise ValueError(f'Existing target collections: {sorted(conflicts)}')
    if conflicts:
        # Explicit interactive confirmation guards against accidental overwrite.
        if input(f'Overwrite {sorted(conflicts)} on {target.url}? Enter target URL: ') != target.url:
            raise ValueError('Overwrite cancelled')

    aliases = {a: c for a, c in source.aliases().items() if c in names} if copy_aliases else {}
    for alias, collection in aliases.items():
        if alias in target_names or alias in names:
            raise ValueError(f'Alias conflicts with target collection: {alias}')
        if alias in target_aliases and target_aliases[alias] != collection:
            raise ValueError(f'Alias already points to another collection: {alias}')

    snapshot_dir.mkdir(parents=True, exist_ok=True)
    for collection in names:
        path = collection_path(collection)
        expected = source.count(collection)
        snapshot = source.request('POST', path + '/snapshots', params={'wait': 'true'})
        snapshot_path = path + '/snapshots/' + quote(snapshot['name'], safe='')
        work_dir = Path(tempfile.mkdtemp(prefix='copy-', dir=snapshot_dir))
        local_file = work_dir / 'collection.snapshot'
        print(f'[{timestamp()}] {collection}: snapshot {snapshot["name"]}, local file {local_file}', flush=True)

        checksum = hashlib.sha256()
        with source.session.get(source.url + snapshot_path, stream=True, timeout=HTTP_TIMEOUT) as response:
            response.raise_for_status()
            with local_file.open('wb') as output:
                for chunk in response.iter_content(8 * 1024 * 1024):
                    output.write(chunk)
                    checksum.update(chunk)
        if snapshot.get('checksum') and checksum.hexdigest() != snapshot['checksum'].lower():
            raise RuntimeError('Snapshot checksum mismatch')
        if snapshot.get('size') is not None and local_file.stat().st_size != snapshot['size']:
            raise RuntimeError('Snapshot file size mismatch')

        command = ['curl', '--silent', '--show-error', '--fail-with-body', '--connect-timeout', '10',
                   '-X', 'POST', '-F', f'snapshot=@{local_file}',
                   target.url + path + '/snapshots/upload?priority=snapshot&wait=true']
        if target.api_key:
            # Supply credentials via stdin, not in the process argument list.
            command[1:1] = ['--config', '-']
            config = 'header = ' + json.dumps('api-key: ' + target.api_key) + '\n'
        else:
            config = None
        response = subprocess.run(command, input=config, text=True, capture_output=True)
        if response.returncode:
            raise RuntimeError(f'Snapshot upload failed: {response.stderr} {response.stdout[:1000]}')
        if json.loads(response.stdout).get('status') != 'ok':
            raise RuntimeError(f'Snapshot restore failed: {response.stdout[:1000]}')
        actual = target.count(collection)
        if actual != expected or source.count(collection) != expected:
            raise RuntimeError(f'{collection}: count changed; expected {expected}, target {actual}. Check concurrent writes.')
        print(f'[{timestamp()}] {collection}: {actual:,} points verified', flush=True)
        if not keep_snapshots:
            source.request('DELETE', snapshot_path, params={'wait': 'true'})
            local_file.unlink()
            work_dir.rmdir()

    actions = [{'create_alias': {'collection_name': c, 'alias_name': a}}
               for a, c in aliases.items() if a not in target_aliases]
    if actions:
        target.request('POST', '/collections/aliases', json={'actions': actions})
    print(f'[{timestamp()}] Snapshot copy complete. Aliases:', target.aliases())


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
