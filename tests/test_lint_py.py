"""Tests for the Python source linter."""

import tempfile
import unittest
from pathlib import Path

from scripts.lint_py import iter_python_files, lint_python_file


class LintPyTests(unittest.TestCase):
    """Test Python file discovery and docstring enforcement."""

    def test_lint_python_file_reports_missing_module_docstring(self):
        """Missing module docstrings produce a line-one finding."""

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.py"
            path.write_text("def sample():\n    pass\n", encoding="utf-8")

            issues = lint_python_file(path)

            self.assertTrue(any(issue.message == "missing module docstring" for issue in issues))
            self.assertTrue(any("function 'sample'" in issue.message for issue in issues))

    def test_iter_python_files_excludes_external_directory(self):
        """External dependencies are excluded from default discovery."""

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "source.py").write_text('"""Source."""\n', encoding="utf-8")
            external = root / "external"
            external.mkdir()
            (external / "dependency.py").write_text('"""Dependency."""\n', encoding="utf-8")

            paths = iter_python_files([root])

            self.assertEqual(paths, [root.resolve() / "source.py"])

    def test_lint_python_file_accepts_documented_source(self):
        """Module, class, and function docstrings satisfy the lint."""

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "sample.py"
            path.write_text(
                '"""Sample module."""\n\n'
                "class Sample:\n"
                '    """Sample class."""\n\n'
                "    def method(self):\n"
                '        """Sample method."""\n',
                encoding="utf-8",
            )

            issues = lint_python_file(path)

            self.assertEqual(issues, [])


if __name__ == "__main__":
    unittest.main()
