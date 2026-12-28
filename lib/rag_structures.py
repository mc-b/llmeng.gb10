"""Shared structural records and orchestration. No source is executed."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import uuid

from rag_core import iter_source_files, log_event, parquet_path, print_progress
from rag_code import analyse, make_records, code_schema, split_code
from rag_encoding import decode_source

STRUCTURE_VERSION = 'structure-4.0'

# V4 keeps a single Parquet namespace and document ID for every source file.
CONFIG_EXTENSIONS = {'.yaml', '.yml', '.json', '.xml', '.xsd'}
STRUCTURED_EXTENSIONS = CONFIG_EXTENSIONS | {
    '.ipynb', '.md', '.markdown', '.sh', '.bash', '.sql', '.tf', '.tfvars',
}

LIST_FIELDS = ('heading_path', 'commands', 'resource_keys', 'references', 'images',
               'ports', 'selector_labels', 'pod_labels', 'tables', 'object_keys',
               'xsd_elements', 'xsd_attributes', 'xsd_types', 'xsd_type_refs',
               'xsd_enumerations', 'xsd_schema_locations', 'xsd_import_namespaces', 'xsd_constraints')
STRING_FIELDS = ('origin', 'cell_type', 'cell_id', 'heading', 'resource_kind',
                 'resource_name', 'namespace', 'api_version', 'parse_status', 'config_path')
INT_FIELDS = ('cell_index', 'block_index', 'block_start_line', 'block_end_line')


def structured_extensions(config):
    return STRUCTURED_EXTENSIONS | set(config.CODE_LANGUAGES)


def structure_schema():
    import pyarrow as pa
    schema = code_schema()
    for name in STRING_FIELDS:
        schema = schema.append(pa.field(name, pa.string()))
    for name in INT_FIELDS:
        schema = schema.append(pa.field(name, pa.int32()))
    for name in LIST_FIELDS:
        schema = schema.append(pa.field(name, pa.list_(pa.string())))
    return schema


class RecordBuilder:
    def __init__(self, config, relative):
        self.config, self.relative = config, relative
        self.limit = max(200, int(config.CHUNK_CHARS))
        self.records = []
        self.failures = []
        self.base = dict(doc_id=str(uuid.uuid5(uuid.NAMESPACE_URL, relative.as_posix())),
                         path=relative.as_posix(), title=relative.stem,
                         FileType=relative.suffix.lower().lstrip('.'), category=relative.parts[0],
                         areas=['/'.join(relative.parts[:i]) for i in range(1, len(relative.parts))])

    def append(self, row, meta):
        row = {**row, **self.base, **meta}
        heading = ' > '.join(row.get('heading_path') or [])
        context = '\n'.join(x for x in (heading, row.get('qualified_symbol'),
                    row.get('resource_kind'), row.get('resource_name'), row.get('config_path')) if x)
        row['embedding_text'] = '\n'.join(x for x in (self.relative.stem, context, row['chunk']) if x)
        row['chunk_id'] = len(self.records)
        if 'parse_status' not in row:
            row['parse_status'] = 'parsed'
        self.records.append(row)

    def add(self, text, chunk_type, meta=None, **fields):
        """Keep structural metadata once per logical unit; continuation text is still searchable."""
        meta = {**(meta or {}), **fields}
        parts = list(split_code(text, self.limit)) if text.strip() else []
        if not parts and any(meta.get(k) for k in LIST_FIELDS):
            parts = ['']
        for i, part in enumerate(parts):
            values = dict(meta)
            if i:
                # Retain context (heading and origin), not duplicate exact-search metadata.
                for key in LIST_FIELDS:
                    if key != 'heading_path':
                        values.pop(key, None)
            self.append(dict(chunk=part, chunk_type=chunk_type if i == 0 else 'structure_part'), values)

    def fallback(self, text, meta, error):
        self.failures.append(str(error))
        self.add(text, 'structure_fallback', meta, parse_status='fallback')

    def code(self, text, language, meta=None, offset=0, analysed_text=None):
        meta = {**(meta or {}), 'language': language}
        try:
            items = analyse(text if analysed_text is None else analysed_text, language)
        except (SyntaxError, ValueError, RecursionError) as error:
            self.fallback(text, meta, error)
            return
        # Keep the real source, including IPython lines, for residual chunks.
        if analysed_text is not None and analysed_text != text:
            lines = text.splitlines()
            for item in items:
                if item['symbol_kind'] == 'function':
                    item['code'] = '\n'.join(lines[item['start_line']-1:item['end_line']])
        records = make_records(self.config, self.relative, language, text, items)
        for row in records:
            for key in ('start_line', 'end_line'):
                if row.get(key) is not None:
                    row[key] += offset
            for site in row.get('call_sites', []):
                site['line'] += offset
            self.append(row, {**meta, 'parse_status': 'parsed'})

    def embedded(self, text, language, meta, offset=0):
        from rag_config import config_records
        from rag_languages import shell_records, sql_records, terraform_records
        raw_language = str(language or '').strip().lower().split()
        language = normalise_language(language)
        meta = {**meta, 'language': language}
        if language == 'python' and raw_language and raw_language[0] == 'ipython':
            from rag_notebook import mask_magics, magic_record
            masked, magics = mask_magics(text)
            self.code(text, language, meta, offset, analysed_text=masked)
            for line, command in magics:
                magic_record(self, command, meta, offset+line)
        elif language in set(self.config.CODE_LANGUAGES.values()):
            self.code(text, language, meta, offset)
        elif language in {'yaml', 'json', 'xml'}:
            config_records(self, text, language, meta, offset)
        elif language == 'bash':
            shell_records(self, text, meta, offset)
        elif language == 'sql':
            sql_records(self, text, meta)
        elif language == 'hcl':
            terraform_records(self, text, meta)
        else:
            self.add(text, 'embedded_text', meta, parse_status='unparsed')


def normalise_language(value):
    value = str(value or '').strip().split(maxsplit=1)[0].lower() if str(value or '').strip() else ''
    return {'py': 'python', 'python3': 'python', 'ipython': 'python', 'js': 'javascript',
            'ts': 'typescript', 'jsx': 'javascript', 'sh': 'bash', 'shell': 'bash',
            'yml': 'yaml', 'terraform': 'hcl', 'tf': 'hcl'}.get(value, value or 'text')


def build_records(config, relative, text):
    from rag_markdown import markdown_records
    from rag_notebook import notebook_records
    builder = RecordBuilder(config, relative)
    ext = relative.suffix.lower()
    if ext in config.CODE_LANGUAGES:
        builder.code(text, config.CODE_LANGUAGES[ext], {'origin': 'source_file'})
    elif ext in {'.md', '.markdown'}:
        markdown_records(builder, text, {'origin': 'document', 'language': 'markdown'})
    elif ext == '.xsd':
        from rag_xsd import xsd_records
        xsd_records(builder, text, {'origin': 'source_file'})
    elif ext == '.ipynb':
        notebook_records(builder, text)
    else:
        language = {'.yaml': 'yaml', '.yml': 'yaml', '.json': 'json', '.xml': 'xml',
                    '.sh': 'bash', '.bash': 'bash', '.sql': 'sql', '.tf': 'hcl', '.tfvars': 'hcl'}[ext]
        builder.embedded(text, language, {'origin': 'source_file'})
    return builder.records, builder.failures


def prepare_structures(config, extensions=None, *, outputs=None, log_prefix="STRUCTURE"):
    """NB 02 uses STRUCTURE; NB 03 uses SOURCE. The Parquet format is unchanged."""
    if log_prefix not in ("STRUCTURE", "SOURCE"):
        raise ValueError(f"Ungültiger Log-Präfix: {log_prefix}")
    progress_label = "Sourcecode" if log_prefix == "SOURCE" else "Structures"
    import pyarrow as pa
    import pyarrow.parquet as pq

    result = dict(scanned=0, prepared=0, skipped=0, fallback=0, errors=0, chunks=0)
    settings = json.dumps(dict(languages=config.CODE_LANGUAGES, chunk=config.CHUNK_CHARS,
                               overlap=config.CHUNK_OVERLAP), sort_keys=True)
    signature = STRUCTURE_VERSION + ':' + hashlib.sha256(settings.encode()).hexdigest()[:16]

    def on_error(path, error):
        result['errors'] += 1
        print(f'ERROR {path}: {error}', flush=True)
        log_event(config, 'rag', f'{log_prefix}_ERROR', path, error)

    for source in iter_source_files(config, on_error, extensions=structured_extensions(config) if extensions is None else extensions):
        from repositories import is_special
        if is_special(config, source):
            continue
        result['scanned'] += 1
        relative = source.relative_to(Path(config.KB_ROOT))
        target = parquet_path(config, source)
        try:
            raw = source.read_bytes()
            file_signature = signature + ':xsd-1' if source.suffix.lower() == '.xsd' else signature
            version = f'{file_signature}:{hashlib.sha256(raw).hexdigest()}'
            if target.is_file() and (pq.read_metadata(target).metadata or {}).get(b'source_version') == version.encode():
                if outputs is not None:
                    outputs.append(target)
                result['skipped'] += 1
                continue
            text, encoding = decode_source(raw, source)
            if encoding not in {'utf-8', 'utf-8-sig'}:
                log_event(config, 'rag', f'{log_prefix}_ENCODING', relative, encoding)
            if relative.parts[0] in getattr(config, 'WEBSITES', {}) and source.suffix == '.md':
                # Zeilennummern behalten, YAML-Header aus den Embeddings entfernen.
                header, delim, body = text.partition('\n---\n')
                if text.startswith('---\n') and delim:
                    text = '\n' * (header + delim).count('\n') + body
            records, failures = build_records(config, relative, text)
            if failures:
                result['fallback'] += 1
                log_event(config, 'rag', f'{log_prefix}_FALLBACK', relative, '; '.join(failures))
            from web_sources import with_provenance
            table = pa.Table.from_pylist(records, schema=structure_schema())
            table = with_provenance(table, config, source).replace_schema_metadata({
                b'source_version': version.encode(), b'preparation_version': file_signature.encode(),
                b'source_encoding': encoding.encode()})
            target.parent.mkdir(parents=True, exist_ok=True)
            temporary = target.with_name(target.name + f'.{uuid.uuid4().hex}.tmp')
            try:
                pq.write_table(table, temporary, compression='zstd')
                os.replace(temporary, target)
            finally:
                temporary.unlink(missing_ok=True)
            if outputs is not None:
                outputs.append(target)
            result['prepared'] += 1
            result['chunks'] += len(records)
            log_event(config, 'rag', f'{log_prefix}_PREPARED', relative, chunks=len(records))
        except Exception as error:
            on_error(relative, f'{type(error).__name__}: {error}')
        finally:
            print_progress(config, progress_label, result)
    print_progress(config, progress_label, result, complete=True)
    return result
