"""Umgebung, lokale Checkouts und lesende Kontrollen der RAG-Notebooks."""
from collections import Counter
import json
from pathlib import Path
import re
import subprocess


def environment(config):
    import requests
    import importlib.metadata as md
    import shutil

    for package in ('docling', 'pyarrow', 'qdrant-client', 'tree-sitter', 'torch',
                    'transformers', 'peft', 'fastembed'):
        try:
            print(package, md.version(package))
        except md.PackageNotFoundError:
            print(package, 'fehlt')
    for binary in ('git', 'git-lfs', 'tesseract'):
        print(binary, shutil.which(binary) or 'fehlt')
    try:
        import torch
        gpu = (f'{torch.cuda.get_device_name(0)} · CUDA {torch.version.cuda} · BF16 {torch.cuda.is_bf16_supported()}'
               if torch.cuda.is_available() else 'CUDA nicht verfügbar')
    except Exception as exc:
        gpu = f'GPU-Prüfung fehlgeschlagen ({exc})'
    services = {}
    qkey = {'api-key': config.QDRANT_API_KEY} if config.QDRANT_API_KEY else {}
    bearer = {'Authorization': 'Bearer ' + config.OPENAI_API_KEY} if config.OPENAI_API_KEY else {}
    for url, headers in ((config.QDRANT_URL.rstrip('/') + '/healthz', qkey),
                         (config.OPENAI_BASE_URL.rstrip('/') + '/models', bearer),
                         (config.OPEN_WEBUI_URL.rstrip('/') + '/health', {})):
        try:
            response = requests.get(url, headers=headers, timeout=10)
            status = f'HTTP {response.status_code}'
            if url.endswith('/models') and response.ok:
                models = [item['id'] for item in response.json()['data']]
                status += ' · ' + (', '.join(models) or 'keine Modelle')
                if config.OPENAI_MODEL not in models:
                    status += ' · konfiguriertes Modell fehlt'
            services[url] = status
        except (requests.RequestException, KeyError, TypeError, ValueError) as exc:
            services[url] = f'Prüfung fehlgeschlagen ({exc})'
    return gpu, services


def checkouts(config, report):
    print('Konfiguriert', len(config.REPOSITORIES), '· Lauf', dict(Counter(report.values())))
    for name in config.REPOSITORIES:
        path = config.KB_ROOT / name
        print('\nKategorie', name.split('/')[0], '· Checkout', path)
        print(report.get(name, 'Keine Synchronisation in diesem Lauf'))
        for alias, target in getattr(config, 'REPOSITORY_OPTIONS', {}).get(name, {}).get('include', {}).items():
            link = path / alias
            try:
                if link.is_symlink() and link.is_dir() and link.resolve() == Path(target).resolve():
                    status = 'verfügbar'
                elif link.is_symlink() or link.exists():
                    status = 'abweichend oder nicht verfügbar'
                else:
                    status = 'fehlt'
            except (OSError, RuntimeError):
                status = 'nicht prüfbar'
            print(f'Include · {link} -> {target} · {status}')
        url = config.REPOSITORIES[name]
        if url in ('', '-') or url.startswith('file:'):
            print('Lokale Quelle ·', 'verfügbar' if path.is_dir() else 'fehlt')
            continue
        if not (path / '.git').exists():
            print('Git-Checkout fehlt. Commit und LFS unbekannt.')
            continue
        def git(*args):
            return subprocess.check_output(['git', '--no-optional-locks', '-C', str(path), *args],
                                           text=True, stderr=subprocess.PIPE, timeout=60)
        try:
            print('Commit', git('rev-parse', '--verify', 'HEAD').strip())
            lines = git('lfs', 'ls-files', '--long').splitlines()
            full = sum(bool(re.match(r'^[0-9a-f]+ \* ', line)) for line in lines)
            print('Git LFS', len(lines), 'Dateien · lokal', full, '· nur Pointer', len(lines)-full)
        except (OSError, subprocess.SubprocessError) as exc:
            print('Git-Prüfung unvollständig', getattr(exc, 'stderr', None) or exc)


def query(config, run):
    from paths import resolve_path
    from rag_structure_search import location
    print('Index', config.QDRANT_URL, '/', config.QDRANT_COLLECTION)
    print('Frage', run.get('question', 'Suche noch nicht ausgeführt'))
    hits = run.get('hits', [])
    print('Hybride Treffer', len(hits))
    if hits:
        print('Erster Treffer', hits[0]['path'], '· Score', hits[0].get('score'))
    answer = run.get('answer', {})
    sources = answer.get('sources', [])
    print('Antwort', answer.get('answer') or 'Keine Antwort im Lauf gespeichert.')
    refs = re.findall(r'\[(\d+)\]', answer.get('answer') or '')
    number = next((int(x) for x in refs if 0 < int(x) <= len(sources)), 1)
    if sources:
        hit = sources[number-1]
        print(f'Beleg [{number}]', resolve_path(config, hit['path']), location(hit), '· Chunk', hit.get('chunk_id'))
        print(hit.get('chunk', '')[:600])
    elif hits:
        print('Keine Antwortquelle gespeichert. Suchtreffer', hits[0].get('chunk', '')[:400])
    else:
        print('Keine passenden Quellen gespeichert. Collection und Index aus 06 prüfen.')
    exact = run.get('exact')
    if exact is None:
        print('Exakte Strukturabfrage ausgelassen oder fehlgeschlagen.')
    else:
        print('Exakter Filter', exact['structure_field'], '=', exact['question'], '· Treffer', len(exact['sources']))
        if exact['sources']:
            first = exact['sources'][0]
            print(resolve_path(config, first['path']), location(first), first.get('resource_name') or '')


def cleanup(scan, preview, deleted, root, chunks, state, output, url, collection, scope):
    print('Quelle', root, '· Bereich', scope or 'alle Kategorien')
    print('Index', url, '/', collection, '· Parquet', chunks, '· Status', state)
    print('Löschprotokoll', output / 'cleanup/cleanup.jsonl')
    if preview is not None:
        print('Vorschau', preview)
    if deleted is None:
        print('Keine Löschung ausgeführt · entfernt 0')
    else:
        print('Entfernt', deleted['documents'], 'Quellen · Punkte', deleted['points'],
              '· Parquet', deleted['parquet'], '· Statusdateien', deleted['state'],
              '· Fehler', deleted['errors'], '· übersprungen', deleted['skipped'])
    try:
        remaining, total, invalid, example = scan()
    except Exception as exc:
        print('Bestand nicht prüfbar', exc)
        return
    counts = Counter(entry['status'] for entry in remaining.values())
    print('Verbleibende Pfade', total, '· davon verwaist', counts['missing'],
          '· geschützt', counts['protected'], '· zusätzlich ungültige Punkte (geschützt)', invalid)
    if remaining:
        path, entry = next(iter(remaining.items()))
        print('Beispiel', root / path, '·', entry['status'], entry['reason'])
    elif not total:
        print('Keine Einträge mit gültigem Pfad im geprüften Bereich.')
    else:
        print('Alle geprüften Quellpfade sind vorhanden. Beispiel', root / example)


def prompts_check(config, api, result):
    from prompts import metadata, prompt_categories, read_prompt
    print('Import', result if result is not None else 'kein abgeschlossener Import in diesem Kernel')
    print('Open WebUI', config.OPEN_WEBUI_URL.rstrip('/') + '/api/v1/prompts/')
    exported, files = {}, {}
    for category in prompt_categories(config):
        path = config.OUTPUT_ROOT / 'prompts' / (category + '.json')
        try:
            for item in json.loads(path.read_text(encoding='utf-8')):
                exported[item['command']] = (path, item)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print('Export fehlt oder ungültig', path, exc)
    folders = [config.KB_ROOT / name / 'prompts' for name in config.REPOSITORIES]
    folders.append(config.PROJECT_ROOT / 'prompts')
    for folder in folders:
        for path in sorted(folder.rglob('*.md')):
            try:
                data, content = read_prompt(path)
                files[data['command']] = path, content, data
            except (ValueError, OSError) as exc:
                print('Markdown nicht lesbar', path, exc)
    print('Commands aus Markdown', len(files), '· exportiert', len(exported))
    if not exported or not files:
        print('Keine gemeinsame Stichprobe. Geprüfte Verzeichnisse', config.OUTPUT_ROOT / 'prompts', *folders, sep='\n')
        return
    actual = None
    if api is not None or config.OPEN_WEBUI_API_KEY:
        try:
            if api is None:
                from prompts import OpenWebUI
                api = OpenWebUI(config)  # Vorhandener Schlüssel, kein Sign-in.
            actual = {item['command']: item for item in api.list()}
        except Exception as exc:
            print('Open WebUI nicht lesbar', exc)
    else:
        print('Keine bestehende Open-WebUI-Sitzung. Rücklesen ohne Anmeldung ausgelassen.')
    matched = 0
    errors = []
    for command, (path, item) in exported.items():
        meta = metadata(item) or {}
        if command not in files:
            errors.append((command, 'Markdown fehlt'))
            continue
        md, content, data = files[command]
        if content != item['content'] or data.get('scope') != meta.get('scope'):
            errors.append((command, 'Markdown weicht vom Export ab'))
        elif actual is not None:
            remote = actual.get(command)
            if remote is None or metadata(remote) != meta or remote.get('content') != content:
                errors.append((command, 'fehlt in Open WebUI oder weicht ab'))
            else:
                matched += 1
    common = sorted(exported.keys() & files.keys())
    if common:
        command = common[0]
        path, item = exported[command]
        print('Markdown', files[command][0], '· JSON', path)
        meta = metadata(item) or {}
        print('Command', command, '· Scope', meta.get('scope'))
        if actual is not None:
            print('Open WebUI', next((reason for key, reason in errors if key == command), 'Übereinstimmung'))
        print(item['content'][:350])
    if actual is not None:
        print('Rückleseprüfung', matched, 'von', len(exported), 'Commands mit gleichem Inhalt und gleichen KB-Metadaten')
    for error in errors[:5]:
        print(*error)

