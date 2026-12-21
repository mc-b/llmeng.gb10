"""Notebook cell structure; cell-local line numbers. No outputs or execution."""
import ast
import io
import json
import re
import tokenize

from rag_markdown import markdown_records
from rag_structures import normalise_language


def mask_magics(text):
    """Mask standalone IPython syntax without interpreting strings or invoking IPython.

    Complex assignment/continuation magics are left to the explicit fallback.
    """
    try:
        ast.parse(text)
        return text, []  # valid Python, including a continued modulo expression
    except (SyntaxError, ValueError):
        pass
    protected = set()
    depth = 0
    last_line = 0
    fstrings = []
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if depth and token.start[0] > last_line:
                protected.update(range(last_line+1, token.start[0]+1))
            last_line = max(last_line, token.end[0])
            kind = tokenize.tok_name.get(token.type)
            if token.type == tokenize.STRING:
                protected.update(range(token.start[0]+1, token.end[0]+1))
            elif kind == 'FSTRING_START':
                fstrings.append(token.start[0])
            elif kind == 'FSTRING_END' and fstrings:
                protected.update(range(fstrings.pop()+1, token.end[0]+1))
            elif token.type == tokenize.OP:
                if token.string in ('(', '[', '{'):
                    depth += 1
                elif token.string in (')', ']', '}'):
                    depth = max(0, depth-1)
    except (tokenize.TokenError, IndentationError):
        return text, []
    lines = text.splitlines(keepends=True)
    magics = []
    for i, line in enumerate(lines, 1):
        if i in protected or (i > 1 and lines[i-2].rstrip().endswith("\\")):
            continue
        if re.match(r'^[ \t]*[%!](?![=])', line):
            # Do not turn a multiline magic into an apparent valid Python program.
            if line.rstrip().endswith('\\'):
                return text, []
            magics.append((i, line.rstrip('\r\n')))
            lines[i-1] = re.sub(r'^([ \t]*)[^\r\n]+', r'\1pass', line)
    return ''.join(lines), magics


def notebook_records(builder, text):
    # Reading JSON directly avoids generated IDs, validation-side mutations and outputs.
    nb = json.loads(text)
    if not isinstance(nb, dict) or nb.get('nbformat') != 4 or not isinstance(nb.get('cells'), list):
        raise ValueError('Only Jupyter notebook format 4 is supported')
    metadata = nb.get('metadata', {})
    info = metadata.get('language_info', {})
    kernel = metadata.get('kernelspec', {})
    language = normalise_language(info.get('name') or kernel.get('language') or 'python')
    headings = []
    for i, cell in enumerate(nb['cells'], 1):
        source = cell.get('source', '')
        source = ''.join(source) if isinstance(source, list) else source
        cell_type = cell.get('cell_type')
        meta = {'cell_index': i, 'cell_id': cell.get('id'), 'cell_type': cell_type,
                'heading_path': [name for _, name in headings]}
        if cell_type == 'markdown':
            headings = markdown_records(builder, source, {**meta, 'origin': 'notebook_markdown'}, headings)
        elif cell_type == 'code':
            meta = {**meta, 'origin': 'notebook_cell'}
            first = source.split('\n', 1)[0]
            magic = re.fullmatch(r'\s*%%([\w-]+)(?:\s+.*)?', first)
            if magic:
                name = magic.group(1)
                body = source.partition('\n')[2]
                builder.add(first, 'notebook_magic', meta, language='ipython', commands=['%%'+name], start_line=1, end_line=1)
                if name in {'bash', 'sh', 'sql', 'javascript', 'html'}:
                    builder.embedded(body, name, meta, offset=1)
                elif name in {'time', 'timeit', 'capture', 'prun'} and language == 'python':
                    masked, magics = mask_magics(body)
                    builder.code(body, language, meta, offset=1, analysed_text=masked)
                    for line, command in magics:
                        magic_record(builder, command, meta, line+1)
                else:
                    builder.add(body, 'embedded_text', meta, language='text', parse_status='unparsed')
            elif language == 'python':
                masked, magics = mask_magics(source)
                builder.code(source, language, meta, analysed_text=masked)
                for line, command in magics:
                    magic_record(builder, command, meta, line)
            else:
                builder.embedded(source, language, meta)
        elif cell_type == 'raw':
            builder.add(source, 'notebook_raw', {**meta, 'origin': 'notebook_cell'}, language='text')


def magic_record(builder, command, meta, line):
    value = command.lstrip()
    prefix = value.split(maxsplit=1)[0]
    builder.add(command, 'notebook_magic', meta, language='ipython', commands=[prefix], start_line=line, end_line=line)
    if value.startswith('!'):
        builder.embedded(value[1:], 'bash', meta, offset=line-1)
    elif prefix == '%sx' or prefix == '%sc':
        # These IPython magics have their own argument semantics; do not infer a shell AST.
        pass
