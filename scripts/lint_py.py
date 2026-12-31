"""
Copyright 2025-2026 W. M. Martinez

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Lint Python source files for syntax and docstring requirements.
"""

from __future__ import annotations

import argparse
import ast
import sys
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXCLUDED_DIRS = {
    ".git",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
    ".tox",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "env",
    "external",
    "node_modules",
    "out",
    "out-trim",
    "var",
    "venv",
}


@dataclass(frozen=True)
class LintIssue:
    """A lint finding associated with a source file and line."""

    path: Path
    line: int
    message: str


def iter_python_files(
    roots: list[Path],
    excluded_dirs: set[str] | None = None,
) -> list[Path]:
    """Return sorted Python source files below the requested roots."""

    excluded = DEFAULT_EXCLUDED_DIRS if excluded_dirs is None else excluded_dirs
    paths: set[Path] = set()

    for root in roots:
        root = root.resolve()
        if root.is_file():
            if root.suffix.lower() == ".py":
                paths.add(root)
            continue

        if not root.is_dir():
            continue

        for path in root.rglob("*.py"):
            if any(part.lower() in excluded for part in path.parts):
                continue
            # Subfolders of evidence/ are frozen snapshots; its own files are linted.
            if ROOT / "evidence" in path.parent.parents:
                continue
            paths.add(path.resolve())

    return sorted(paths)


def lint_python_file(path: Path) -> list[LintIssue]:
    """Return syntax and docstring issues found in one Python source file."""

    issues: list[LintIssue] = []
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        return [LintIssue(path, 1, f"cannot read source: {error}")]

    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as error:
        line = error.lineno or 1
        return [LintIssue(path, line, f"syntax error: {error.msg}")]

    if ast.get_docstring(tree, clean=False) is None:
        issues.append(LintIssue(path, 1, "missing module docstring"))

    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if ast.get_docstring(node, clean=False) is None:
                issues.append(
                    LintIssue(path, node.lineno, f"class '{node.name}' has no docstring")
                )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if ast.get_docstring(node, clean=False) is None:
                issues.append(
                    LintIssue(path, node.lineno, f"function '{node.name}' has no docstring")
                )

    return sorted(issues, key=lambda issue: (issue.line, issue.message))


def lint_python_files(paths: list[Path]) -> list[LintIssue]:
    """Lint a list of Python source files and return all findings."""

    issues: list[LintIssue] = []
    for path in paths:
        issues.extend(lint_python_file(path))
    return issues


def build_argument_parser() -> argparse.ArgumentParser:
    """Create the command-line argument parser."""

    parser = argparse.ArgumentParser(
        description="Lint Python source files for syntax and docstrings.",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        help="Python files or directories to lint (default: repository root)",
    )
    parser.add_argument(
        "--exclude-dir",
        action="append",
        default=[],
        metavar="NAME",
        help="Additional directory name to exclude",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the Python linter from the command line."""

    args = build_argument_parser().parse_args(argv)
    roots = args.paths or [ROOT]
    excluded_dirs = DEFAULT_EXCLUDED_DIRS | {
        name.lower() for name in args.exclude_dir
    }
    paths = iter_python_files(roots, excluded_dirs)

    if not paths:
        print("No Python files found.")
        return 0

    issues = lint_python_files(paths)
    for issue in issues:
        print(f"{issue.path}:{issue.line}: {issue.message}")

    if issues:
        print(f"Found {len(issues)} issue(s) in {len(paths)} Python file(s).")
        return 1

    print(f"Linted {len(paths)} Python file(s): no issues found.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
