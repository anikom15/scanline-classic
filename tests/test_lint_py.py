"""Tests for the Python source linter."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.lint_py import iter_python_files, lint_python_file, main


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

    def test_iter_python_files_excludes_var_directory(self):
        """Local benchmark worktrees are excluded from default discovery."""

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "source.py").write_text('"""Source."""\n', encoding="utf-8")
            var = root / "var"
            var.mkdir()
            (var / "benchmark.py").write_text("print 'legacy syntax'\n", encoding="utf-8")

            paths = iter_python_files([root])

            self.assertEqual(paths, [root.resolve() / "source.py"])

    def test_iter_python_files_skips_frozen_evidence_snapshots(self):
        """Evidence snapshots are skipped, but the archive script is linted."""

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir).resolve()
            snapshot = root / "evidence" / "subject"
            snapshot.mkdir(parents=True)
            (snapshot / "runner.py").write_text("value = 1\n", encoding="utf-8")
            script = root / "evidence" / "archive.py"
            script.write_text('"""Script."""\n', encoding="utf-8")

            with mock.patch("scripts.lint_py.ROOT", root):
                paths = iter_python_files([root])

            self.assertEqual(paths, [script])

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

    def test_invalid_syntax_reports_the_source_line(self):
        """Syntax errors are findings rather than uncaught exceptions."""
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "broken.py"
            path.write_text('"""Module."""\ndef broken(:\n', encoding="utf-8")
            issues = lint_python_file(path)
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].line, 2)
        self.assertIn("syntax error", issues[0].message)

    def test_main_reports_failure_and_honors_exclusion(self):
        """CLI status reflects findings and excludes the named directory."""
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / "valid.py").write_text('"""Module."""\n', encoding="utf-8")
            ignored = root / "ignored"
            ignored.mkdir()
            (ignored / "bad.py").write_text("value = 1\n", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main([str(root)]), 1)
                self.assertEqual(main([str(root), "--exclude-dir", "ignored"]), 0)


if __name__ == "__main__":
    unittest.main()
