"""Gespeicherte Datasets, Adapter und Messberichte ohne Modellaufruf prüfen."""
from collections import Counter
import json
from pathlib import Path
import re

from lora_dataset import rows, file_hash


def dataset(directory, pending=None):
    if pending and pending.is_dir():
        print('Letzter Entwurf wurde nicht veröffentlicht', pending)
        show_skips(pending / 'manifest.json')
    print('Veröffentlichter Stand', directory)
    show_skips(directory / 'manifest.json')
    for split in ('train', 'test'):
        path = directory / f'qa_{split}.jsonl'
        try:
            stream = rows(path)
            first = next(stream, None)
            if not first:
                print(path, '· leer · keine übernommenen Dialoge für diesen Teilbestand')
                continue
            print(path, '· Dialoge', 1 + sum(1 for _ in stream))
            print('Fragen-ID', first['question_id'])
            if split == 'train':
                for msg in first['messages']:
                    print(msg['role'], msg['content'])
                print('Erster Beleg', first['sources'][0])
            else:
                print('Testfrage', first['messages'][1]['content'])
        except (OSError, ValueError, IndexError, KeyError, TypeError) as exc:
            print('Kein lesbarer Dialog', path, exc)


def show_skips(path):
    try:
        manifest = json.loads(path.read_text(encoding='utf-8'))
        skipped = Counter(item['reason'] for item in manifest.get('skipped_questions', []))
        print(path, '· übersprungene Originalfragen', sum(skipped.values()), '· Gründe', dict(skipped))
    except (ValueError, OSError, KeyError) as exc:
        print('Manifest fehlt oder ungültig', path, exc)


def training(config, model):
    from lora_evaluation import adapter_test
    import pandas as pd
    from IPython.display import display
    table = []
    reference = None
    dataset_file = config.dataset_dir / 'manifest.json'
    print('Dataset-Manifest', dataset_file)
    smoke = config.adapter_dir / (config.adapter_name + '-smoke')
    print('Kurzer Trainingstest', smoke, '·', 'Manifest vorhanden' if (smoke / 'training_manifest.json').is_file()
          else 'ausgelassen oder nicht gespeichert')
    for epoch, name in zip(config.save_epochs, config.adapter_names):
        directory = config.adapter_dir / name
        record = {'Epoche': epoch, 'Adapterpfad': str(directory), 'Schritte': None, 'Loss': None}
        table.append(record)
        if not directory.exists():
            record['Prüfung'] = 'Training ausgelassen oder Epoche noch nicht gespeichert'
            continue
        try:
            manifest, test = adapter_test(config, name)
            expected = dict(adapter=name, epoch=epoch, model=model, dataset=config.dataset_version, smoke=False,
                            dataset_manifest_sha256=file_hash(dataset_file),
                            evaluation_questions_sha256=file_hash(config.dataset_dir / 'qa_test.jsonl'))
            bad = [key for key, value in expected.items() if manifest.get(key) != value]
            revision = manifest.get('revision')
            if not revision or (reference and revision != reference):
                bad.append('revision')
            if not bad:
                reference = revision
            for filename in ('adapter_config.json', 'adapter_model.safetensors'):
                file = directory / filename
                if not file.is_file() or not file.stat().st_size:
                    bad.append(filename)
            record.update(Schritte=manifest['steps'], Loss=manifest['training_loss'])
            record['Prüfung'] = ('Abweichung bei ' + ', '.join(bad) if bad else
                                 f'Manifest und Prüfsummen OK · {len(test)} Testfragen')
        except (KeyError, TypeError, OSError, ValueError) as exc:
            record['Prüfung'] = f'Prüfung fehlgeschlagen · {exc}'
    with pd.option_context('display.max_colwidth', None):
        display(pd.DataFrame(table))
    print('Gespeicherte Epochen mit Manifest',
          sum((Path(row['Adapterpfad']) / 'training_manifest.json').is_file() for row in table), 'von', len(table))


def report_file(folder, pattern, current):
    if current is not None:
        return current
    # Ältere Berichte enthalten UTC-Zeitstempel ohne Mikrosekunden.
    latest = max(folder.glob(pattern), key=lambda p: (p.parent.name if pattern.startswith('*/')
                 else p.name).split('Z', 1)[0], default=None)
    if latest is None:
        print('Kein Bericht vorhanden. Training oder Messung ausgelassen oder noch nicht abgeschlossen.', folder / pattern)
    else:
        print('Kein neuer Bericht in diesem Kernel. Letzter gespeicherter Stand')
    return latest


def source_paths(text):
    """Nummerierte Pfade aus dem Quellenverzeichnis der gespeicherten Antwort."""
    if '### Quellen' in text:
        text = text.rsplit('### Quellen', 1)[1]
    return {re.sub(r' \((?:Seite|Zelle|Zeile) \d+.*\)$', '', line.strip().strip(chr(96)))
            for line in re.findall(r'^[ \t]*(?:[-*] )?\[\d+\][ \t]+(.+)$', text, flags=re.M)}


def differences(row):
    expected, actual = source_paths(row['reference']), source_paths(row['answer'])
    issues = []
    if not row['answer'].strip():
        issues.append('leere Antwort')
    if row.get('finish_reason') == 'length':
        issues.append('Tokenlimit erreicht')
    if expected - actual:
        issues.append('fehlende Pfade ' + ', '.join(sorted(expected - actual)))
    if actual - expected:
        issues.append('zusätzliche Pfade ' + ', '.join(sorted(actual - expected)))
    return issues


def evaluation(config, base, current):
    path = report_file(config.root / 'evaluation' / config.adapter_name, '*.jsonl', current)
    if not path:
        return
    print('Bericht', path)
    try:
        data = list(rows(path))
        print('Antworten', len(data), '· Fragen', len({r['question_id'] for r in data}))
        groups = {}
        for row in data:
            key = (row['question_id'], row['question'], row['reference'])
            groups.setdefault(key, {})[row['model']] = row
        pair = next((g for g in groups.values() if base in g and set(g).intersection(config.adapter_names)), None)
        if pair is None:
            print('Keine gemeinsame Frage mit gleicher Sollantwort für Basis und Adapter im Bericht.')
            return
        print('Frage', pair[base]['question'], '\nSollantwort', pair[base]['reference'])
        for name in [base, *config.adapter_names]:
            if name not in pair:
                print('Keine Antwort gespeichert für', name)
                continue
            row = pair[name]
            print('\n', name, '· Textähnlichkeit', round(row['text_similarity'], 3))
            print(row['answer'])
            print('Quellenvergleich', ', '.join(sorted(source_paths(row['answer']))) or 'keine nummerierten Pfade')
            print(' · '.join(differences(row)) or 'Keine formale Abweichung erkannt.')
        bad = next((r for r in data if differences(r)), None)
        if bad:
            print('\nKonkreter Fehler oder Prüfhinweis', bad['model'], bad['question'])
            print(' · '.join(differences(bad)), '\nSoll', bad['reference'][:350], '\nIst', bad['answer'][:350])
        else:
            print('Keine leere oder abgeschnittene Antwort und keine abweichenden Quellenpfade gefunden.')
            weakest = min(data, key=lambda r: r['text_similarity'])
            if weakest['text_similarity'] < 1:
                print('Für die fachliche Prüfung · geringste Textähnlichkeit', weakest['model'], weakest['question'])
                print('Soll', weakest['reference'][:350], '\nIst', weakest['answer'][:350])
    except (OSError, KeyError, TypeError, ValueError) as exc:
        print('Bericht nicht auswertbar', path, exc)


def measurements(path, *, lora):
    import pandas as pd
    from IPython.display import display
    print('Bericht', path)
    try:
        frame = pd.read_csv(path)
        if frame.empty:
            print('Keine Messrunden in der Datei.')
            return
        groups = ['model', 'users'] if lora else ['endpoint', 'model', 'users']
        if not lora:
            frame['errors'] = (frame['error_rate'] * frame['users']).round().astype(int)
        report = frame.groupby(groups, as_index=False).agg(
            Runden=('round', 'size'), Anfragen=('users', 'sum'), Fehler=('errors', 'sum'),
            TTFT_p95_s=('ttft_p95', 'median'), Antwort_p95_s=('seconds_p95', 'median'),
            Token_pro_s=('output_tokens_per_second', 'median'),
            Durchsatzrunden=('output_tokens_per_second', 'count'))
        report['Fehlerrate_%'] = 100 * report.Fehler / report.Anfragen
        report = report.rename(columns={'model': 'Modell', 'users': 'Parallelität', 'endpoint': 'Endpunkt'})
        print('Median der Rundenwerte · Zeiten in Sekunden · Durchsatz nur für vollständige Runden')
        display(report.round(3))
    except (ValueError, OSError, TypeError, KeyError) as exc:
        print('Keine lesbare Messreihe', path, exc)


def lora_benchmark(config, current):
    path = report_file(config.root / 'benchmarks' / config.adapter_name, '*-summary.csv', current)
    if path:
        measurements(path, lora=True)
        raw = path.with_name(path.name.removesuffix('-summary.csv') + '-raw.csv')
        print('Einzelmessungen' if raw.is_file() else 'Einzelmessungen fehlen', raw)


def general_benchmark(root, current):
    import pandas as pd
    from IPython.display import display
    folder = current
    if folder is None or not any((folder / name).is_file() for name in ('summary.csv', 'checks.csv', 'parallel.csv')):
        if folder:
            print('Noch keine Messdaten im aktuellen Verzeichnis', folder)
        previous = report_file(root, '*/summary.csv', None)
        if previous is None:
            return
        folder = previous.parent
    measurements(folder / 'summary.csv', lora=False)
    if (folder / 'parallel.csv').is_file():
        print('Gemeinsamer Modellbetrieb')
        measurements(folder / 'parallel.csv', lora=False)
    path = folder / 'checks.csv'
    print('Werkzeugtest', path)
    try:
        checks = pd.read_csv(path)
        tools = checks.loc[checks.test == 'tool', ['endpoint', 'model', 'passed', 'answer']].copy()
        if tools.empty:
            print('Kein Werkzeugtest in dieser Messreihe.')
            return
        tools['answer'] = tools.answer.astype(str).str.slice(0, 260)
        with pd.option_context('display.max_colwidth', 260):
            display(tools)
    except (ValueError, KeyError, OSError, AttributeError) as exc:
        print('Werkzeugtest ausgelassen oder Bericht unlesbar', exc)

