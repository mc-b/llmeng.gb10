"""Fragen aus Open WebUI mit RAG beantworten und Trainingsdialoge erstellen."""
from pathlib import Path
import json

from lora_config import SYSTEM_PROMPT
from lora_dataset import rows, write_line, file_hash, save_json, scope_matches


def prompt_questions(scopes):
    from rag_core import load_config
    from prompts import dataset_questions
    return dataset_questions(load_config(), scopes)


def rag_answerer():
    from rag_core import load_config, RagSearch, answer_question
    config = load_config(); searcher = RagSearch(config)
    return lambda entry: answer_question(config, entry['question'], searcher, scope=entry['scope'], **entry['filters'])


def training_row(row):
    """Preserve the RAG answer and its original numbered source mapping.

    Also upgrades existing topic datasets without another RAG request.
    """
    if row.get('kind') != 'topic' or not row.get('sources') or not row.get('reference_answer', '').strip():
        raise ValueError('Themen-QA mit Referenzantwort und Quellen erforderlich (Notebook 11).')
    references = []
    for number, source in enumerate(row['sources'], 1):
        path = source['path']
        if not scope_matches(path, row['scope']):
            raise ValueError(f'Quelle ausserhalb des Frage-Scopes: {path}')
        details = []
        for key, label in [('source_page', 'Seite'), ('cell_index', 'Zelle'), ('start_line', 'Zeile')]:
            if source.get(key) is not None:
                details.append(f'{label} {source[key]}')
        suffix = ' (' + ', '.join(details) + ')' if details else ''
        references.append(f'[{number}] {path}{suffix}')
    # Preserve original citation numbering, including retrieved but uncited hits.
    target = row['reference_answer'].rstrip() + '\n\n### Quellen\n' + '\n'.join(references)
    return {**row, 'messages': [
        {'role': 'system', 'content': SYSTEM_PROMPT},
        {'role': 'user', 'content': row['messages'][1]['content']},
        {'role': 'assistant', 'content': target},
    ]}


def generate_topic_qa(directory, scopes, answer=None, progress=print, entries=None, *, variants=None, reuse=None, previous_adapter=None):
    """Build original QA and optionally source-grounded variants with a separate test split."""
    d = Path(directory)
    manifest = json.loads((d/'manifest.json').read_text())
    entries = list(prompt_questions(scopes) if entries is None else entries)
    if not entries: raise ValueError(f'Keine fachlichen Themenfragen für {scopes} in Open WebUI')
    manifest['prompt_snapshot'] = entries
    from prompts import reserved_questions_from_kb
    manifest['reserved_questions'] = reserved_questions_from_kb()
    cached = {}
    previous_tests = []
    if reuse is not None and (Path(reuse)/'manifest.json').is_file():
        from lora_dataset import require_validated
        require_validated(reuse)
        cached = {r['question_id']: r for r in rows(Path(reuse)/'qa_train.jsonl')
                  if r.get('variant_type', 'original') == 'original'}
        previous_tests.extend(rows(Path(reuse)/'qa_test.jsonl'))
    if previous_adapter is not None:
        adapter = Path(previous_adapter)
        heldout = adapter/'evaluation_questions.jsonl'
        if heldout.is_file():
            old_manifest = json.loads((adapter/'training_manifest.json').read_text())
            if file_hash(heldout) != old_manifest.get('evaluation_questions_sha256'):
                raise ValueError('Frühere Testdatei des Adapters verändert')
            previous_tests.extend(rows(heldout))
    data=[]
    skipped=[]
    for index, entry in enumerate(entries, 1):
        progress(f"{index}/{len(entries)} {entry['topic']}: {entry['question']}")
        old = cached.get(entry['id'])
        if old and old['messages'][1]['content'] == entry['prompt'] and old.get('scope') == entry['scope'] and old.get('question') == entry['question'] and old.get('filters') == entry['filters']:
            progress('  Gespeicherte RAG-Referenz wiederverwendet')
            data.append(training_row({**old, 'cell': entry['cell'], 'variant_type': 'original'}))
            continue
        if answer is None:
            answer = rag_answerer()
        result = answer(entry)
        text = result.get('answer') or ''
        hits = result.get('sources') or []
        if not text.strip() or not hits:
            reasons = []
            if not text.strip(): reasons.append('Keine Textantwort')
            if not hits: reasons.append('Keine Quellen')
            reason = '; '.join(reasons)
            skipped.append({**entry, 'reason': reason})
            progress(f"  Übersprungen: {entry['topic']} Zelle {entry['cell']} | {reason}")
            continue
        sources=[]
        for hit in hits:
            path = hit.get('path')
            if not path or not scope_matches(path, entry['scope']):
                raise ValueError(f'Quelle ausserhalb des Frage-Scopes: {path}')
            sources.append({k:hit[k] for k in ('path','chunk_id','source_page','cell_index','start_line','end_line','analysis_status') if k in hit})
        row = {'messages':[{'role':'system','content':SYSTEM_PROMPT},{'role':'user','content':entry['prompt']},{'role':'assistant','content':text}], 'path':sources[0]['path'], 'kind':'topic', 'topic':entry['topic'], 'cell':entry['cell'], 'scope':entry['scope'], 'question_id':entry['id'], 'sources':sources, 'reference_answer':text, 'question':entry['question'], 'filters':entry['filters']}
        row = training_row(row)
        data.append(row)
    manifest['skipped_questions'] = skipped
    manifest['original_question_counts'] = {
        'total': len(entries), 'accepted': len(data), 'skipped': len(skipped)}
    progress(f"Originalfragen: {len(data)}/{len(entries)} übernommen, {len(skipped)} übersprungen")
    if not data:
        save_json(d/'manifest.json', manifest)
        raise ValueError('Keine Textantwort mit Quellen für eine der Themenfragen. Dataset wird nicht ersetzt.')
    test = []
    if variants is not None:
        from lora_variants import expand_topics, VARIANT_POLICY
        data = [{**r, 'variant_type': 'original'} for r in data]
        data, test, counts = expand_topics(data, variants, progress,
            excluded_questions=[q for entry in skipped for q in (entry['question'], entry['prompt'])],
            previous_tests=previous_tests)
        manifest['variant_counts'] = counts
        manifest['variant_policy'] = VARIANT_POLICY
    for split in ('train','test'):
        out=d/f'qa_{split}.jsonl'
        with out.open('w',encoding='utf-8') as f:
            for row in data if split=='train' else test: write_line(f,row)
        manifest['files'][out.name]=file_hash(out)
    manifest['qa_mode']='topics'
    from collections import Counter
    manifest['qa_counts'] = {split: dict(Counter(r.get('variant_type', 'topic') for r in items))
                             for split, items in [('train', data), ('test', test)]}
    def metadata(r):
        return {'id':r['question_id'], 'topic':r['topic'], 'cell':r['cell'], 'scope':r['scope'],
                'question':r['question'], 'prompt':r['messages'][1]['content'],
                'variant_type':r.get('variant_type', 'original'), 'parent_question_id':r.get('parent_question_id'),
                'fact_id':r.get('fact_id')}
    manifest['topic_questions'] = [metadata(r) for r in data]
    manifest['heldout_questions'] = [metadata(r) for r in test]
    save_json(d/'manifest.json',manifest)
    return manifest['qa_counts']
