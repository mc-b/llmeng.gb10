from pathlib import Path
from urllib.parse import quote
import re
import yaml

MARKER = '<!-- Verwaltet durch llmeng.gb10 Helm-Skills -->'
PUBLIC = [{'principal_type': 'anyone', 'principal_id': '*', 'permission': 'read'}]

def import_skills(directory, api):
    entries = []
    seen = set()
    for path in sorted(Path(directory).rglob('SKILL.md')):
        text = path.read_text(encoding='utf-8')
        parts = text.split('---', 2)
        if len(parts) != 3 or parts[0].strip():
            raise ValueError(f'Ungültiges Frontmatter: {path}')
        meta = yaml.safe_load(parts[1])
        slug = meta['name']
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug) or slug != path.parent.name:
            raise ValueError(f'Ungültige Skill-ID: {path}')
        if not meta.get('description') or MARKER not in text:
            raise ValueError(f'Beschreibung oder Kennzeichnung fehlt: {path}')
        if slug in seen:
            raise ValueError(f'Skill-ID mehrfach vorhanden: {slug}')
        seen.add(slug)
        entries.append((slug, meta['description'], text))
    if not entries:
        raise ValueError(f'Keine Skills in {directory}')
    existing = api('/api/v1/skills/')
    if not isinstance(existing, list):
        raise ValueError('Unerwartete Skills-Antwort')
    known = {s['id']: s for s in existing}
    counts = dict(created=0, updated=0, unchanged=0)
    for slug, description, content in entries:
        old = api('/api/v1/skills/id/' + quote(slug, safe='')) if slug in known else None
        if old and MARKER not in old.get('content', ''):
            raise ValueError(f'Skill-ID bereits anderweitig verwendet: {slug}')
        form = {'id': slug, 'name': slug, 'description': description, 'content': content,
                'meta': old.get('meta', {}) if old else {'tags': []},
                'is_active': old.get('is_active', True) if old else True,
                'access_grants': old.get('access_grants', []) if old else PUBLIC,
                'files': [{'path': 'SKILL.md', 'content': content}]}
        if old and old.get('version_id'):
            form['expected_version_id'] = old['version_id']
        if old is None:
            api('/api/v1/skills/create', 'POST', form)
            counts['created'] += 1
        elif any(old.get(k) != form[k] for k in ('name', 'description', 'content')):
            api('/api/v1/skills/id/' + quote(slug, safe='') + '/update', 'POST', form)
            counts['updated'] += 1
        else:
            counts['unchanged'] += 1
    return counts
