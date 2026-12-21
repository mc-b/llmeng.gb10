"""Markdown-Fragen, JSON und Open WebUI."""
import hashlib
import json
import os
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
import yaml

PUBLIC = [{'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'}]

def read_prompt(path):
    text = path.read_text(encoding='utf-8')
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != '---':
        raise ValueError(f'Frontmatter fehlt: {path}')
    end = next((i for i, line in enumerate(lines[1:], 1) if line.strip() == '---'), None)
    if end is None:
        raise ValueError(f'Frontmatter nicht abgeschlossen: {path}')
    data = yaml.safe_load(''.join(lines[1:end]))
    body = ''.join(lines[end+1:])
    if not isinstance(data, dict) or not data.get('command') or not data.get('name') or not body.strip():
        raise ValueError(f'Unvollständiger Prompt: {path}')
    return data, body.strip()

def metadata(prompt):
    return (prompt.get('meta') or {}).get('kb')

PROJECT = 'project'


def prompt_categories(config):
    if PROJECT in config.SOURCE_DIRS:
        raise ValueError('Die KB project kollidiert mit dem Export project.json des Hauptrepositorys.')
    return (*config.SOURCE_DIRS, PROJECT)


def prompt_paths(config, name):
    if name == PROJECT:
        yield from sorted(p for p in (config.PROJECT_ROOT / 'prompts').rglob('*.md') if p.name.lower() != 'readme.md')
        return
    if name not in config.SOURCE_DIRS:
        raise ValueError(f'Unbekannte KB: {name}')
    checkouts = [config.KB_ROOT / checkout for checkout in config.REPOSITORIES
                 if checkout.split('/')[0] == name]
    for checkout in checkouts:
        if not checkout.is_dir():
            raise FileNotFoundError(f'Checkout fehlt: {checkout}; zuerst 01-repositories ausführen')
        folder = checkout / 'prompts'
        yield from sorted(p for p in folder.rglob('*.md') if p.name.lower() != 'readme.md')


def collect_prompts(config, name, *, commands=None, allow_unknown_scope=False):
    entries = []
    commands = {} if commands is None else commands
    for path in prompt_paths(config, name):
        data, content = read_prompt(path)
        command = data['command']
        if command in commands:
            raise ValueError(f"Doppelter Command {command} in {commands[command]} und {path}")
        if not command.startswith('/') or any(c.isspace() for c in command):
            raise ValueError(f'Ungültiger Command: {command}')
        commands[command] = path
        meta = {k:v for k,v in data.items() if k not in {'command','name','tags','dataset'}}
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        if meta.get('original_content_sha256') and meta['original_content_sha256'] != content_hash:
            for field in ('question_id','question','training_prompt','original_content_sha256'):
                meta.pop(field, None)
        scope = meta.get('scope')
        kb = name
        scope_values = [scope] if isinstance(scope, str) else scope
        if scope is not None and (not isinstance(scope_values, list) or not scope_values or any(not isinstance(s, str) or not s or s.startswith('/') or any(p in ('', '.', '..') for p in s.split('/')) for s in scope_values)):
            raise ValueError(f'Ungültiger Prompt-Scope: {path}')
        if name == PROJECT and scope_values:
            kb = scope_values[0].split('/', 1)[0]
        if name != PROJECT and scope_values and not any(s == kb or s.startswith(kb + '/') for s in scope_values):
            raise ValueError(f'Prompt-Scope stimmt nicht mit der KB {name} überein: {path}')
        if scope_values and any(s.split('/', 1)[0] not in config.SOURCE_DIRS for s in scope_values):
            message = f'Unbekannte KB im Prompt-Scope {scope}: {path}'
            if name == PROJECT and allow_unknown_scope:
                print(f'[WARN] {message}; Prompt wird trotzdem importiert.', flush=True)
            else:
                raise ValueError(message)
        meta.update(kb=kb, content_sha256=content_hash)
        tags = list(dict.fromkeys([*data.get('tags', []), 'kb', kb, meta.get('type', 'knowledge')]))
        entries.append(dict(command=command, name=data['name'], content=content, tags=tags, meta={'kb':meta}))
    return entries


def write_prompts(config, name, entries):
    target = config.OUTPUT_ROOT / 'prompts' / (name + '.json')
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix('.tmp')
    tmp.write_text(json.dumps(entries, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    tmp.replace(target)
    return {'kb':name, 'count':len(entries), 'file':str(target)}


def export_all_prompts(config):
    # Validate all categories before replacing any existing JSON exports.
    commands = {}
    exports = {name: collect_prompts(config, name, commands=commands) for name in prompt_categories(config)}
    return [write_prompts(config, name, entries) for name, entries in exports.items()]


class OpenWebUI:
    def __init__(self, config):
        import requests

        self.url = config.OPEN_WEBUI_URL.rstrip('/')
        self.session = requests.Session()
        token = config.OPEN_WEBUI_API_KEY
        if not token:
            email, password = os.getenv('WEBUI_ADMIN_EMAIL'), os.getenv('WEBUI_ADMIN_PASSWORD')
            if not email or not password:
                raise ValueError('Open WebUI API-Key oder Administrator-Zugang fehlt')
            token = self.call('/api/v1/auths/signin', 'POST', {'email':email,'password':password})['token']
        self.session.headers['Authorization'] = 'Bearer ' + token
    def call(self, path, method='GET', data=None):
        response = self.session.request(method, self.url + path, json=data, timeout=120)
        if not response.ok:
            raise RuntimeError(f'Open WebUI: {method} {path}: HTTP {response.status_code}')
        return response.json()
    def list(self):
        result = self.call('/api/v1/prompts/')
        if not isinstance(result, list):
            raise ValueError('Unerwartetes Open-WebUI-Promptformat')
        return result

def import_prompts(config, *, api=None):
    entries = []
    commands = {}
    for name in prompt_categories(config):
        path = config.OUTPUT_ROOT / 'prompts' / (name + '.json')
        current = collect_prompts(config, name, commands=commands)
        if not path.is_file():
            raise FileNotFoundError(f'Prompt-Export fehlt: {path}; zuerst Export ausführen')
        exported = json.loads(path.read_text(encoding='utf-8'))
        if current != exported:
            raise ValueError(f'Prompt-Export nicht aktuell: {path}; zuerst Export ausführen')
        entries.extend(exported)
    if api is None:
        api = OpenWebUI(config)
    return sync_prompts(entries, api=api)


def import_project_prompts(project_root, *, api):
    """Importiert ausschliesslich die Markdown-Prompts des Hauptprojekts."""
    from repositories import load_source_config

    project_root = Path(project_root)
    if not (project_root / 'prompts').is_dir():
        raise FileNotFoundError(f'Prompt-Verzeichnis fehlt: {project_root / "prompts"}')
    repositories, _, websites = load_source_config(project_root / 'config/sources.yaml')
    source_dirs = tuple(dict.fromkeys(path.split('/')[0] for path in repositories)) + tuple(websites)
    config = SimpleNamespace(PROJECT_ROOT=project_root, SOURCE_DIRS=source_dirs)
    # Syntax und doppelte Commands bleiben Fehler. Noch nicht konfigurierte
    # Wissensbereiche verhindern den Import der Projekt-Prompts jedoch nicht.
    entries = collect_prompts(config, PROJECT, allow_unknown_scope=True)
    return sync_prompts(entries, api=api, protect_existing=True)


def sync_prompts(entries, *, api, protect_existing=False):
    """Gemeinsame API-Synchronisation für Notebook und Helm-Bootstrap."""
    items = api.list()
    if not isinstance(items, list):
        raise ValueError('Unerwartetes Open-WebUI-Promptformat')
    previous = {p['command']:p for p in items}
    if protect_existing:
        # Keine fremden oder nicht verwalteten Prompts überschreiben.
        for p in entries:
            old = previous.get(p['command'])
            if old is not None and (metadata(old) or {}).get('kb') != metadata(p).get('kb'):
                raise ValueError(f'Command gehört zu einem fremden oder nicht verwalteten Prompt: {p["command"]}')
    counts = dict(created=0, updated=0, unchanged=0)
    for p in entries:
        old = previous.get(p['command'])
        form = {**p, 'access_grants': PUBLIC}
        if old is None:
            api.call('/api/v1/prompts/create','POST',form); counts['created'] += 1
        elif any(old.get(k) != p[k] for k in ('name','content','tags','meta')):
            if metadata(old) and metadata(old).get('kb') != metadata(p).get('kb'):
                raise ValueError(f'Command gehört zu anderer KB: {p["command"]}')
            if protect_existing:
                # Bestehende Berechtigungen beibehalten; nur neue Prompts sind öffentlich lesbar.
                form['access_grants'] = old['access_grants']
            api.call('/api/v1/prompts/id/'+quote(str(old['id']),safe='')+'/update','POST',form); counts['updated'] += 1
        else:
            counts['unchanged'] += 1
    # Prüfe nicht nur die Commands, sondern auch die Metadaten nach dem Import.
    actual = {p['command']:p for p in api.list()}
    for p in entries:
        if p['command'] not in actual or metadata(actual[p['command']]) != metadata(p) or actual[p['command']].get('content') != p['content']:
            raise RuntimeError(f'Prompt-Metadaten nicht erhalten: {p["command"]}')
        if protect_existing and any(actual[p['command']].get(k) != p[k] for k in ('name', 'tags')):
            raise RuntimeError(f'Prompt-Name oder Tags nicht erhalten: {p["command"]}')
    return counts

def dataset_questions(config, scopes):
    items = OpenWebUI(config).list()
    result = []
    seen = set()
    for p in sorted(items, key=lambda p: (not bool((metadata(p) or {}).get('question_id')), p['command'])):
        meta = metadata(p)
        if not meta or meta.get('type') != 'knowledge':
            continue
        scope = meta.get('scope')
        scope_values = [scope] if isinstance(scope, str) else scope
        if not isinstance(scope_values, list) or not scope_values or any(not isinstance(v, str) or not v or not any(v == s or v.startswith(s + '/') for s in scopes) for v in scope_values):
            continue
        content = p['content'].strip()
        if hashlib.sha256(content.encode()).hexdigest() != meta.get('content_sha256'):
            raise ValueError(f'Prompt geändert, bitte Markdown aktualisieren und erneut importieren: {p["command"]}')
        q = meta.get('question') or content
        filters = meta.get('filters') or {}
        key = (tuple(sorted(set(scope_values))),q,json.dumps(filters,sort_keys=True))
        if key in seen:
            continue
        seen.add(key)
        identity = meta.get('question_id') or hashlib.sha256(json.dumps([p['command'],scope,q,filters],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        result.append(dict(id=identity, topic=meta.get('topic',p['command']), cell=meta.get('cell',1), scope=scope, question=q, filters=filters, prompt=meta.get('training_prompt') or q))
    return result

def reserved_questions_from_kb():
    from rag_core import load_config
    config = load_config()
    return [q.strip() for name in config.REPOSITORIES for path in sorted((config.KB_ROOT / name / 'scripts/reserved').glob('*.md')) if path.is_file() for q in path.read_text().splitlines() if q.strip()]
