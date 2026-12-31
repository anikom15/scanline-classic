#
# Copyright (C) 2025-2026 W. M. Martinez
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <https://www.gnu.org/licenses/>.


"""Shader-linter file processing and command-line orchestration."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .constants import (
    DEFAULT_SHADER_DIR,
    FP64_EMULATION_PATTERN,
    NATIVE_FP64_PATTERN,
    PSEUDO64_IMPLEMENTATION_PATHS,
    PSEUDO64_REGISTRATIONS_PATH,
    ROOT,
)
from .models import LintIssue
from .push_layout import check_block_order_and_push_budget, check_mvp_compatibility, structural_autofix_push_ubo
from .registration import check_pseudo64_registrations
from .rules import (
    check_control_kr_braces, check_header_section_order, check_options_include_requirement,
    check_transitive_options_order, check_unconditional_preprocessor_directives,
    check_unused_includes,
)
from .stages import (
    check_shader_coordinate_convention, check_shader_stage_flow, check_vertex_position,
)
from .utils import iter_shader_files, strip_comments_lines


def lint_one_file(
    path: Path,
    fix: bool,
    strict_structure: bool,
    fix_structure: bool,
    dry_run: bool,
    *,
    shader_root: Path | None = None,
) -> tuple[list[LintIssue], bool]:
    """Lint and optionally fix one shader/include file.

    Args:
        fix: Apply whitespace, tab, blank-line, and trailing-newline fixes.
        strict_structure: Enable structural checks.
        fix_structure: Apply supported strict structural block autofixes.
        dry_run: Report potential structural/formatting changes without writing.
        shader_root: Root used to identify production shader sources. Defaults to
            the repository's standard shader directory.

    Returns:
        ``(issues, changed)``; ``changed`` means an autofix would apply or did
        apply. In dry-run mode, changed files are marked without being written.

    Side effects:
        Reads ``path`` once. When ``fix`` or ``fix_structure`` requests a real
        write and ``dry_run`` is false, rewrites the file in UTF-8 with LF newlines.
        It does not edit shader files in dry-run mode.
    """
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines()
    issues: list[LintIssue] = []
    changed = False

    production_root = shader_root or DEFAULT_SHADER_DIR
    try:
        production_relative = path.resolve().relative_to(production_root.resolve()).as_posix()
    except ValueError:
        production_relative = None
    if production_relative is not None and production_relative not in PSEUDO64_IMPLEMENTATION_PATHS:
        source_without_comments = "\n".join(strip_comments_lines(lines))
        if NATIVE_FP64_PATTERN.search(source_without_comments):
            issues.append(LintIssue(
                path=path,
                line=1,
                message="Production shader source contains a native FP64 type",
            ))
        if FP64_EMULATION_PATTERN.search(source_without_comments):
            issues.append(LintIssue(
                path=path,
                line=1,
                message="Production shader source contains identifiable FP64 emulation",
            ))

    if fix_structure and strict_structure and path.suffix.lower() == ".slang":
        for _ in range(3):
            lines, struct_changed = structural_autofix_push_ubo(lines)
            if not struct_changed:
                break
            changed = True

    fixed_lines: list[str] = []
    blank_run = 0

    for idx, original_line in enumerate(lines):
        line = original_line

        if line.rstrip(" \t") != line:
            if not fix:
                issues.append(LintIssue(path=path, line=idx + 1, message="Trailing whitespace"))
            if fix:
                line = line.rstrip(" \t")

        if "\t" in line:
            if not fix:
                issues.append(
                    LintIssue(
                        path=path,
                        line=idx + 1,
                        message="Tab character found (spaces-only style required)",
                    )
                )
            if fix:
                line = line.replace("\t", "    ")

        if line.strip() == "":
            blank_run += 1
            if blank_run > 2:
                if not fix:
                    issues.append(
                        LintIssue(
                            path=path,
                            line=idx + 1,
                            message="More than 2 consecutive blank lines",
                        )
                    )
                if fix:
                    continue
        else:
            blank_run = 0

        fixed_lines.append(line)

    check_control_kr_braces(path, lines, issues)
    check_unconditional_preprocessor_directives(path, lines, issues)
    if strict_structure or path.suffix.lower() == ".inc":
        check_shader_stage_flow(path, lines, issues)
    check_shader_coordinate_convention(path, lines, issues)
    if strict_structure:
        check_transitive_options_order(path, lines, issues)
        check_header_section_order(path, lines, issues)
        check_unused_includes(path, lines, issues)
    else:
        check_options_include_requirement(path, lines, issues)

    if path.suffix.lower() == ".slang":
        check_vertex_position(path, lines, issues)
        check_block_order_and_push_budget(path, lines, issues, strict_structure=strict_structure)
    check_mvp_compatibility(path, lines, issues)

    output_text = "\n".join(fixed_lines)
    if lines:
        output_text += "\n"

    if not raw.endswith("\n"):
        if not fix:
            issues.append(LintIssue(path=path, line=max(1, len(lines)), message="Missing trailing newline at end of file"))
        if fix:
            if not output_text.endswith("\n"):
                output_text += "\n"

    if (fix or fix_structure) and output_text != raw:
        if not dry_run:
            path.write_text(output_text, encoding="utf-8", newline="\n")
        changed = True

    return issues, changed


def parse_args() -> argparse.Namespace:
    """Parse linter command-line arguments and return the namespace."""
    parser = argparse.ArgumentParser(description="Lint shader formatting in shaders/ (*.slang, *.inc)")
    parser.add_argument(
        "--root",
        type=Path,
        default=DEFAULT_SHADER_DIR,
        help="Shader root directory (default: %(default)s)",
    )
    parser.add_argument(
        "--fix",
        action="store_true",
        help="Apply safe autofixes (tabs to spaces, trailing whitespace, blank-run reduction, EOF newline)",
    )
    parser.add_argument(
        "--strict-structure",
        action="store_true",
        help="Enable stricter shader-structure checks (stage flow, universal declarations, push/UBO ordering/budget, unused includes)",
    )
    parser.add_argument(
        "--fix-structure",
        action="store_true",
        help=(
            "Apply structural autofixes for push/UBO placement in strict mode "
            "using fragment-priority + rough complexity scoring"
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview changes for any fix mode without writing files",
    )
    parser.add_argument(
        "--max-errors",
        type=int,
        default=200,
        help="Maximum number of errors to print (default: %(default)s)",
    )
    return parser.parse_args()


def main() -> int:
    """Lint discovered shader files and return a process exit status.

    Returns:
        Zero when lint passes, one when findings are reported, or two when the
        resolved shader root is invalid.

    Side effects:
        Discovers and reads shader files; optional fix modes can rewrite them.
        Prints findings and summary text to stdout/stderr as implemented.
    """
    args = parse_args()
    root = args.root.resolve()

    if not root.exists() or not root.is_dir():
        print(f"Error: shader root not found or not a directory: {root}", file=sys.stderr)
        return 2

    files = iter_shader_files(root)
    all_issues: list[LintIssue] = []
    if root == DEFAULT_SHADER_DIR.resolve():
        check_pseudo64_registrations(root, PSEUDO64_REGISTRATIONS_PATH, all_issues)
    if not files and not all_issues:
        print(f"No shader files found under {root}")
        return 0

    changed_files = 0
    changed_paths: list[Path] = []
    for path in files:
        issues, changed = lint_one_file(
            path,
            fix=args.fix,
            strict_structure=args.strict_structure,
            fix_structure=args.fix_structure,
            dry_run=args.dry_run,
        )
        all_issues.extend(issues)
        if changed:
            changed_files += 1
            changed_paths.append(path)

    for issue in all_issues[: args.max_errors]:
        rel = issue.path.relative_to(ROOT)
        print(f"{rel}:{issue.line}: {issue.message}")

    if len(all_issues) > args.max_errors:
        print(f"... {len(all_issues) - args.max_errors} more issue(s) not shown")

    checked_count = len(files)
    fix_mode_active = args.fix or args.fix_structure

    def _print_dry_run_changed_list() -> None:
        """Print paths that a dry-run fix mode would modify."""
        if not args.dry_run or not fix_mode_active or not changed_paths:
            return
        print("Files that would be modified:")
        for path in changed_paths:
            rel = path.relative_to(ROOT)
            print(f"  - {rel}")

    if all_issues:
        print(f"\nLint failed: {len(all_issues)} issue(s) across {checked_count} file(s).")
        if fix_mode_active:
            if args.dry_run:
                print(f"Dry run: {changed_files} file(s) would be autofixed.")
                _print_dry_run_changed_list()
            else:
                print(f"Autofixed {changed_files} file(s) where safe fixes were possible.")
        return 1

    print(f"Lint passed: checked {checked_count} file(s).")
    if fix_mode_active:
        if args.dry_run:
            print(f"Dry run: {changed_files} file(s) would be autofixed.")
            _print_dry_run_changed_list()
        else:
            print(f"Autofixed {changed_files} file(s).")
    return 0
