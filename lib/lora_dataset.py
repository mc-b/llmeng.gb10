"""LoRA-Datasets veröffentlichen und gespeicherte Versionen validieren."""
from pathlib import Path
import hashlib
import json
from datetime import datetime, timezone
from lora_questions import examples


def publish_directory(source, destination):
    """Replace a completed directory and retain its predecessor in .history."""
    source, destination = Path(source), Path(destination)
    if not source.is_dir() or source.parent != destination.parent:
        raise ValueError('Veröffentlichung benötigt ein temporäres Geschwisterverzeichnis')
    backup = None
    if destination.exists():
        history = destination.parent / '.history'
        history.mkdir(exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        backup = history / f'{destination.name}-{stamp}'
        destination.rename(backup)
    try:
        source.rename(destination)
    except BaseException:
        if backup is not None: backup.rename(destination)
        raise
    return destination

def digest(value): return hashlib.sha256(value.encode('utf-8')).hexdigest()
def file_hash(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()
def write_line(f,row): f.write(json.dumps(row,ensure_ascii=False,allow_nan=False)+'\n')
def rows(path):
    with Path(path).open(encoding='utf-8') as f:
        for line in f:
            if line.strip(): yield json.loads(line)
def save_json(path,data): Path(path).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def scope_matches(relative, scope):
    return any(relative.startswith(s + '/') for s in ([scope] if isinstance(scope, str) else scope))


def check_dataset_config(config):
    directory = config.dataset_dir
    manifest = json.loads((directory/'manifest.json').read_text(encoding='utf-8'))
    if not config.scopes or set(manifest['scopes']) != set(config.scopes):
        raise ValueError('LORA_SCOPES stimmen nicht mit dem Dataset-Manifest überein. Bestehende Version beibehalten oder neue LORA_DATASET_VERSION erstellen.')
    if not manifest.get('topic_only') and any(manifest[k] != v for k,v in [('seed',config.seed),('test_fraction',config.test_fraction),('include_unverified',config.include_unverified)]):
        raise ValueError('Korpusparameter stimmen nicht mit dem Manifest überein; neue Dataset-Version erstellen.')
    return directory


def validate_dataset(directory):
    d=Path(directory); m=json.loads((d/'manifest.json').read_text()); report={}
    if m.get('topic_only'):
        from lora_topics import training_row
        if m.get('qa_mode') != 'topics' or set(m['files']) != {'qa_train.jsonl', 'qa_test.jsonl'}:
            raise ValueError('Themen-Dataset unvollständig')
        for name, h in m['files'].items():
            if file_hash(d/name) != h: raise ValueError(f'Geänderte Datei: {name}')
        from lora_variants import question_key, detail_reference, fact_key
        from prompts import reserved_questions_from_kb
        data, heldout = (list(rows(d/f'qa_{split}.jsonl')) for split in ('train', 'test'))
        if not data or (heldout and not m.get('variant_policy')):
            raise ValueError('Ungültiger Themen-Train/Test-Split')
        all_rows = data + heldout
        ids = [r['question_id'] for r in all_rows]
        if len(set(ids)) != len(ids):
            raise ValueError('Doppelte Fragen-ID')
        for items, key in [(data, 'topic_questions'), (heldout, 'heldout_questions')]:
            if {r['question_id'] for r in items} != {q['id'] for q in m.get(key, [])}:
                raise ValueError('Themenmanifest stimmt nicht')
        train_keys = {question_key(r['messages'][1]['content']) for r in data}
        train_raw = {question_key(r['question']) for r in data if 'question' in r}
        test_keys = {question_key(r['messages'][1]['content']) for r in heldout}
        test_raw = {question_key(r['question']) for r in heldout}
        if train_keys & test_keys or train_raw & test_raw:
            raise ValueError('Train/Test-Leakage')
        parents = {r['question_id']: r for r in data if r.get('variant_type', 'original') == 'original'}
        reserved = {question_key(q) for q in (m['reserved_questions'] if 'reserved_questions' in m else reserved_questions_from_kb())}
        seen_variants = set()
        for row in all_rows:
            row_scopes = [row['scope']] if isinstance(row['scope'], str) else row['scope']
            if not row_scopes or not all(isinstance(v, str) and any(v == s or v.startswith(s + '/') for s in m['scopes']) for v in row_scopes):
                raise ValueError('Themenfrage ausserhalb des Scopes')
            if training_row(row)['messages'] != row['messages']:
                raise ValueError('Antwort oder Quellenzuordnung stimmt nicht')
            kind = row.get('variant_type', 'original')
            if kind == 'original':
                if row['question_id'] not in parents:
                    raise ValueError('Originalfrage im Test-Split')
                continue
            key = question_key(row['question'])
            if key in reserved or key in seen_variants or key in {question_key(p['question']) for p in parents.values()}:
                raise ValueError('Doppelte oder reservierte Variante')
            seen_variants.add(key)
            parent = parents.get(row.get('parent_question_id'))
            if not parent or any(row[k] != parent[k] for k in ('scope', 'topic', 'filters')):
                raise ValueError('Variante ohne gültige Originalfrage')
            if kind == 'paraphrase':
                expected = parent['reference_answer'], parent['sources']
            elif kind in ('detail', 'detail_paraphrase'):
                expected = detail_reference(parent, row.get('reference_excerpt'))
                if kind == 'detail_paraphrase' or row.get('fact_id') is not None:
                    if row.get('fact_id') != fact_key(parent, row['reference_excerpt']):
                        raise ValueError('Atomare Fakt-ID stimmt nicht')
            else:
                raise ValueError('Unbekannte Variante')
            if (row['reference_answer'], row['sources']) != expected:
                raise ValueError('Variante weicht von Originalreferenz ab')
        report = {'train': {'qa': len(data)}, 'test': {'qa': len(heldout)},
                  'sft_evaluation': 'train_recall', 'manifest_sha256': file_hash(d/'manifest.json')}
        save_json(d/'validation.json', report)
        return report
    expected={f'{kind}_{split}.jsonl' for kind in ('records','corpus','qa') for split in ('train','test')}
    if set(m['files'])!=expected: raise ValueError('Dataset unvollständig')
    for name,h in m['files'].items():
        if file_hash(d/name)!=h: raise ValueError(f'Geänderte Datei: {name}')
    paths={}; hashes={}
    topic_mode = m.get("qa_mode") == "topics"
    question_ids = set()
    for split in ('train','test'):
        records=list(rows(d/f'records_{split}.jsonl')); evidence={(r['path'],r['chunk_id']):r for r in records}
        paths[split]={r['path'] for r in records}; hashes[split]={r['content_hash'] for r in records}
        if not records or len(evidence)!=len(records): raise ValueError('Leere oder doppelte Record-IDs')
        if paths[split]!={r['path'] for r in m['sources'][split]}: raise ValueError('Quellenmanifest stimmt nicht')
        corpus=list(rows(d/f'corpus_{split}.jsonl'))
        if len(corpus)!=len(records): raise ValueError('Korpusgrösse stimmt nicht')
        for r,c in zip(records,corpus):
            if r['content_hash']!=digest(' '.join(r['chunk'].split())): raise ValueError('Record-Hash stimmt nicht')
            if c!={'text':f"Dokument: {r['path']}\n\n{r['chunk']}",'path':r['path'],'content_hash':r['content_hash']}: raise ValueError('Korpus stimmt nicht')
        qa_count=0
        for q in rows(d/f'qa_{split}.jsonl'):
            if topic_mode:
                if split != 'train' or q.get('kind') != 'topic' or q.get('question_id') in question_ids:
                    raise ValueError('Ungültiges oder doppeltes Themen-QA')
                if [x['role'] for x in q['messages']] != ['system','user','assistant'] or not all(x['content'].strip() for x in q['messages']):
                    raise ValueError('Ungültige Messages')
                if not q.get('sources') or any(not scope_matches(hit['path'], q['scope']) for hit in q['sources']):
                    raise ValueError('Themen-QA ohne gültige Quellreferenzen')
                question_ids.add(q['question_id']); qa_count += 1
                continue
            record=evidence.get((q['path'],q['chunk_id']))
            if not record or record['content_hash']!=q['evidence_hash']: raise ValueError('QA ohne gültige Evidenz')
            if [x['role'] for x in q['messages']]!=['system','user','assistant'] or not all(x['content'].strip() for x in q['messages']): raise ValueError('Ungültige Messages')
            if q['kind']=='semantic_extractive':
                if q['messages'][2]['content'] not in record['chunk']: raise ValueError('Semantisches QA ohne wörtlichen Beleg')
            elif q not in list(examples(record)): raise ValueError('Deterministisches QA stimmt nicht mit Record überein')
            qa_count+=1
        if not qa_count and not (topic_mode and split == 'test'): raise ValueError('Keine QA-Beispiele')
        report[split]={'documents':len(paths[split]),'chunks':len(records),'qa':qa_count}
    if paths['train'] & paths['test'] or hashes['train'] & hashes['test']: raise ValueError('Train/Test-Leakage')
    if topic_mode:
        if question_ids != {q['id'] for q in m['topic_questions']}: raise ValueError('Themenmanifest stimmt nicht')
        report['sft_evaluation'] = 'train_recall'
    report['manifest_sha256']=file_hash(d/'manifest.json')
    save_json(d/'validation.json',report); return report

def require_validated(directory):
    d=Path(directory); v=json.loads((d/'validation.json').read_text()); m=json.loads((d/'manifest.json').read_text())
    if v['manifest_sha256']!=file_hash(d/'manifest.json'): raise ValueError('Manifest seit Validierung verändert')
    for name,h in m['files'].items():
        if file_hash(d/name)!=h: raise ValueError(f'Dataset seit Validierung verändert: {name}')
    return v
