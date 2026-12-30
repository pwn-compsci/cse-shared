"""Exercise the actual startup rendering loops without their service setup."""
import ast
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from jinja2 import Template


ROOT = Path(__file__).resolve().parent


def render_files(generator, files, context=None):
    tree = ast.parse(generator.read_text())
    loop = next(node for node in tree.body if isinstance(node, ast.For)
                and ast.unparse(node.iter) == 'args.files')
    code = compile(ast.Module(body=[loop], type_ignores=[]), str(generator), 'exec')
    exec(code, {'args': SimpleNamespace(files=[str(p) for p in files]),
                'Template': Template, 'context': context or {}, 'os': __import__('os')})


class FixtureNewlines(unittest.TestCase):
    def test_startup_preserves_fixture_contents(self):
        cases = [b'', b'\n', b'\n\n', b'a b\tc\n', b'a b\tc',
                 b'first\nlast\n', b'{{ value }}\n']
        for relative in ('common/problem_generator.py', 'common/bin/problem_generator.py'):
            with self.subTest(generator=relative), tempfile.TemporaryDirectory() as tmp:
                files = [Path(tmp) / f'fixture_{i}.dat' for i in range(len(cases))]
                for path, data in zip(files, cases):
                    path.write_bytes(data)
                render_files(ROOT / relative, files, {'value': 'rendered'})
                for path, data in zip(files, cases):
                    self.assertEqual(path.read_bytes(), data.replace(b'{{ value }}', b'rendered'))


if __name__ == '__main__':
    unittest.main()
