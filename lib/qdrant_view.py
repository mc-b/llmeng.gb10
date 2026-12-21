from html import escape
from IPython.display import HTML, display
from .qdrant_api import scroll_pages


def overview(source, target):
    """Render live source and target collection sizes on a common scale."""
    data = []
    for label, client in [('Quelle', source), ('Ziel', target)]:
        try:
            version = client.version()
            counts = {name: client.count(name) for name in client.collections()}
            aliases = client.aliases()
            data.append((label, client.url, version, counts, aliases, None))
        except Exception as exc:
            data.append((label, client.url, None, {}, {}, str(exc)))
    scale = max((n for _, _, _, counts, _, _ in data for n in counts.values()), default=1) or 1
    panels = []
    for label, url, version, counts, aliases, error in data:
        heading = f'<b>{label}</b><br><code>{escape(url)}</code>'
        if error:
            body = f'<p style="color:#b45309">Nicht erreichbar / API-Fehler: {escape(error)}</p>'
        else:
            body = f'<p>Qdrant {escape(str(version))} · {len(counts)} Collections · <b>{sum(counts.values()):,} Points</b></p>'
            for name, count in sorted(counts.items()):
                color = '#3478a9' if label == 'Quelle' else '#27805a'
                body += (f'<div style="margin:8px 0"><b>{escape(name)}</b> · {count:,}'
                         f'<div style="height:12px;background:#b0b0b030;border-radius:3px">'
                         f'<div style="height:12px;width:{100*count/scale:.4f}%;background:{color};border-radius:3px"></div></div></div>')
            if not counts:
                body += '<p>Keine Collections vorhanden.</p>'
            if aliases:
                body += '<p>Aliases: ' + escape(', '.join(f'{a} → {c}' for a, c in aliases.items())) + '</p>'
        panels.append(f'<div style="flex:1;min-width:240px;padding:14px;border:1px solid #8886;border-radius:8px">{heading}{body}</div>')
    display(HTML('<div style="display:flex;flex-wrap:wrap;gap:12px">' + ''.join(panels) + '</div><small>Balken: Points pro Collection, gemeinsame Skala für Quelle und Ziel.</small>'))


def copy_status(source, target, pairs, selection=None):
    """Pro Collection die beiden Bestände und eine tatsächlich gewählte ID lesen."""
    from .qdrant_api import collection_path
    from .qdrant_extract import selected_pages
    names = set(target.collections())
    rows = []
    for src, dst in pairs:
        pages = (selected_pages(source, src, selection) if selection is not None
                 else scroll_pages(source, src, limit=1))
        sample = next(pages, [])
        pid = sample[0]['id'] if sample else None
        match = False
        if dst in names and pid is not None:
            points = target.request('POST', collection_path(dst) + '/points',
                                    json={'ids': [pid], 'with_payload': False, 'with_vector': False})
            match = any(point['id'] == pid for point in points)
        rows.append(dict(source=src, target=dst, source_count=source.count(src),
                         target_count=target.count(dst) if dst in names else 0,
                         point_id=pid, match=match))
    return rows


def run_copy(history, label, source, target, action, pair=None, selection=None):
    """Erfasst Vorher und Nachher genau um den Aufruf der gewählten Kopierart."""
    entry = dict(source=source.url, target=target.url, status='Kopie nicht gestartet')
    history[label] = entry
    try:
        pairs = [pair] if pair else [(name, name) for name in source.collections()]
        if not pairs:
            entry['status'] = 'Keine Collections in der Quelle.'
            print(entry['status'], source.url)
            return
        entry['before'] = copy_status(source, target, pairs, selection)
    except Exception as exc:
        entry['status'] = f'Quelle oder optionales Ziel nicht lesbar. Keine Kopie. {exc}'
        print(source.url, target.url, entry['status'])
        return
    try:
        action()
        entry['status'] = 'Kopieraufruf beendet'
    except Exception as exc:
        entry['status'] = f'Kopie nicht abgeschlossen. {exc}'
        print(entry['status'])
    try:
        entry['after'] = copy_status(source, target, pairs, selection)
    except Exception as exc:
        entry['status'] += f' · Nachkontrolle fehlgeschlagen. {exc}'
        print(entry['status'])


def show_copies(history, source, targets):
    if not history:
        print('Keine Kopierart ausgeführt. Quelle', source.url, '· optionale Ziele', *targets)
    for label, entry in history.items():
        print('\n', label, entry['source'], '→', entry['target'], '·', entry['status'])
        for phase, heading in [('before', 'Vorher'), ('after', 'Nachher')]:
            for row in entry.get(phase, []):
                print(heading, '· Quelle', row['source'], row['source_count'],
                      '· Ziel', row['target'], row['target_count'])
                if row['point_id'] is None:
                    print('Keine Quellpunkte für diese Auswahl.')
                else:
                    print('ID in beiden Instanzen' if row['match'] else 'ID fehlt im Ziel', row['point_id'])

