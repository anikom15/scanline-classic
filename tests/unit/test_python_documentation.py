"""Check documentation of the project's Python source functions."""

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def undocumented_functions(source):
    """Find functions and methods without a nonempty docstring, except main."""
    tree = ast.parse(source)
    return [
        (node.lineno, node.name)
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name != 'main'
        and not ast.get_docstring(node)
    ]


class PythonDocumentationTests(unittest.TestCase):
    """Enforce docstrings on handwritten Python functions and methods."""

    def test_source_functions_have_docstrings(self):
        """Check root scripts and Python sources in scripts and tools."""
        files = sorted(ROOT.glob('*.py'))
        for directory in ('scripts', 'tools'):
            files.extend(sorted((ROOT / directory).rglob('*.py')))
        errors = []
        for path in files:
            errors.extend(
                f'{path.relative_to(ROOT)}:{line}: {name}'
                for line, name in undocumented_functions(path.read_text(encoding='utf-8'))
            )
        self.assertEqual(errors, [], '\n'.join(errors))

    def test_nested_and_async_functions_are_checked(self):
        """Check nested, async, and empty docstrings while exempting main."""
        source = (
            'def main():\n'
            '    async def nested():\n'
            '        pass\n'
            'def documented():\n'
            '    """Describes the function."""\n'
            'def empty():\n'
            '    ""\n'
        )
        self.assertEqual(undocumented_functions(source), [(6, 'empty'), (2, 'nested')])
