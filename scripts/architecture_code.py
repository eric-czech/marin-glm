"""Build both Architecture code views from one Python module without importing torch."""
import ast
import json
from fractions import Fraction
from html import escape
from io import StringIO
import keyword
from pathlib import Path
from textwrap import dedent
import tokenize

SOURCE = Path(__file__).resolve().parents[1] / 'site' / 'genomic_head.py'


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


def head_sketch(source):
    """Select whole definitions, preserving comments and whitespace inside each."""
    module = ast.parse(source)
    lines = source.splitlines()
    head, = [n for n in module.body if isinstance(n, ast.ClassDef) and n.name == 'GenomicHead']

    def extract(scope, name):
        node, = [n for n in scope.body if isinstance(n, ast.FunctionDef) and n.name == name]
        start = node.decorator_list[0].lineno if node.decorator_list else node.lineno
        return dedent('\n'.join(lines[start - 1:node.end_lineno]))

    return '\n\n'.join([extract(head, 'forward'), extract(module, 'objective'),
                         extract(module, 'coverage_ce'), extract(module, 'balanced_base_ce')]) + '\n'


def code_panel(label, source):
    return (f'<div class="head-code"><div class="code-bar"><span>{label}</span>'
            f'<button type="button" class="copy-code" aria-label="Copy {label}" '
            'aria-live="polite">Copy code</button></div>'
            f'<pre tabindex="0" role="region" aria-label="{label}"><code>'
            + highlight_python(source) + '</code></pre></div>')


def coverage_edges(source):
    """Fraction boundaries for the default K in bin_limits, without importing torch."""
    config = next(n for n in ast.parse(source).body
                  if isinstance(n, ast.ClassDef) and n.name == 'HeadConfig')
    bins = next(n for n in config.body
                if isinstance(n, ast.AnnAssign) and n.target.id == 'coverage_bins')
    return [Fraction(0)] + [Fraction(1, 2**r) for r in reversed(range(ast.literal_eval(bins.value)))]


def coverage_table(source):
    edges = coverage_edges(source)
    pct = [f'{100 * float(x):.4f}'.rstrip('0').rstrip('.') for x in edges]
    rows = [
        f'<tr><th scope="row">{i}</th><td>({edges[i-1]}, {edges[i]}]</td>'
        f'<td>{pct[i-1]}–{pct[i]}%</td></tr>'
        for i in range(1, len(edges))
    ]
    half = (len(rows) + 1) // 2
    tables = []
    for start in range(0, len(rows), half):
        group = rows[start:start + half]
        tables.append(
            f'<table aria-label="Positive coverage bins {start+1} to {start+len(group)}">'
            '<thead><tr><th scope="col">Bin</th><th scope="col">Exact fraction</th>'
            '<th scope="col">Approx. coverage</th></tr></thead><tbody>'
            + ''.join(group) + '</tbody></table>')
    return '<div class="coverage-bins">' + ''.join(tables) + '</div>'


def class_key(source):
    registry = json.loads((SOURCE.parents[1] / "data/support/site/genomic-classes.json").read_text())
    rows = registry["classes"]
    types = next(ast.literal_eval(n.value) for n in ast.parse(source).body
                 if isinstance(n, ast.Assign) and n.targets[0].id == "TYPES")
    if (tuple(r["id"] for r in rows) != ("neutral", *types)
            or [r["index"] for r in rows] != list(range(len(rows)))):
        raise ValueError("The standalone head and class registry disagree.")
    groups = []
    for group, label in registry["parents"].items():
        entries = " · ".join(
            f'<span title="{escape(r["definition"])}">{r["index"]} '
            f'<code class="feature-label">{escape(r["id"])}</code></span>'
            for r in rows if r["parent_id"] == group)
        groups.append(f'<div><b>{escape(label)}</b> {entries}</div>')
    return ('<b>Marginal columns</b> · Rows of q and columns of p omit neutral. '
            'Subtract one from the index for each feature’s column and joint-state bit.'
            '<div class="class-key">' + "".join(groups) + '</div>')


def render_architecture(markup):
    source = SOURCE.read_text(encoding='utf-8')
    markup = markup.replace('__CLASS_KEY__', class_key(source))
    markup = markup.replace('__COVERAGE_BINS__', coverage_table(source))
    for marker, label, code in [
        ('__HEAD_SKETCH__', 'PyTorch pseudocode', head_sketch(source)),
        ('__HEAD_SOURCE__', 'PyTorch implementation', source),
    ]:
        if markup.count(marker) != 1:
            raise ValueError(f'Expected one {marker} in the Architecture template.')
        markup = markup.replace(marker, code_panel(label, code))
    return markup
