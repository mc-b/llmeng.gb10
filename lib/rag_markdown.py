"""CommonMark headings and fenced examples, using token source maps."""
from markdown_it import MarkdownIt


def markdown_records(builder, text, meta=None, initial_headings=()):
    meta = meta or {}
    lines = text.splitlines(keepends=True)
    tokens = MarkdownIt('commonmark').parse(text)
    headings = list(initial_headings)  # (level, title), also carried across notebook cells
    position = 0
    block_index = 0

    def context():
        return {**meta, 'heading_path': [name for _, name in headings],
                'heading': headings[-1][1] if headings else None}

    def prose(start, end):
        if end > start:
            builder.add(''.join(lines[start:end]), 'markdown_section', context(),
                        language='markdown', start_line=start+1, end_line=end)

    for i, token in enumerate(tokens):
        if token.map is None:
            continue
        start, end = token.map
        if token.type == 'heading_open' and token.level == 0:
            prose(position, start)
            level = int(token.tag[1:])
            name = tokens[i+1].content.strip() if i+1 < len(tokens) else ''
            headings = [(depth, title) for depth, title in headings if depth < level]
            headings.append((level, name))
            position = start
        elif token.type == 'fence':
            if start < position:
                continue
            prose(position, start)
            block_index += 1
            block_meta = {**context(), 'origin': 'markdown_example', 'block_index': block_index,
                          'block_start_line': start+1, 'block_end_line': end}
            # CommonMark content strips indentation in lists and blockquotes, but preserves line count.
            builder.embedded(token.content, token.info, block_meta, offset=start+1)
            position = end
    prose(position, len(lines))
    return headings
