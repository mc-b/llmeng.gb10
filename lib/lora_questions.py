"""Deterministic, source-bound training examples. No LLM-generated facts."""
from lora_config import SYSTEM_PROMPT

FIELDS = {'references':'Welche Ressourcen referenziert', 'images':'Welche Container-Images verwendet',
          'ports':'Welche Ports definiert', 'tables':'Welche Tabellen verwendet',
          'xsd_elements':'Welche XSD-Elemente definiert', 'xsd_types':'Welche XSD-Typen definiert',
          'xsd_type_refs':'Welche XSD-Typreferenzen enthält', 'commands':'Welche Befehle enthält'}

def examples(row):
    path = row['path']
    where = path
    for key, label in [('cell_index','Zelle'),('block_index','Codeblock'),('source_page','Seite'),('start_line','Zeile'),('row_index','Tabellenzeile')]:
        if row.get(key) is not None: where += f', {label} {row[key]}'
    def make(question, answer, kind):
        return {'messages':[{'role':'system','content':SYSTEM_PROMPT},
                            {'role':'user','content':question}, {'role':'assistant','content':answer}],
                'path':path, 'chunk_id':row['chunk_id'], 'kind':kind, 'evidence_hash':row['content_hash']}
    if row.get('chunk_type') == 'code_symbol' and row.get('qualified_symbol'):
        symbol = row['qualified_symbol']
        calls = row.get('call_sites') or []
        targets = sorted({c['target'] for c in calls if c.get('target')})
        yield make(f'Welche statischen Aufrufe sind für {symbol} in {where} erfasst?',
                   ('Statisch erfasste Aufrufe: ' + ', '.join(targets) + '.' if targets else 'Keine statischen Aufrufe erfasst.'), 'ast_calls')
    subject = ' / '.join(str(row[k]) for k in ('resource_kind','resource_name','config_path') if row.get(k)) or 'dieser Abschnitt'
    for field, question in FIELDS.items():
        values = row.get(field) or []
        if values:
            yield make(f'{question} {subject} in {where} (Chunk {row["chunk_id"]})?', ', '.join(map(str,values)), field)
    # Never generate collection-wide totals from a single chunk. Native rows only.
    if row.get('record_type') in {'vehicle','vehicle_class','vehicle_event','table_row'}:
        identity = ' '.join(str(row[k]) for k in ('railway','vehicle_class','vehicle_number','article_number') if row.get(k))
        if identity:
            yield make(f'Welche Angaben sind zu {identity} in {where} (Chunk {row["chunk_id"]}) dokumentiert?',row['chunk'],'inventory')
    yield make(f'Was steht in {where}, Abschnitt {row["chunk_id"]}? Gib den dokumentierten Inhalt wieder.', row['chunk'], 'extractive')
