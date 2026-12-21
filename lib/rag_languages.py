"""Shell CST, SQL AST and HCL block parsing. Never execute input."""
import re
from rag_code import get_parser


def shell_records(builder, text, meta, offset=0):
    source = text.encode('utf-8')
    root = get_parser('bash').parse(source).root_node
    if root.has_error:
        builder.fallback(text, meta, 'bash syntax error')
        return
    def value(node):
        return source[node.start_byte:node.end_byte].decode('utf-8') if node is not None else ''
    commands = set()
    manifests = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type == 'redirected_statement':
            body = node.child_by_field_name('body')
            if body is not None and body.type == 'command':
                name = value(body.child_by_field_name('name'))
                args = [value(a) for a in body.children_by_field_name('argument')]
                if name == 'kubectl' and 'apply' in args and any(a in ('-f', '--filename') and i+1 < len(args) and args[i+1] == '-' for i,a in enumerate(args)):
                    for redirect in node.named_children:
                        if redirect.type == 'heredoc_redirect':
                            for child in redirect.named_children:
                                if child.type == 'heredoc_body':
                                    manifests.append((value(child), offset+child.start_point.row))
        if node.type == 'command':
            name = value(node.child_by_field_name('name'))
            if re.fullmatch(r'[\w./+-]+', name):
                commands.add(name)
                # First literal argument for common CLI subcommands (not full option resolution).
                if name in {'kubectl', 'docker', 'helm', 'git', 'terraform', 'pip', 'apt', 'aws', 'az'}:
                    args = node.children_by_field_name('argument')
                    if args and re.fullmatch(r'[\w-]+', value(args[0])) and not value(args[0]).startswith('-'):
                        commands.add(f'{name} {value(args[0])}')
        stack.extend(reversed(node.named_children))
    builder.add(text, 'shell_script', meta, commands=sorted(commands), start_line=offset+1,
                end_line=offset+max(1,len(text.splitlines())), parse_status='parsed')
    from rag_config import config_records
    for content, line_offset in manifests:
        config_records(builder, content, 'yaml', {**meta, 'language': 'yaml'}, line_offset)


def sql_records(builder, text, meta):
    import sqlglot
    from sqlglot import exp
    from sqlglot.errors import SqlglotError
    try:
        statements = sqlglot.parse(text)
    except (SqlglotError, ValueError, RecursionError) as error:
        builder.fallback(text, meta, type(error).__name__)
        return
    for i, statement in enumerate(statements, 1):
        if statement is None:
            continue
        tables = set()
        for table in statement.find_all(exp.Table):
            if isinstance(table.this, exp.Identifier):
                tables.add(table.name)
                tables.add('.'.join(part.name for part in table.parts))
        builder.add(statement.sql(pretty=True), 'sql_statement', meta, tables=sorted(tables),
                    config_path=f'statement[{i}]', parse_status='parsed')
    # Original spelling, comments and vendor-specific constructs remain searchable.
    builder.add(text, 'sql_source', meta)


def terraform_records(builder, text, meta):
    import hcl2
    from lark.exceptions import LarkError
    import json
    try:
        data = hcl2.loads(text)
    except (LarkError, ValueError, TypeError, RecursionError) as error:
        builder.fallback(text, meta, type(error).__name__)
        return
    from rag_config import keys_of
    for kind, blocks in data.items():
        if kind not in {'resource', 'data', 'module', 'variable', 'output', 'provider', 'locals', 'terraform'} or not isinstance(blocks, list):
            continue
        for block in blocks:
            if not isinstance(block, dict):
                continue
            if kind in {'resource', 'data'}:
                entries = [(f'{type_name}.{name}', body) for type_name, definitions in block.items()
                           if isinstance(definitions, dict) for name, body in definitions.items()]
            elif kind in {'locals', 'terraform'}:
                entries = [(kind, block)]
            else:
                entries = list(block.items())
            for name, body in entries:
                builder.add(json.dumps(body, ensure_ascii=False, indent=2, default=str), 'terraform_block', meta,
                            resource_kind=kind, resource_name=name, resource_keys=[kind, name, f'{kind}/{name}'],
                            config_path=f'{kind}.{name}', object_keys=keys_of(body), parse_status='parsed')
    builder.add(text, 'terraform_source', meta, object_keys=keys_of(data), parse_status='parsed')
