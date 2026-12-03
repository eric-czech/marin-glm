"""Color the Architecture page's Python example at build time, without dependencies."""
from html import escape, unescape
from io import StringIO
import keyword
import tokenize


def highlight_python(source):
    # Keep the original spacing and newlines between tokens intact for copying.
    lines = source.splitlines(keepends=True)
    starts = [0]
    for line in lines:
        starts.append(starts[-1] + len(line))
    kinds = {tokenize.STRING: 'string', tokenize.NUMBER: 'literal', tokenize.COMMENT: 'comment'}
    parts = []
    cursor = 0
    for token in tokenize.generate_tokens(StringIO(source).readline):
        kind = kinds.get(token.type)
        if token.type == tokenize.NAME:
            name = token.string
            if name in ('True', 'False', 'None') or name.isupper():
                kind = 'literal'
            elif keyword.iskeyword(name):
                kind = 'keyword'
            elif name[0].isupper() or name in ('int', 'float', 'bool'):
                kind = 'type'
            elif token.line[token.end[1]:].lstrip().startswith('('):
                kind = 'call'
        if kind:
            start = starts[token.start[0] - 1] + token.start[1]
            end = starts[token.end[0] - 1] + token.end[1]
            parts.append(escape(source[cursor:start]))
            parts.append(f'<span class="py-{kind}">{escape(source[start:end])}</span>')
            cursor = end
    return ''.join(parts) + escape(source[cursor:])


def render_architecture(markup):
    before, example = markup.split('<pre><code>')
    code, after = example.split('</code></pre>')
    opening = '<pre tabindex="0" role="region" aria-label="PyTorch source"><code>'
    return before + opening + highlight_python(unescape(code)) + '</code></pre>' + after
