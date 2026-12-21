"""Static source-code analysis and exact Qdrant lookups.

Call sites are syntactic observations, not resolved runtime dispatch targets.
"""
from __future__ import annotations

import ast
from functools import lru_cache
import importlib
import re
import uuid

from rag_core import _parquet_schema


def symbol(name, qualified, kind, start, end, code):
    return dict(symbol=name, qualified_symbol=qualified, symbol_kind=kind,
                start_line=start, end_line=end, code=code, call_sites=[])


def call_site(target, name, line):
    return dict(target=target, name=name, line=line)


def python_symbols(text):
    tree = ast.parse(text)
    lines = text.splitlines()
    module = symbol('<module>', '<module>', 'module', 1, max(1, len(lines)), '')
    items = [module]

    class Visitor(ast.NodeVisitor):
        def __init__(self):
            self.owner = module
            self.scope = []

        def visit_ClassDef(self, node):
            # Bases and decorators execute in the enclosing scope.
            for child in [*node.decorator_list, *node.bases, *node.keywords]:
                self.visit(child)
            previous = self.owner
            self.scope.append(node.name)
            self.owner = symbol(node.name, '.'.join(self.scope), 'class', node.lineno,
                                node.end_lineno, lines[node.lineno - 1].strip())
            items.append(self.owner)
            for child in node.body:
                self.visit(child)
            self.scope.pop()
            self.owner = previous

        def visit_FunctionDef(self, node):
            # Defaults, annotations and decorators belong to definition-time scope.
            for child in [*node.decorator_list, node.args, *([node.returns] if node.returns else [])]:
                self.visit(child)
            start = min([node.lineno, *[d.lineno for d in node.decorator_list]])
            previous = self.owner
            self.scope.append(node.name)
            self.owner = symbol(node.name, '.'.join(self.scope), 'function', start,
                                node.end_lineno, '\n'.join(lines[start - 1:node.end_lineno]))
            items.append(self.owner)
            for child in node.body:
                self.visit(child)
            self.scope.pop()
            self.owner = previous

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, node):
            self.visit(node.args)
            previous = self.owner
            name = f'<lambda@{node.lineno}:{node.col_offset}>'
            self.scope.append(name)
            self.owner = symbol(name, '.'.join(self.scope), 'lambda', node.lineno,
                                node.end_lineno, ast.get_source_segment(text, node) or '')
            items.append(self.owner)
            self.visit(node.body)
            self.scope.pop()
            self.owner = previous

        def visit_Call(self, node):
            target = ast.unparse(node.func)
            name = (node.func.id if isinstance(node.func, ast.Name) else
                    node.func.attr if isinstance(node.func, ast.Attribute) else target)
            self.owner['call_sites'].append(call_site(target, name, node.lineno))
            self.generic_visit(node)

    Visitor().visit(tree)
    return items


# Separate grammar wheels avoid parser downloads at runtime.
GRAMMARS = {
    'java': ('tree_sitter_java', 'language'),
    'javascript': ('tree_sitter_javascript', 'language'),
    'typescript': ('tree_sitter_typescript', 'language_typescript'),
    'tsx': ('tree_sitter_typescript', 'language_tsx'),
    'go': ('tree_sitter_go', 'language'),
    'bash': ('tree_sitter_bash', 'language'),
}


@lru_cache(maxsize=None)
def get_parser(language):
    from tree_sitter import Language, Parser
    module, factory = GRAMMARS[language]
    return Parser(Language(getattr(importlib.import_module(module), factory)()))


def tree_symbols(text, language):
    source = text.encode('utf-8')
    root = get_parser(language).parse(source).root_node
    if root.has_error:
        raise SyntaxError(f'{language}: syntax tree contains errors')
    module = symbol('<module>', '<module>', 'module', 1, max(1, len(text.splitlines())), '')
    items = [module]
    classes = {'class_declaration', 'interface_declaration', 'enum_declaration',
               'record_declaration', 'annotation_type_declaration', 'class', 'abstract_class_declaration'}
    functions = {'method_declaration', 'constructor_declaration', 'compact_constructor_declaration',
                 'function_declaration', 'generator_function_declaration', 'method_definition',
                 'function_expression', 'generator_function', 'arrow_function', 'func_literal',
                 'lambda_expression', 'local_function_statement'}

    def field(node, name):
        return node.child_by_field_name(name)

    def value(node):
        return source[node.start_byte:node.end_byte].decode('utf-8') if node is not None else ''

    def line(node):
        return node.start_point.row + 1

    def end_line(node):
        return max(line(node), node.end_point.row + (1 if node.end_point.column else 0))

    def visit(node, owner, scope):
        kind = node.type
        if kind in classes or kind in functions:
            name = value(field(node, 'name'))
            parent = node.parent
            if not name and kind in functions and parent is not None:
                if parent.type == 'variable_declarator':
                    name = value(field(parent, 'name'))
                elif parent.type in {'pair', 'public_field_definition', 'field_definition'}:
                    name = value(field(parent, 'key')) or value(field(parent, 'property')) or value(field(parent, 'name'))
            name = name or f'<{kind}@{line(node)}:{node.start_point.column}>'
            local_scope = scope
            if language == 'go' and kind == 'method_declaration':
                receiver = field(node, 'receiver')
                if receiver is not None and receiver.named_children:
                    receiver_type = value(field(receiver.named_children[0], 'type')).lstrip('*')
                    if receiver_type:
                        local_scope = (*scope, receiver_type)
            scope = (*local_scope, name)
            category = 'class' if kind in classes else 'function'
            code = value(node) if category == 'function' else value(node).split('\n', 1)[0].split('{', 1)[0]
            owner = symbol(name, '.'.join(scope), category, line(node), end_line(node), code)
            items.append(owner)
        if kind == 'method_invocation':  # Java
            name = value(field(node, 'name'))
            receiver = value(field(node, 'object'))
            target = f'{receiver}.{name}' if receiver else name
        elif kind == 'object_creation_expression':  # Java
            target = value(field(node, 'type'))
            name = target.rsplit('.', 1)[-1]
        elif kind == 'explicit_constructor_invocation':
            target = name = value(field(node, 'constructor'))
        elif kind in {'call_expression', 'new_expression'}:
            function = field(node, 'function') or field(node, 'constructor')
            target = value(function)
            member = (field(function, 'property') or field(function, 'field')) if function is not None else None
            name = value(member) or target
        else:
            target = name = ''
        if target:
            owner['call_sites'].append(call_site(target, name, line(node)))
        for child in node.named_children:
            visit(child, owner, scope)

    visit(root, module, ())
    return items


def analyse(text, language):
    return python_symbols(text) if language == 'python' else tree_symbols(text, language)


def code_schema():
    import pyarrow as pa
    return _parquet_schema().append(pa.field('language', pa.string())).append(
        pa.field('chunk_type', pa.string())).append(pa.field('symbol', pa.string())).append(
        pa.field('qualified_symbol', pa.string())).append(pa.field('symbol_kind', pa.string())).append(
        pa.field('start_line', pa.int32())).append(pa.field('end_line', pa.int32())).append(
        pa.field('call_names', pa.list_(pa.string()))).append(pa.field('call_sites', pa.list_(pa.struct([
            ('target', pa.string()), ('name', pa.string()), ('line', pa.int32())]))))


def split_code(text, limit):
    """Preserve indentation; split large symbols by line (or long line)."""
    current = ''
    for line in text.splitlines(keepends=True):
        if current and len(current) + len(line) > limit:
            yield current
            current = ''
        while len(line) > limit:
            yield line[:limit]
            line = line[limit:]
        current += line
    if current:
        yield current


def make_records(config, relative, language, text, items):
    path = relative.as_posix()
    base = dict(doc_id=str(uuid.uuid5(uuid.NAMESPACE_URL, path)), path=path,
                title=relative.stem, FileType=relative.suffix.lower().lstrip('.'),
                category=relative.parts[0], areas=['/'.join(relative.parts[:i]) for i in range(1, len(relative.parts))],
                language=language)
    records = []
    limit = max(200, int(config.CHUNK_CHARS))

    def add(chunk, chunk_type, item=None, calls=None):
        calls = calls or []
        meta = {key: item[key] if item else None for key in
                ('symbol', 'qualified_symbol', 'symbol_kind', 'start_line', 'end_line')}
        names = sorted({value for c in calls for value in (c['name'], c['target'])})
        records.append(dict(base, **meta, chunk_id=len(records), chunk_type=chunk_type,
                            chunk=chunk, embedding_text=f'{relative.stem}\n{chunk}',
                            call_names=names, call_sites=calls))

    for item in items:
        if item['symbol_kind'] == 'module' and not item['call_sites']:
            continue
        calls = item['call_sites']
        # Exact call information is stored once, even for very long functions.
        # Embed a bounded summary; all call sites remain in the payload.
        prefix = f"{language} {item['symbol_kind']} {item['qualified_symbol']} (lines {item['start_line']}-{item['end_line']})"
        summary = ', '.join(dict.fromkeys(c['target'] for c in calls))
        header = prefix + ('\nCalls: ' + summary[:limit] if summary else '\nCalls: (none detected)')
        parts = list(split_code(item['code'], limit)) or ['']
        add(header + '\n' + parts[0], 'code_symbol', item, calls)
        for part in parts[1:]:
            add(prefix + '\n' + part, 'code_part', item)
    # Preserve imports, class fields and comments outside the extracted functions.
    covered = set()
    for item in items:
        if item['symbol_kind'] in {'function', 'lambda'}:
            covered.update(range(item['start_line'], item['end_line'] + 1))
    residual = ''.join(line if n not in covered else '\n' for n, line in enumerate(text.splitlines(keepends=True), 1))
    for part in split_code(residual, limit):
        if part.strip():
            add(part, 'code_context')
    return records


class CodeSearch:
    """Exact syntactic symbol / call-site lookups, without embedding models."""
    def __init__(self, config, client=None):
        from qdrant_client import QdrantClient, models
        self.config, self.models = config, models
        self.client = client if client is not None else QdrantClient(
            url=config.QDRANT_URL, api_key=config.QDRANT_API_KEY, timeout=120)

    def find(self, symbol, direction='calls', category=None, scope=None, origin=None, language=None, namespace=None):
        if direction not in {'calls', 'callers'}:
            raise ValueError('direction must be calls or callers')
        models = self.models
        def match(key, value):
            return models.FieldCondition(key=key, match=models.MatchValue(value=value))
        must = [match('chunk_type', 'code_symbol')]
        if category:
            must.append(match('category', category))
        if scope:
            selected = [scope] if isinstance(scope, str) else scope
            must.append(models.FieldCondition(key='areas', match=models.MatchAny(any=[s.strip('/') for s in selected])))
        for key, value in (('origin', origin), ('language', language), ('namespace', namespace)):
            if value is not None:
                must.append(match(key, value))
        fields = ['symbol', 'qualified_symbol'] if direction == 'calls' else ['call_names']
        query = models.Filter(must=must, should=[match(key, symbol) for key in fields])
        hits, offset = [], None
        while True:
            points, offset = self.client.scroll(collection_name=self.config.QDRANT_COLLECTION,
                scroll_filter=query, offset=offset, limit=256, with_payload=True, with_vectors=False)
            hits.extend(point.payload for point in points if point.payload)
            if offset is None:
                break
        return sorted(hits, key=lambda hit: (hit['path'], hit.get('cell_index') or 0, hit.get('start_line') or 0, hit['qualified_symbol']))


def parse_code_question(question):
    """Recognise a few explicit German/English call-graph question forms."""
    name = r'[`\"\']?([\w.$:]+)(?:\(\))?[`\"\']?'
    patterns = (
        ('calls', rf'welche (?:funktionen|methoden) ruft (?:(?:die )?(?:funktion|function|methode) )?{name} auf'),
        ('calls', rf'was ruft (?:(?:die )?(?:funktion|function|methode) )?{name} auf'),
        ('callers', rf'wer ruft (?:(?:die )?(?:funktion|function|methode) )?{name} auf'),
        ('callers', rf'welche (?:funktionen|methoden) rufen (?:(?:die )?(?:funktion|function|methode) )?{name} auf'),
        ('calls', rf'what does {name} call'),
        ('callers', rf'who calls {name}'),
    )
    for direction, pattern in patterns:
        match = re.fullmatch(pattern, question.strip().rstrip('?').strip(), flags=re.IGNORECASE)
        if match:
            return direction, match.group(1)
    return None


def code_result(config, symbol, direction='calls', category=None, scope=None, searcher=None, **filters):
    searcher = searcher or CodeSearch(config)
    hits = searcher.find(symbol, direction, category, scope, **filters)
    return dict(question=symbol, direction=direction, sources=hits)


def display_code_result(config, result, show_chunks=False):
    from html import escape
    from IPython.display import HTML, display
    from rag_core import document_url
    from rag_structure_search import location
    direction, name = result['direction'], result['question']
    hits = result['sources']
    if not hits:
        print(f'Keine statischen Treffer für {name!r}.')
        return
    print(f'{len(hits)} Treffer für {name!r} (statische Aufrufstellen, keine Laufzeitauflösung).')
    lines = []
    for hit in hits:
        link = escape(document_url(config, hit['path']), quote=True)
        title = escape(hit['qualified_symbol'])
        path = escape(hit['path'])
        calls = hit.get('call_sites') or []
        if direction == 'callers':
            calls = [c for c in calls if name in (c['name'], c['target'])]
        entries = ''.join(f"<li><code>{escape(c['target'])}</code> – Zeile {c['line']}</li>" for c in calls)
        excerpt = str(hit.get('chunk') or '') if show_chunks else ''
        lines.append(f'<p><strong>{title}</strong> – <a href="{link}" target="_blank" rel="noopener">{path}</a> '
                     f'({escape(location(hit))})</p>' +
                     (f'<ul>{entries}</ul>' if entries else '<p>Keine statischen Aufrufe erkannt.</p>') +
                     (f'<pre style="white-space:pre-wrap;overflow-wrap:anywhere">{escape(excerpt)}</pre>' if excerpt else ''))
    display(HTML(''.join(lines)))
