"""Check the displayed code without requiring PyTorch to build the site."""
import ast
import re
import unittest
from html import unescape

from scripts.architecture_code import SOURCE, render_architecture


class ArchitectureCodeTest(unittest.TestCase):
    def test_sketch_matches_full_source(self):
        template = SOURCE.with_name('architecture.html').read_text(encoding='utf-8')
        html = render_architecture(template)
        blocks = re.findall(r'<pre[^>]*><code>(.*?)</code></pre>', html, flags=re.S)
        sketch, full = [unescape(re.sub(r'</?span[^>]*>', '', block)) for block in blocks]
        self.assertEqual(full, SOURCE.read_text(encoding='utf-8'))
        compile(full, str(SOURCE), 'exec')
        definitions = {node.name: node for node in ast.walk(ast.parse(full))
                       if isinstance(node, ast.FunctionDef)}
        shown = ast.parse(sketch).body
        self.assertEqual([n.name for n in shown], ['forward', 'objective', 'coverage_ce', 'balanced_base_ce'])
        for node in shown:
            self.assertEqual(ast.dump(node), ast.dump(definitions[node.name]))
