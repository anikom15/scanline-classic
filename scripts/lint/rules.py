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


"""Formatting, preprocessor, header, and include lint rules."""

from __future__ import annotations

import contextlib
import io
import re
import tempfile
from functools import lru_cache
from pathlib import Path

if __package__ == "lint":
    from generate_filter_taps import generate_filter_taps
    from generate_timing_profiles import generate_timing_profiles
else:
    from ..generate_filter_taps import generate_filter_taps
    from ..generate_timing_profiles import generate_timing_profiles
from .constants import (
    ALLOW_UNUSED_INCLUDE_DIRECTIVE,
    CONTROL_PATTERN,
    COPYRIGHT_START_PATTERN,
    DEFAULT_SHADER_DIR,
    DO_PATTERN,
    ELSE_PATTERN,
    FILENAME_COMMENT_PATTERN,
    INCLUDE_OPTIONS_CFG_PATTERN,
    INCLUDE_PATTERN,
    MAIN_FUNCTION_PATTERN,
    OPTION_TOKEN_PATTERN,
    PRAGMA_FORMAT_PATTERN,
    PRAGMA_NAME_PATTERN,
    PRAGMA_PARAMETER_PATTERN,
    PRAGMA_PARAMETER_SYMBOL_PATTERN,
    PREPROCESSOR_CHECK_PATTERN,
    PREPROCESSOR_CONDITIONAL_END_PATTERN,
    PREPROCESSOR_CONDITIONAL_START_PATTERN,
    PREPROCESSOR_PRAGMA_INCLUDE_PATTERN,
    ROOT,
    VALID_OPTIONS,
    VERSION_PATTERN,
)
from .models import LintIssue
from .stages import resolve_shader_include_path
from .utils import find_next_significant, has_word, strip_comments_lines


def check_control_kr_braces(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Check K&R spacing and placement for control-flow braces.

    Args:
        path: Shader/include file being checked.
        lines: Source lines to scan.
        issues: Mutable lint-result list receiving findings.

    Returns:
        ``None``.

    Side effects:
        Appends one or two findings for a malformed brace and does not modify lines.
    """
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        control_match = CONTROL_PATTERN.match(line)
        is_else = ELSE_PATTERN.match(line) is not None
        is_do = DO_PATTERN.match(line) is not None
        if not control_match and not is_else and not is_do:
            continue

        if "{" in stripped:
            if re.search(r"\S\{", stripped):
                issues.append(
                    LintIssue(
                        path=path,
                        line=idx + 1,
                        message="K&R brace style: expected a space before '{' in control statement",
                    )
                )
            continue

        nxt = find_next_significant(lines, idx + 1)
        if not nxt:
            continue

        next_idx, next_line = nxt
        if next_line.strip() == "{":
            keyword = "else" if is_else else "do" if is_do else control_match.group(1)
            issues.append(
                LintIssue(
                    path=path,
                    line=idx + 1,
                    message=f"K&R brace style: move '{{' onto the same line as '{keyword}'",
                )
            )
            issues.append(
                LintIssue(
                    path=path,
                    line=next_idx + 1,
                    message="Opening brace should not be on a standalone line for control-flow blocks",
                )
            )


def check_unconditional_preprocessor_directives(
    path: Path, lines: list[str], issues: list[LintIssue]
) -> None:
    """Reject pragmas and includes nested inside preprocessor conditionals.

    Shader extensions inspect pragma and include directives independently of
    conditional compilation, so nesting them makes shader metadata ambiguous.
    """
    conditional_depth = 0
    cleaned = strip_comments_lines(lines)

    for idx, line in enumerate(cleaned):
        directive_match = PREPROCESSOR_PRAGMA_INCLUDE_PATTERN.match(line)
        if directive_match and conditional_depth > 0:
            directive = f"#{directive_match.group(1)}"
            issues.append(LintIssue(
            path=path,
            line=idx + 1,
            message=(
                f"Conditional {directive} directive is ambiguous; move it outside "
                "preprocessor conditionals"
            ),
            ))

        if PREPROCESSOR_CONDITIONAL_START_PATTERN.match(line):
            conditional_depth += 1
        elif PREPROCESSOR_CONDITIONAL_END_PATTERN.match(line):
            conditional_depth = max(conditional_depth - 1, 0)


def check_options_include_requirement(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Require and order the options include before OPTION checks.

    Args:
        path: File being checked; behavior is restricted to .slang files.
        lines: Source lines containing preprocessor checks/includes.
        issues: Mutable lint-result list receiving findings.

    Returns:
        ``None``.

    Side effects:
        Appends missing/include-order findings and reads no files.
    """
    if path.suffix.lower() != ".slang":
        return

    option_lines: list[tuple[int, set[str]]] = []
    for idx, line in enumerate(lines):
        if not PREPROCESSOR_CHECK_PATTERN.match(line):
            continue
        found = set(OPTION_TOKEN_PATTERN.findall(line))
        if found:
            option_lines.append((idx + 1, found))

    if not option_lines:
        return

    include_line = next(
        (idx + 1 for idx, line in enumerate(lines) if INCLUDE_OPTIONS_CFG_PATTERN.match(line)),
        None,
    )

    if include_line is not None:
        first_option_line = option_lines[0][0]
        if include_line > first_option_line:
            issues.append(
                LintIssue(
                    path=path,
                    line=first_option_line,
                    message=(
                        "Options include order violation: "
                        "the optional config/options.cfg include "
                        "must appear before any OPTION preprocessor check"
                    ),
                )
            )
        return

    used_options = sorted({name for _, names in option_lines for name in names})
    known_options = [name for name in used_options if name in VALID_OPTIONS]

    if known_options:
        used_desc = ", ".join(known_options)
    else:
        used_desc = ", ".join(used_options)

    issues.append(
        LintIssue(
            path=path,
            line=option_lines[0][0],
            message=(
                "Missing required options include: OPTION preprocessor check(s) detected "
                f"({used_desc}) but file is missing the optional config/options.cfg include"
            ),
        )
    )


@lru_cache(maxsize=1)
def generated_shader_includes() -> dict[str, list[str]]:
    """Generate the build-only includes in a temporary directory for linting."""
    with tempfile.TemporaryDirectory() as temp_dir:
        output = Path(temp_dir)
        with contextlib.redirect_stdout(io.StringIO()):
            generate_filter_taps(ROOT, output)
            generate_timing_profiles(ROOT, output)
        return {
            name: (output / name).read_text(encoding="utf-8").splitlines()
            for name in ("filter-taps.inc", "rf-taps.inc", "rf-cheb-taps.inc",
                         "timing-selection.inc", "timing-raster.inc",
                         "timing-line-standard.inc",
                         "timing-properties.inc", "timing-presentation-fast.inc",
                         "timing-presentation.inc", "timing-sample-data.inc",
                         "timing-storage-data.inc", "timing-carrier-data.inc",
                         "timing-field-rate.inc")
        }


def check_transitive_options_order(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Check that options are loaded before OPTION checks in the include-expanded shader."""
    if path.suffix.lower() != ".slang":
        return

    shader_root = DEFAULT_SHADER_DIR.resolve()
    stack: set[Path] = set()

    def scan(current: Path, source: list[str], options_seen: bool, anchor: int | None) -> bool:
        """Follow includes in order and track whether options have been loaded."""
        current = current.resolve()
        stack.add(current)
        for idx, line in enumerate(strip_comments_lines(source), 1):
            report_line = anchor if anchor is not None else idx
            if INCLUDE_OPTIONS_CFG_PATTERN.match(line):
                options_seen = True
            elif PREPROCESSOR_CHECK_PATTERN.match(line) and OPTION_TOKEN_PATTERN.search(line):
                if not options_seen:
                    issues.append(LintIssue(
                        path, report_line,
                        f"Options include order violation: {current.name}:{idx} checks an OPTION "
                        "before the optional options include",
                    ))
                    break
            else:
                match = INCLUDE_PATTERN.match(line)
                if not match:
                    continue
                target = match.group(1)
                include_path = (current.parent / target).resolve()
                include_lines: list[str]
                if (include_path.parent == shader_root / "include" and
                        include_path.name in generated_shader_includes()):
                    include_lines = generated_shader_includes()[include_path.name]
                elif include_path.is_file():
                    include_lines = include_path.read_text(encoding="utf-8").splitlines()
                else:
                    issues.append(LintIssue(
                        path, report_line, f"Shader include not found: '{target}' in {current.name}:{idx}",
                    ))
                    break
                if include_path in stack:
                    issues.append(LintIssue(
                        path, report_line, f"Shader include cycle at {current.name}:{idx}: '{target}'",
                    ))
                    break
                issue_count = len(issues)
                options_seen = scan(include_path, include_lines, options_seen, report_line)
                if len(issues) != issue_count:
                    break
        stack.remove(current)
        return options_seen

    scan(path, lines, False, None)


def check_header_section_order(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Validate filename, copyright, and optional-header ordering.

    Args:
        path: Shader file being checked.
        lines: Source lines to validate.
        issues: Mutable lint-result list receiving findings.

    Returns:
        ``None``.

    Invariants:
        .slang strict headers require the filename comment immediately after
        ``#version``, the separator/copyright sequence, and directive ordering.

    Side effects:
        Appends findings only and does not modify source.
    """
    if path.suffix.lower() != ".slang" or not lines:
        return

    version_idx = next((idx for idx, line in enumerate(lines) if VERSION_PATTERN.match(line)), None)
    if version_idx is None:
        return

    if version_idx != 0:
        issues.append(LintIssue(
            path=path, line=version_idx + 1,
            message="Header order violation: '#version' must be the first line",
        ))

    expected_filename_line = version_idx + 2
    if expected_filename_line >= len(lines):
        issues.append(
            LintIssue(
                path=path,
                line=version_idx + 1,
                message="Missing filename identifier comment after '#version'",
            )
        )
        return

    filename_match = FILENAME_COMMENT_PATTERN.match(lines[expected_filename_line])
    if filename_match is None:
        issues.append(
            LintIssue(
                path=path,
                line=min(version_idx + 2, len(lines)),
                message="Header order violation: expected '// Filename: <file-name>' immediately after '#version'",
            )
        )
        return

    declared_filename = filename_match.group("filename")
    if declared_filename != path.name:
        issues.append(
            LintIssue(
                path=path,
                line=expected_filename_line + 1,
                message=(
                    "Filename identifier mismatch: "
                    f"expected '// Filename: {path.name}' but found '// Filename: {declared_filename}'"
                ),
            )
        )

    separator_idx = expected_filename_line + 1
    if separator_idx >= len(lines) or lines[separator_idx].strip() != "//":
        issues.append(
            LintIssue(
                path=path,
                line=min(separator_idx + 1, len(lines)),
                message="Header order violation: expected blank comment line '//' after the filename identifier",
            )
        )
        return

    copyright_idx = next((idx for idx, line in enumerate(lines) if COPYRIGHT_START_PATTERN.match(line)), None)
    if copyright_idx is None:
        issues.append(
            LintIssue(
                path=path,
                line=version_idx + 1,
                message="Missing copyright declaration comment block after filename identifier",
            )
        )
        return

    if copyright_idx != separator_idx + 1:
        issues.append(
            LintIssue(
                path=path,
                line=copyright_idx + 1,
                message="Header order violation: copyright block must start immediately after the blank comment line following the filename identifier",
            )
        )

    for idx in range(copyright_idx):
        if idx == version_idx:
            continue
        if idx == expected_filename_line:
            continue
        if idx == separator_idx:
            continue
        stripped = lines[idx].strip()
        if not stripped:
            continue
        if stripped:
            issues.append(
                LintIssue(
                    path=path,
                    line=idx + 1,
                    message="Header order violation: only '#version', '// Filename: ...', and a blank comment line may appear above the copyright declaration block",
                )
            )
            break

    section_end = copyright_idx
    while section_end < len(lines) and lines[section_end].lstrip().startswith("//"):
        section_end += 1

    seen_format = False

    for idx in range(section_end, len(lines)):
        stripped = lines[idx].strip()
        if not stripped:
            continue

        if PRAGMA_NAME_PATTERN.match(lines[idx]):
            if seen_format:
                issues.append(LintIssue(
                    path=path, line=idx + 1,
                    message="Header section order violation: '#pragma name' must precede '#pragma format'",
                ))
                break
        elif PRAGMA_FORMAT_PATTERN.match(lines[idx]):
            seen_format = True
        elif (INCLUDE_PATTERN.match(lines[idx]) or
              lines[idx].lstrip().startswith("#pragma include_optional") or
              PRAGMA_PARAMETER_PATTERN.match(lines[idx])):
            continue
        else:
            break


def collect_include_exports(include_path: Path) -> set[str]:
    """Return #pragma parameter symbol names exported by an include file.

    Only collects parameter identifiers declared with '#pragma parameter'.
    General #define macros are intentionally excluded: they are often internal
    constants used inside functions defined in the same file and are not
    expected to appear by name in the host shader.
    Does not recurse into transitive includes to keep the check focused.
    Args:
        include_path: Include file to inspect.

    Returns:
        Exported parameter identifiers, or an empty set if the file cannot be read.
    """
    try:
        raw_lines = include_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return set()

    exports: set[str] = set()
    for line in raw_lines:
        m = PRAGMA_PARAMETER_SYMBOL_PATTERN.match(line)
        if m:
            exports.add(m.group(1))
    return exports


def include_has_main_function(include_path: Path) -> bool:
    """Return whether an include file contains a main function outside comments.

    Args:
        include_path: Include file to inspect.

    Returns:
        True if comment-stripped text matches the shader ``main`` pattern; false
        on read failure or no match.

    Side effects:
        Reads the include file once and mutates no source.
    """
    try:
        lines = include_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False

    return MAIN_FUNCTION_PATTERN.search("\n".join(strip_comments_lines(lines))) is not None


def check_unused_includes(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Flag direct #include directives whose exports are unused.

    Only runs on .slang files outside of the menus/ subdirectory. Menu shaders
    aggregate #pragma parameter directives for RetroArch by design and are exempt.

    Pure parameter includes under menus/parameters/ provide menu metadata and
    need not be referenced directly in the shader. A comment containing
    'lint: allow-unused-include' on the line immediately
    preceding the include suppresses the diagnostic for that include.
    Full-shader wrappers that include a .slang file with main are also exempt.

    Args:
        path: Shader file being checked.
        lines: Source lines for direct-include and usage analysis.
        issues: Mutable lint-result list receiving findings.

    Returns:
        ``None``.

    Side effects:
        Reads directly included files to inspect exports and shader entry points.
        Appends findings only; it does not modify source.
    """
    if path.suffix.lower() != ".slang":
        return

    # Menu shaders include parameter files purely to register #pragma parameters
    # with RetroArch; symbol usage by name is not expected there.
    if any(part == "menus" for part in path.parts):
        return

    cleaned = strip_comments_lines(lines)

    for idx, line in enumerate(lines):
        include_match = INCLUDE_PATTERN.match(line)
        if not include_match:
            continue

        include_target = include_match.group(1)
        include_path = resolve_shader_include_path(path, include_target)
        if include_path is None:
            continue

        # Allow suppression via a directive comment on the preceding line.
        directive_start = max(0, idx - 1)
        directive_window = "\n".join(lines[directive_start : idx + 1]).lower()
        if ALLOW_UNUSED_INCLUDE_DIRECTIVE in directive_window:
            continue

        if include_path.suffix.lower() == ".slang" and include_has_main_function(include_path):
            continue

        parts = include_path.parts
        is_parameter_file = any(
            parts[index:index + 2] == ("menus", "parameters")
            for index in range(len(parts) - 1)
        )
        if is_parameter_file:
            include_lines = strip_comments_lines(include_path.read_text(encoding="utf-8").splitlines())
            if (any(PRAGMA_PARAMETER_PATTERN.match(line) for line in include_lines) and
                    all(not line.strip() or PRAGMA_PARAMETER_PATTERN.match(line) for line in include_lines)):
                continue

        exports = collect_include_exports(include_path)
        if not exports:
            # No extractable named symbols (e.g. pure stage-flow or struct-only
            # includes); skip to avoid false positives.
            continue

        # Build host text from all lines except the include directive itself.
        host_lines = cleaned[:idx] + cleaned[idx + 1:]
        host_text = "\n".join(host_lines)

        if not any(has_word(host_text, sym) for sym in exports):
            issues.append(
                LintIssue(
                    path=path,
                    line=idx + 1,
                    message=(
                        f"Unused include: '{include_target}' contributes no symbols "
                        "referenced by this file"
                    ),
                )
            )
