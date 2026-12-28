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

"""
Shader formatting linter for Scanline Classic.

Targets specialized RetroArch shader sources (.slang, .inc) and enforces a
focused style baseline:
- Trailing whitespace is forbidden.
- Tab characters are forbidden (spaces-only indentation/style).
- More than 2 consecutive blank lines is forbidden.
- ``#pragma`` and ``#include`` directives must not be nested in preprocessor
  conditionals, because shader extensions process these directives outside
  normal conditional compilation.
- Control-flow blocks use K&R opening braces: if/else/for/while/switch/do.
- Files must end with a trailing newline.
- Push blocks larger than 128 bytes are forbidden in all modes because they
  exceed the runtime-safe limit for these shaders.
- Unused includes: in strict mode, direct #include directives whose exported
  symbols are not referenced by the host file are flagged unless the include
  defines a main function or contains only menu parameter metadata.

Notes:
- Function declarations and shader declaration blocks (layout/uniform/struct)
  are intentionally not brace-style enforced because this codebase uses
  shader-specific patterns that differ from strict C-style formatting.
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import sys
import tempfile
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath

if __package__:
    from .generate_filter_taps import generate_filter_taps
    from .generate_timing_profiles import generate_timing_profiles
else:
    from generate_filter_taps import generate_filter_taps
    from generate_timing_profiles import generate_timing_profiles


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SHADER_DIR = ROOT / "shaders"
OPTIONS_SKELETON_PATH = ROOT / "config" / "options.skel.cfg"
PSEUDO64_REGISTRATIONS_PATH = ROOT / "config" / "pseudo64-registrations.json"
SHADER_EXTENSIONS = {".slang", ".inc"}
PSEUDO64_API_SYMBOL_PATTERN = re.compile(
    r"\b(?:P64(?:_[A-Z0-9_]+|[A-Za-z0-9_]+)|p64_[A-Za-z0-9_]+)\b"
)
NATIVE_FP64_PATTERN = re.compile(
    r"\b(?:double|dvec[234]|dmat[234](?:x[234])?)\b"
)
FP64_EMULATION_PATTERN = re.compile(
    r"\b(?:RN64|fp32x_[A-Za-z0-9_]*(?:limb|rn64)[A-Za-z0-9_]*|P64Real|p64_real_[A-Za-z0-9_]+)\b"
)
PSEUDO64_IMPLEMENTATION_PATHS = frozenset({
    "include/p64-real.inc",
    "include/p64-width.inc",
    "include/p64-profile.inc",
    "include/p64-raster.inc",
    "include/p64-sampling.inc",
    "include/p64-phase.inc",
    "include/p64-phase-fast.inc",
})

CONTROL_PATTERN = re.compile(r"^\s*(if|for|while|switch)\b")
ELSE_PATTERN = re.compile(r"^\s*else\b")
DO_PATTERN = re.compile(r"^\s*do\b")
PRAGMA_PARAMETER_PATTERN = re.compile(r"^\s*#pragma\s+parameter\b")
PUSH_LAYOUT_PATTERN = re.compile(r"layout\s*\(\s*push_constant\s*\)\s*uniform\b")
UBO_LAYOUT_PATTERN = re.compile(r"layout\s*\(\s*std140\b[^)]*\)\s*uniform\b")
CONFIG_DEFINE_PATTERN = re.compile(r"^\s*#define\s+\w+\s+config\.(\w+)\b")
GLOBAL_DEFINE_PATTERN = re.compile(r"^\s*#define\s+\w+\s+global\.(\w+)\b")
CONFIG_DEFINE_FULL_PATTERN = re.compile(r"^\s*#define\s+(\w+)\s+config\.(\w+)\b")
GLOBAL_DEFINE_FULL_PATTERN = re.compile(r"^\s*#define\s+(\w+)\s+global\.(\w+)\b")
BLOCK_MEMBER_PATTERN = re.compile(
    r"^\s*(?:layout\s*\([^)]*\)\s*)?"
    r"(?P<type>[A-Za-z_]\w*)\s+"
    r"(?P<name>[A-Za-z_]\w*)"
    r"\s*(?:\[\s*(?P<count>\d+)\s*\])?\s*;"
)
COMMENT_BLOCK_PATTERN = re.compile(r"/\*.*?\*/", re.DOTALL)
STAGE_PATTERN = re.compile(r"^\s*#pragma\s+stage\s+(vertex|fragment)\b")
INCLUDE_STAGE_PATTERN = re.compile(r"^\s*#\s*pragma\s+stage\b")
INCLUDE_PATTERN = re.compile(r'^\s*#include\s+"([^"]+)"')
FRAG_COORD_PATTERN = re.compile(r"\bgl_FragCoord\b")
TEXCOORD_INPUT_PATTERN = re.compile(
    r"^\s*(?:layout\s*\([^)]*\)\s*)?(?:(?:flat|smooth|noperspective)\s+)?"
    r"in\s+vec2\s+TexCoord\s*;\s*$",
    re.MULTILINE,
)
VTEXCOORD_OUTPUT_PATTERN = re.compile(
    r"^\s*(?:layout\s*\([^)]*\)\s*)?(?:(?:flat|smooth|noperspective)\s+)?"
    r"out\s+vec2\s+vTexCoord\s*;\s*$",
    re.MULTILINE,
)
VTEXCOORD_INPUT_PATTERN = re.compile(
    r"^\s*(?:layout\s*\([^)]*\)\s*)?(?:(?:flat|smooth|noperspective)\s+)?"
    r"in\s+vec2\s+vTexCoord\s*;\s*$",
    re.MULTILINE,
)
VTEXCOORD_DECLARATION_PATTERN = re.compile(
    r"^\s*(?:layout\s*\([^)]*\)\s*)?(?:(?:flat|smooth|noperspective)\s+)?"
    r"(?:in|out)\s+\w+\s+vTexCoord\s*;\s*$",
    re.MULTILINE,
)
MAIN_FUNCTION_PATTERN = re.compile(r"\bvoid\s+main\s*\([^;{}]*\)\s*\{", re.DOTALL)
MAIN_DECLARATION_PATTERN = re.compile(r"\bvoid\s+main\s*\([^;{}]*\)\s*(?:\{|;)", re.DOTALL)
COMMENT_OR_STRING_PATTERN = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', re.DOTALL)
ALLOW_STAGE_LOCAL_DIRECTIVE = "lint: allow-stage-local"
ALLOW_UNUSED_INCLUDE_DIRECTIVE = "lint: allow-unused-include"
PRAGMA_PARAMETER_SYMBOL_PATTERN = re.compile(r'^\s*#pragma\s+parameter\s+(\w+)\b')
DEFINE_EXPORT_PATTERN = re.compile(r'^\s*#define\s+(\w+)\b')
DEFINE_VALUE_PATTERN = re.compile(r'^\s*#\s*define\s+(\w+)(?:\([^)]*\))?\s+(.+)$')
PREPROCESSOR_CHECK_PATTERN = re.compile(r"^\s*#\s*(if|ifdef|ifndef|elif)\b")
PREPROCESSOR_CONDITIONAL_START_PATTERN = re.compile(r"^\s*#\s*(?:if|ifdef|ifndef)\b")
PREPROCESSOR_CONDITIONAL_END_PATTERN = re.compile(r"^\s*#\s*endif\b")
PREPROCESSOR_PRAGMA_INCLUDE_PATTERN = re.compile(r"^\s*#\s*(pragma|include)\b")
OPTION_TOKEN_PATTERN = re.compile(r"\bOPTION_[A-Za-z0-9_]+\b")
OPTION_DEFINE_PATTERN = re.compile(r"^\s*(?://\s*)?#\s*define\s+(OPTION_[A-Za-z0-9_]+)\b")
INCLUDE_OPTIONS_CFG_PATTERN = re.compile(r'^\s*#pragma\s+include_optional\s+"\.\./config/options\.cfg"\s*$')
VARIABLE_DECL_PATTERN = re.compile(
    r"^\s*(?:const\s+)?[A-Za-z_]\w*\s+([A-Za-z_]\w*)\s*(?:\[[^\]]+\])?\s*(?:=[^;]*)?;\s*$"
)
VERSION_PATTERN = re.compile(r"^\s*#version\b")
PRAGMA_NAME_PATTERN = re.compile(r"^\s*#pragma\s+name\b")
PRAGMA_FORMAT_PATTERN = re.compile(r"^\s*#pragma\s+format\b")
FILENAME_COMMENT_PATTERN = re.compile(r"^\s*//\s*Filename:\s*(?P<filename>[^\s]+)\s*$")
COPYRIGHT_START_PATTERN = re.compile(r"^\s*//\s*Copyright\b")


def load_valid_options_from_skeleton(path: Path) -> set[str]:
    """Load recognized ``#define OPTION_*`` names from an options skeleton.

    Args:
        path: Skeleton file to read.

    Returns:
        An empty set if the path is missing or unreadable; otherwise the set of
        option names declared by the skeleton.
    """
    if not path.exists() or not path.is_file():
        return set()

    options: set[str] = set()
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        match = OPTION_DEFINE_PATTERN.match(raw_line)
        if match:
            options.add(match.group(1))
    return options


VALID_OPTIONS = load_valid_options_from_skeleton(OPTIONS_SKELETON_PATH)


@dataclass(frozen=True)
class LintIssue:
    """One lint finding with a source path, 1-based line, and message."""
    path: Path
    line: int
    message: str


@dataclass(frozen=True)
class BlockMember:
    """Parsed uniform-block member layout and preprocessor context."""
    line: int
    type_name: str
    name: str
    array_count: int
    conditional: bool
    option_debug_conditional: bool


@dataclass(frozen=True)
class UniformBlock:
    """Parsed uniform-block boundaries, instance name, and member list."""
    start_line: int
    end_line: int
    block_name: str
    instance_name: str
    members: list[BlockMember]


@dataclass(frozen=True)
class UniversalSymbol:
    """Universal declaration found before the vertex-stage marker."""
    name: str
    line: int
    kind: str
    definition_text: str


def iter_shader_files(root: Path) -> list[Path]:
    """Return sorted shader/include files below ``root``."""
    return sorted(
        path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in SHADER_EXTENSIONS
    )


def load_pseudo64_registrations(
    path: Path,
    issues: list[LintIssue],
) -> dict[str, object] | None:
    """Load the versioned direct-use catalog, reporting file and schema errors."""
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        issues.append(LintIssue(path=path, line=1, message=f"Cannot read P64 registration catalog: {exc}"))
        return None

    try:
        catalog = json.loads(raw)
    except json.JSONDecodeError as exc:
        issues.append(
            LintIssue(
                path=path,
                line=exc.lineno,
                message=f"Invalid JSON in P64 registration catalog: {exc.msg}",
            )
        )
        return None

    if not isinstance(catalog, dict):
        issues.append(LintIssue(path=path, line=1, message="P64 registration catalog must be a JSON object"))
        return None
    if set(catalog) != {"version", "files"}:
        issues.append(
            LintIssue(
                path=path,
                line=1,
                message="P64 registration catalog must contain only 'version' and 'files'",
            )
        )
        return None
    if type(catalog["version"]) is not int or catalog["version"] != 1:
        issues.append(LintIssue(path=path, line=1, message="P64 registration catalog version must be 1"))
        return None
    if not isinstance(catalog["files"], dict):
        issues.append(LintIssue(path=path, line=1, message="P64 registration catalog 'files' must be an object"))
        return None
    return catalog["files"]


def check_pseudo64_registrations(
    shader_root: Path,
    registration_path: Path,
    issues: list[LintIssue],
) -> None:
    """Require metadata for each direct P64 use in production shader sources.

    Includes do not propagate registration requirements. API implementation
    modules, test sources, tools, and generated build output are not consumers.
    """
    shader_root = shader_root.resolve()
    registration_path = registration_path.resolve()
    catalog_base = ROOT if shader_root == DEFAULT_SHADER_DIR.resolve() else shader_root
    registrations = load_pseudo64_registrations(registration_path, issues)
    if registrations is None:
        return

    source_paths: dict[str, Path] = {}
    direct_users: set[str] = set()
    for path in iter_shader_files(shader_root):
        resolved_path = path.resolve()
        try:
            relative_to_root = resolved_path.relative_to(shader_root)
            relative_to_catalog = resolved_path.relative_to(catalog_base)
        except ValueError:
            issues.append(
                LintIssue(path=path, line=1, message="Shader source resolves outside production shader sources")
            )
            continue

        relative_path = relative_to_root.as_posix()
        source_key = relative_to_catalog.as_posix()
        source_paths[source_key] = resolved_path
        if relative_path in PSEUDO64_IMPLEMENTATION_PATHS:
            continue

        try:
            source = path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            issues.append(LintIssue(path=path, line=1, message=f"Cannot read shader source: {exc}"))
            continue
        source_without_comments = "\n".join(strip_comments_lines(source.splitlines()))
        if PSEUDO64_API_SYMBOL_PATTERN.search(source_without_comments):
            direct_users.add(source_key)

    normalized_registrations: dict[str, object] = {}
    for source_key, metadata in registrations.items():
        if (
            not isinstance(source_key, str)
            or not source_key
            or "\\" in source_key
            or ":" in source_key
            or PurePosixPath(source_key).is_absolute()
            or PureWindowsPath(source_key).is_absolute()
            or any(part in {".", ".."} for part in PurePosixPath(source_key).parts)
            or PurePosixPath(source_key).as_posix() != source_key
        ):
            issues.append(
                LintIssue(
                    path=registration_path,
                    line=1,
                    message=f"Registration path {source_key!r} is outside production shader sources",
                )
            )
            continue

        registration_file = (catalog_base / Path(*PurePosixPath(source_key).parts)).resolve()
        try:
            registration_file.relative_to(shader_root)
        except ValueError:
            issues.append(
                LintIssue(
                    path=registration_path,
                    line=1,
                    message=f"Registration path {source_key!r} is outside production shader sources",
                )
            )
            continue
        if registration_file.suffix.lower() not in SHADER_EXTENSIONS:
            issues.append(
                LintIssue(
                    path=registration_path,
                    line=1,
                    message=f"Registration path {source_key!r} is outside production shader sources",
                )
            )
            continue
        if source_key not in source_paths:
            issues.append(
                LintIssue(
                    path=registration_path,
                    line=1,
                    message=f"Stale registration for missing shader source {source_key!r}",
                )
            )
            continue

        normalized_registrations[source_key] = metadata
        if not isinstance(metadata, dict):
            issues.append(
                LintIssue(
                    path=source_paths[source_key],
                    line=1,
                    message="P64 registration metadata must be an object",
                )
            )
            continue
        unknown_fields = set(metadata) - {"reason", "scope", "error", "reference"}
        for field in sorted(unknown_fields):
            issues.append(
                LintIssue(
                    path=source_paths[source_key],
                    line=1,
                    message=f"Unknown P64 registration field {field!r}",
                )
            )
        for field in ("reason", "scope"):
            if not isinstance(metadata.get(field), str) or not metadata[field].strip():
                issues.append(
                    LintIssue(
                        path=source_paths[source_key],
                        line=1,
                        message=f"P64 registration field {field!r} must be a non-empty string",
                    )
                )
        for field in ("error", "reference"):
            if field in metadata and (
                not isinstance(metadata[field], str) or not metadata[field].strip()
            ):
                issues.append(
                    LintIssue(
                        path=source_paths[source_key],
                        line=1,
                        message=f"Optional P64 registration field {field!r} must be a non-empty string",
                    )
                )

    for source_key in sorted(direct_users):
        if source_key not in normalized_registrations:
            issues.append(
                LintIssue(
                    path=source_paths[source_key],
                    line=1,
                    message="Direct P64 use is missing registration metadata",
                )
            )
    for source_key in sorted(normalized_registrations):
        if source_key not in direct_users:
            issues.append(
                LintIssue(
                    path=source_paths[source_key],
                    line=1,
                    message="Stale P64 registration: file has no direct P64 use",
                )
            )


def strip_comments_lines(lines: list[str]) -> list[str]:
    """Remove line and block comments while preserving line count and text positions.

    Args:
        lines: Source lines to clean.

    Returns:
        One cleaned string per input line; block-comment state is carried across
        lines.
    """
    stripped_lines: list[str] = []
    in_block_comment = False

    for line in lines:
        out: list[str] = []
        idx = 0
        while idx < len(line):
            if in_block_comment:
                end = line.find("*/", idx)
                if end == -1:
                    idx = len(line)
                else:
                    in_block_comment = False
                    idx = end + 2
                continue

            if line.startswith("/*", idx):
                in_block_comment = True
                idx += 2
                continue

            if line.startswith("//", idx):
                break

            out.append(line[idx])
            idx += 1

        stripped_lines.append("".join(out))

    return stripped_lines


def has_word(text: str, word: str) -> bool:
    """Return whether ``word`` appears as a whole word in ``text``."""
    return re.search(rf"\b{re.escape(word)}\b", text) is not None


def collect_universal_symbols(lines: list[str], universal_end_idx: int) -> list[UniversalSymbol]:
    """Collect top-level function and variable declarations before a stage boundary.

    Args:
        lines: Shader source lines.
        universal_end_idx: Exclusive index of the universal declaration region.

    Returns:
        Deduplicated universal functions and variables in source order.
    """
    if universal_end_idx <= 0:
        return []

    scoped_lines = strip_comments_lines(lines[:universal_end_idx])
    symbols: list[UniversalSymbol] = []
    seen: set[str] = set()
    depth = 0
    idx = 0

    while idx < len(scoped_lines):
        clean_line = scoped_lines[idx]
        stripped = clean_line.strip()

        if depth == 0 and stripped and not stripped.startswith("#"):
            if "(" in stripped and not stripped.startswith(("if", "for", "while", "switch", "return")):
                sig_end = idx
                sig_lines = [scoped_lines[sig_end]]
                sig_text = " ".join(line.strip() for line in sig_lines)
                while (
                    sig_end + 1 < len(scoped_lines)
                    and ")" not in sig_text
                    and ";" not in sig_text
                    and "#" not in sig_text
                ):
                    sig_end += 1
                    sig_lines.append(scoped_lines[sig_end])
                    sig_text = " ".join(line.strip() for line in sig_lines)

                if ")" in sig_text and not sig_text.lstrip().startswith("#"):
                    prefix = sig_text.split("(", 1)[0].strip()
                    if prefix and "=" not in prefix:
                        parts = prefix.split()
                        name = parts[-1] if parts else ""
                        if re.fullmatch(r"[A-Za-z_]\w*", name) and name not in {"if", "for", "while", "switch"}:
                            start_idx = idx
                            end_idx = sig_end

                            body_start = None
                            for probe in range(start_idx, sig_end + 1):
                                if "{" in scoped_lines[probe]:
                                    body_start = probe
                                    break

                            if body_start is None:
                                nxt = find_next_significant(scoped_lines, sig_end + 1)
                                if nxt and nxt[1].strip() == "{":
                                    body_start = nxt[0]

                            if body_start is not None:
                                end_idx = body_start
                                local_depth = scoped_lines[body_start].count("{") - scoped_lines[body_start].count("}")
                                while local_depth > 0 and end_idx + 1 < len(scoped_lines):
                                    end_idx += 1
                                    local_depth += scoped_lines[end_idx].count("{") - scoped_lines[end_idx].count("}")

                            definition = "\n".join(scoped_lines[start_idx : end_idx + 1])
                            if name not in seen:
                                symbols.append(
                                    UniversalSymbol(name=name, line=start_idx + 1, kind="function", definition_text=definition)
                                )
                                seen.add(name)
                            idx = end_idx + 1
                            depth = 0
                            continue

            if not stripped.startswith(("layout", "struct", "uniform", "in ", "out ", "inout ")):
                var_match = VARIABLE_DECL_PATTERN.match(stripped)
                if var_match:
                    name = var_match.group(1)
                    if name not in seen:
                        symbols.append(
                            UniversalSymbol(name=name, line=idx + 1, kind="variable", definition_text=clean_line)
                        )
                        seen.add(name)

        depth = max(0, depth + clean_line.count("{") - clean_line.count("}"))
        idx += 1

    return symbols


def resolve_shader_include_path(parent_file: Path, include_target: str) -> Path | None:
    """Resolve an include relative to its parent or the default shader root.

    Returns:
        The existing shader/include file, or ``None`` if no supported candidate
        is a file.
    """
    include_path = Path(include_target)
    candidates = [
        (parent_file.parent / include_path).resolve(),
        (DEFAULT_SHADER_DIR / include_path).resolve(),
    ]

    for candidate in candidates:
        if candidate.exists() and candidate.is_file() and candidate.suffix.lower() in SHADER_EXTENSIONS:
            return candidate

    return None


def collect_effective_stage_markers(
    path: Path,
    lines: list[str],
    visited_stack: set[Path] | None = None,
) -> list[tuple[Path, int, str]]:
    """Collect vertex/fragment stage markers through direct includes.

    Args:
        path: Shader or include file whose lines are currently being scanned.
        lines: Source lines for ``path``.
        visited_stack: Active include chain used to suppress recursive cycles.
            It is copied when absent and mutated temporarily by this call.

    Returns:
        Tuples of ``(declaring_path, 1-based_line, stage_name)``. Include targets
        are traversed recursively, but a file already in the active chain is skipped.

    Side effects:
        Reads included shader files from disk when resolving direct includes.
    """
    stack = visited_stack or set()
    if path in stack:
        return []

    stack.add(path)
    markers: list[tuple[Path, int, str]] = []

    for idx, line in enumerate(lines):
        stage_match = STAGE_PATTERN.match(line)
        if stage_match:
            markers.append((path, idx + 1, stage_match.group(1)))

        include_match = INCLUDE_PATTERN.match(line)
        if not include_match:
            continue

        include_target = include_match.group(1)
        include_path = resolve_shader_include_path(path, include_target)
        if include_path is None:
            continue

        include_lines = include_path.read_text(encoding="utf-8").splitlines()
        markers.extend(collect_effective_stage_markers(include_path, include_lines, stack))

    stack.remove(path)
    return markers


def check_vertex_position(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Require direct MVP transforms of the location-zero vertex input.

    Only locally declared vertex sections are checked. Include-only wrappers
    are checked through their separately linted shader source.
    """
    cleaned = strip_comments_lines(lines)
    stages = [(idx, match.group(1)) for idx, line in enumerate(cleaned)
              if (match := STAGE_PATTERN.match(line))]
    vertex = next((idx for idx, stage in stages if stage == "vertex"), None)
    if vertex is None:
        return
    end = next((idx for idx, _ in stages if idx > vertex), len(cleaned))
    source = "\n".join(cleaned[vertex + 1:end])
    position = re.search(
        r"\blayout\s*\(\s*location\s*=\s*0\s*\)\s*in\s+vec4\s+([A-Za-z_]\w*)\s*;",
        source,
    )
    if position is None:
        issues.append(LintIssue(
            path=path, line=vertex + 1,
            message="Vertex position requires a location 0 vec4 input",
        ))
        return

    references = list(re.finditer(r"\bgl_Position\b", source))
    if not references:
        issues.append(LintIssue(
            path=path, line=vertex + 1,
            message="Vertex position must be assigned MVP * location 0 input",
        ))
    for reference in references:
        assignment = re.match(r"\s*=\s*([^;]*);", source[reference.end():], re.DOTALL)
        expression = re.sub(r"[\s()]", "", assignment.group(1)) if assignment else ""
        if not re.fullmatch(r"(?:[A-Za-z_]\w*\.)?MVP\*" + re.escape(position.group(1)), expression):
            issues.append(LintIssue(
                path=path,
                line=vertex + 2 + source.count("\n", 0, reference.start()),
                message="Vertex position must be assigned MVP * location 0 input",
            ))


def check_shader_coordinate_convention(
    path: Path, lines: list[str], issues: list[LintIssue],
) -> None:
    """Require the standard stage coordinate varying and reject gl_FragCoord."""
    ext = path.suffix.lower()
    if ext not in {".slang", ".inc"}:
        return

    cleaned_lines = strip_comments_lines(lines)
    for idx, line in enumerate(cleaned_lines, 1):
        if FRAG_COORD_PATTERN.search(line):
            issues.append(LintIssue(
                path=path,
                line=idx,
                message="Shader coordinate convention violation: gl_FragCoord is prohibited",
            ))

    if ext != ".slang":
        return

    stage_markers: list[tuple[int, str]] = []
    for idx, line in enumerate(cleaned_lines):
        match = STAGE_PATTERN.match(line)
        if match:
            stage_markers.append((idx + 1, match.group(1)))
    vertex_lines = [line for line, stage in stage_markers if stage == "vertex"]
    fragment_lines = [line for line, stage in stage_markers if stage == "fragment"]
    if len(vertex_lines) != 1 or len(fragment_lines) != 1:
        return

    vertex_line = vertex_lines[0]
    fragment_line = fragment_lines[0]
    if vertex_line >= fragment_line:
        return

    vertex_text = "\n".join(cleaned_lines[vertex_line:fragment_line])
    fragment_text = "\n".join(cleaned_lines[fragment_line:])
    requirements = (
        (TEXCOORD_INPUT_PATTERN, vertex_text, vertex_line, "vertex stage must declare 'TexCoord' as a vec2 input"),
        (VTEXCOORD_OUTPUT_PATTERN, vertex_text, vertex_line, "vertex stage must declare 'vTexCoord' as a vec2 output"),
        (VTEXCOORD_INPUT_PATTERN, fragment_text, fragment_line, "fragment stage must declare 'vTexCoord' as a vec2 input"),
    )
    for pattern, source, line, message in requirements:
        if not pattern.search(source):
            issues.append(LintIssue(
                path=path,
                line=line,
                message=f"Shader coordinate convention violation: {message}",
            ))

    assignments = re.finditer(r"\bvTexCoord\s*=\s*([^;]*);", vertex_text, re.DOTALL)
    if not any(has_word(match.group(1), "TexCoord") for match in assignments):
        issues.append(LintIssue(
            path=path,
            line=vertex_line,
            message="Shader coordinate convention violation: vertex stage must assign 'vTexCoord' from 'TexCoord'",
        ))

    fragment_code = VTEXCOORD_DECLARATION_PATTERN.sub("", fragment_text)
    if not has_word(fragment_code, "vTexCoord"):
        issues.append(LintIssue(
            path=path,
            line=fragment_line,
            message="Shader coordinate convention violation: fragment stage must consume 'vTexCoord'",
        ))


def check_shader_stage_flow(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Check stage structure and append findings to ``issues``.

    Args:
        path: File being linted; .inc and .slang behavior differs.
        lines: Current source lines.
        issues: Mutable result list receiving new ``LintIssue`` objects.

    Returns:
        ``None``.

    Invariants:
        Include-expanded .slang files must expose exactly one vertex and one
        fragment marker in order. Includes cannot declare stages or main.

    Side effects:
        Reads direct includes while resolving effective stage markers and mutates
        ``issues`` only; it does not modify source files.
    """
    ext = path.suffix.lower()
    if ext == ".inc":
        source = COMMENT_OR_STRING_PATTERN.sub(
            lambda match: " " + "\n" * match.group(0).count("\n"), "\n".join(lines))
        cleaned_lines = source.split("\n")
    else:
        cleaned_lines = strip_comments_lines(lines)

    if ext == ".inc":
        for idx, line in enumerate(cleaned_lines):
            if INCLUDE_STAGE_PATTERN.match(line):
                issues.append(LintIssue(
                    path=path,
                    line=idx + 1,
                    message="Invalid stage declaration in include file: '#pragma stage' is not allowed in .inc files",
                ))
        for match in MAIN_DECLARATION_PATTERN.finditer(source):
            issues.append(LintIssue(
                path=path,
                line=source.count("\n", 0, match.start()) + 1,
                message="Invalid main declaration in include file: main is not allowed in .inc files",
            ))
        return

    if ext != ".slang":
        return

    stage_markers: list[tuple[int, str]] = []
    for idx, line in enumerate(cleaned_lines):
        stage_match = STAGE_PATTERN.match(line)
        if stage_match:
            stage_markers.append((idx + 1, stage_match.group(1)))

    effective_markers = collect_effective_stage_markers(path, lines)
    effective_vertex = [(p, line) for p, line, stage in effective_markers if stage == "vertex"]
    effective_fragment = [(p, line) for p, line, stage in effective_markers if stage == "fragment"]

    if len(effective_vertex) != 1:
        line_hint = effective_vertex[0][1] if effective_vertex and effective_vertex[0][0] == path else 1
        issues.append(
            LintIssue(
                path=path,
                line=line_hint,
                message=(
                    "Shader flow violation: expected exactly 1 vertex shader section "
                    f"after include expansion, found {len(effective_vertex)}"
                ),
            )
        )

    if len(effective_fragment) != 1:
        line_hint = effective_fragment[0][1] if effective_fragment and effective_fragment[0][0] == path else 1
        issues.append(
            LintIssue(
                path=path,
                line=line_hint,
                message=(
                    "Shader flow violation: expected exactly 1 fragment shader section "
                    f"after include expansion, found {len(effective_fragment)}"
                ),
            )
        )

    if len(effective_vertex) != 1 or len(effective_fragment) != 1:
        return

    if [stage for _, _, stage in effective_markers] != ["vertex", "fragment"]:
        issues.append(LintIssue(
            path=path, line=1,
            message="Shader flow violation: vertex shader section must appear before fragment shader section",
        ))
        return

    # Wrapper shaders may intentionally contribute no local stage declarations,
    # relying on included shader files to provide the full stage flow.
    if not stage_markers:
        return

    vertex_lines = [line for line, stage in stage_markers if stage == "vertex"]
    fragment_lines = [line for line, stage in stage_markers if stage == "fragment"]
    if len(vertex_lines) != 1 or len(fragment_lines) != 1:
        return

    vertex_line = vertex_lines[0]
    fragment_line = fragment_lines[0]

    if vertex_line > fragment_line:
        issues.append(
            LintIssue(
                path=path,
                line=vertex_line,
                message="Shader flow violation: vertex shader section must appear before fragment shader section",
            )
        )
        return

    vertex_text = "\n".join(cleaned_lines[vertex_line: fragment_line])
    fragment_text = "\n".join(cleaned_lines[fragment_line:])

    universal_symbols = collect_universal_symbols(lines, universal_end_idx=vertex_line - 1)
    symbol_by_name = {symbol.name: symbol for symbol in universal_symbols}
    macro_definitions: dict[str, list[str]] = {}
    for line in cleaned_lines[:vertex_line - 1]:
        match = DEFINE_VALUE_PATTERN.match(line)
        if match and match.group(1) not in symbol_by_name:
            macro_definitions.setdefault(match.group(1), []).append(match.group(2))
    tracked_names = set(symbol_by_name) | set(macro_definitions)
    refs: dict[str, set[str]] = {}
    for symbol in universal_symbols:
        dependencies: set[str] = set()
        for candidate_name in tracked_names:
            if candidate_name == symbol.name:
                continue
            if has_word(symbol.definition_text, candidate_name):
                dependencies.add(candidate_name)
        refs[symbol.name] = dependencies

    for name, definitions in macro_definitions.items():
        refs[name] = {
            candidate for candidate in tracked_names
            if candidate != name and any(has_word(definition, candidate) for definition in definitions)
        }

    used_in_vertex = {name for name in tracked_names if has_word(vertex_text, name)}
    used_in_fragment = {name for name in tracked_names if has_word(fragment_text, name)}

    changed = True
    while changed:
        changed = False
        for name in list(used_in_vertex):
            for dep in refs.get(name, set()):
                if dep not in used_in_vertex:
                    used_in_vertex.add(dep)
                    changed = True
        for name in list(used_in_fragment):
            for dep in refs.get(name, set()):
                if dep not in used_in_fragment:
                    used_in_fragment.add(dep)
                    changed = True

    for symbol in universal_symbols:
        in_vertex = symbol.name in used_in_vertex
        in_fragment = symbol.name in used_in_fragment
        if in_vertex and in_fragment:
            continue

        directive_start = max(0, symbol.line - 3)
        directive_end = min(len(lines), symbol.line)
        directive_window = "\n".join(lines[directive_start:directive_end]).lower()
        if ALLOW_STAGE_LOCAL_DIRECTIVE in directive_window:
            continue

        if in_vertex:
            where = "vertex"
        elif in_fragment:
            where = "fragment"
        else:
            where = "neither"

        issues.append(
            LintIssue(
                path=path,
                line=symbol.line,
                message=(
                    "Universal declaration usage violation: "
                    f"{symbol.kind} '{symbol.name}' is used in {where} section only; "
                    "move it to the appropriate shader section unless it is truly shared by both"
                ),
            )
        )


def find_next_significant(lines: list[str], start_index: int) -> tuple[int, str] | None:
    """Find the next nonblank, non-comment source line and return its index/text."""
    for idx in range(start_index, len(lines)):
        stripped = lines[idx].strip()
        if not stripped:
            continue
        if stripped.startswith("//"):
            continue
        if stripped.startswith("/*"):
            continue
        if stripped.startswith("*"):
            continue
        return idx, lines[idx]
    return None


def leading_indent_segment(line: str) -> str:
    """Return a line's leading spaces or tabs, or an empty string."""
    match = re.match(r"^[ \t]+", line)
    return match.group(0) if match else ""


def align_up(value: int, alignment: int) -> int:
    """Round an integer up to the next multiple of ``alignment``."""
    if alignment <= 0:
        return value
    return ((value + alignment - 1) // alignment) * alignment


def base_scalar_size(type_name: str) -> int | None:
    """Return std430 scalar alignment/size for a supported GLSL scalar type."""
    if type_name in {"bool", "int", "uint", "float"}:
        return 4
    if type_name in {"double", "int64_t", "uint64_t", "int64", "uint64"}:
        return 8
    return None


def std430_type_layout(type_name: str) -> tuple[int, int] | None:
    """Return ``(base_alignment, base_size)`` under std430 rules.

    Returns ``None`` for unsupported or user-defined types.
    """
    scalar = base_scalar_size(type_name)
    if scalar is not None:
        return scalar, scalar

    vec_match = re.fullmatch(r"([biud]?vec)([2-4])", type_name)
    if vec_match:
        count = int(vec_match.group(2))
        comp_size = 8 if vec_match.group(1).startswith("d") else 4
        if count == 2:
            return 2 * comp_size, 2 * comp_size
        if count == 3:
            return 4 * comp_size, 3 * comp_size
        return 4 * comp_size, 4 * comp_size

    mat_match = re.fullmatch(r"(d?mat)([2-4])(?:x([2-4]))?", type_name)
    if mat_match:
        columns = int(mat_match.group(2))
        rows = int(mat_match.group(3) or mat_match.group(2))
        comp_size = 8 if mat_match.group(1).startswith("d") else 4
        vec_align = 2 * comp_size if rows == 2 else 4 * comp_size
        vec_size = rows * comp_size
        stride = align_up(vec_size, vec_align)
        return vec_align, columns * stride

    return None


def member_layout(type_name: str, array_count: int) -> tuple[int, int] | None:
    """Return std430 ``(alignment, total_size)`` for a scalar/vector/matrix member.

    ``array_count`` greater than one includes std430 array stride padding.
    """
    base = std430_type_layout(type_name)
    if base is None:
        return None
    base_align, base_size = base
    if array_count <= 1:
        return base_align, base_size
    stride = align_up(base_size, base_align)
    return base_align, array_count * stride


def block_size_bytes(members: list[BlockMember], include_conditional: bool) -> int | None:
    """Calculate block size with final std430 alignment padding.

    Args:
        members: Parsed block members.
        include_conditional: Whether members inside preprocessor conditionals are
            included in the worst-case/maximum layout.

    Returns:
        Rounded byte size, or ``None`` for an unsupported member type.
    """
    offset = 0
    max_align = 1
    for member in members:
        if member.conditional and not include_conditional:
            continue
        layout = member_layout(member.type_name, member.array_count)
        if layout is None:
            return None
        align, size = layout
        max_align = max(max_align, align)
        offset = align_up(offset, align)
        offset += size
    return align_up(offset, max_align)


def strip_inline_comments(line: str) -> str:
    """Remove block and line comments from one source line."""
    no_block = COMMENT_BLOCK_PATTERN.sub("", line)
    if "//" in no_block:
        no_block = no_block.split("//", 1)[0]
    return no_block


def parse_uniform_block(lines: list[str], start_idx: int) -> UniformBlock | None:
    """Parse a uniform block starting at a layout line.

    Args:
        lines: Full shader source lines.
        start_idx: Index of the push/UBO ``layout`` declaration.

    Returns:
        The parsed block and member metadata, or ``None`` if the block is malformed.
        Preprocessor conditionals are represented on each member.

    Raises:
        No validation exception is raised for malformed text; unsupported layout
        forms simply produce ``None`` or exclude unmatched members.
    """
    start_line = start_idx + 1
    header_line = lines[start_idx]
    block_name_match = re.search(r"uniform\s+(\w+)\b", header_line)
    block_name = block_name_match.group(1) if block_name_match else ""

    idx = start_idx
    while idx < len(lines) and "{" not in lines[idx]:
        idx += 1
    if idx >= len(lines):
        return None

    depth = 0
    in_block = False
    preproc_depth = 0
    preproc_option_debug_stack: list[bool] = []
    members: list[BlockMember] = []
    end_idx = idx
    instance_name = ""

    for line_idx in range(idx, len(lines)):
        line = lines[line_idx]

        stripped_line = line.strip()
        if stripped_line.startswith("#if") or stripped_line.startswith("#ifdef") or stripped_line.startswith("#ifndef"):
            preproc_depth += 1
            preproc_option_debug_stack.append("OPTION_DEBUG" in stripped_line)
        elif stripped_line.startswith("#elif"):
            if preproc_option_debug_stack:
                preproc_option_debug_stack[-1] = preproc_option_debug_stack[-1] or ("OPTION_DEBUG" in stripped_line)
        elif stripped_line.startswith("#else"):
            # Keep the same conditional lineage: an #else branch is still part of
            # the same preprocessor region that may be keyed by OPTION_DEBUG.
            pass
        elif stripped_line.startswith("#endif"):
            preproc_depth = max(0, preproc_depth - 1)
            if preproc_option_debug_stack:
                preproc_option_debug_stack.pop()

        clean = strip_inline_comments(line)
        opens = clean.count("{")
        closes = clean.count("}")

        if opens > 0:
            depth += opens
            in_block = True

        if in_block and depth == 1:
            member_match = BLOCK_MEMBER_PATTERN.match(clean)
            if member_match:
                members.append(
                    BlockMember(
                        line=line_idx + 1,
                        type_name=member_match.group("type"),
                        name=member_match.group("name"),
                        array_count=int(member_match.group("count") or 1),
                        conditional=preproc_depth > 0,
                        option_debug_conditional=any(preproc_option_debug_stack),
                    )
                )

        if closes > 0:
            depth -= closes
            if in_block and depth <= 0:
                end_idx = line_idx
                tail = clean.split("}", 1)[1]
                instance_match = re.search(r"\b(\w+)\s*;", tail)
                if instance_match:
                    instance_name = instance_match.group(1)
                else:
                    look_ahead = line_idx + 1
                    while look_ahead < len(lines):
                        nxt = strip_inline_comments(lines[look_ahead]).strip()
                        if not nxt:
                            look_ahead += 1
                            continue
                        instance_match = re.search(r"\b(\w+)\s*;", nxt)
                        if instance_match:
                            instance_name = instance_match.group(1)
                        break
                break

    return UniformBlock(
        start_line=start_line,
        end_line=end_idx + 1,
        block_name=block_name,
        instance_name=instance_name,
        members=members,
    )


def pick_members_to_fill_gap(members: list[tuple[str, int]], gap: int) -> tuple[int, list[tuple[str, int]]]:
    """Choose a subset using an integer-size knapsack to approach ``gap``.

    Returns:
        ``(best_total, selected_members)``. The algorithm is deterministic and
        selects members without exceeding ``gap``.
    """
    if gap <= 0 or not members:
        return 0, []

    dp: list[tuple[int, int] | None] = [None] * (gap + 1)
    dp[0] = (-1, -1)
    for idx, (_, size) in enumerate(members):
        for total in range(gap, size - 1, -1):
            if dp[total] is None and dp[total - size] is not None:
                dp[total] = (total - size, idx)

    best = max((i for i, state in enumerate(dp) if state is not None), default=0)
    chosen: list[tuple[str, int]] = []
    cur = best
    while cur > 0 and dp[cur] is not None:
        prev, member_idx = dp[cur]
        if member_idx < 0:
            break
        chosen.append(members[member_idx])
        cur = prev
    chosen.reverse()
    return best, chosen


def extract_stage_texts(lines: list[str]) -> tuple[str, str]:
    """Extract vertex and fragment section texts for stage-usage analysis.

    Returns (vertex_text, fragment_text); both empty strings if stage markers
    cannot be resolved to a clean single-vertex + single-fragment layout.
    """
    stage_markers: list[tuple[int, str]] = []
    for idx, line in enumerate(lines):
        stage_match = STAGE_PATTERN.match(line)
        if stage_match:
            stage_markers.append((idx + 1, stage_match.group(1)))

    vertex_lines = [ln for ln, stage in stage_markers if stage == "vertex"]
    fragment_lines = [ln for ln, stage in stage_markers if stage == "fragment"]
    if len(vertex_lines) != 1 or len(fragment_lines) != 1:
        return "", ""

    vertex_line = vertex_lines[0]
    fragment_line = fragment_lines[0]
    if vertex_line >= fragment_line:
        return "", ""

    cleaned = strip_comments_lines(lines)
    vertex_text = "\n".join(cleaned[vertex_line : fragment_line])
    fragment_text = "\n".join(cleaned[fragment_line:])
    return vertex_text, fragment_text


def member_stage_usage(
    member_name: str, vertex_text: str, fragment_text: str, aliases: dict[str, set[str]],
) -> str:
    """Classify which shader stage(s) a member name appears in.

    Returns 'fragment', 'vertex', 'both', or 'none'.
    """
    names = {member_name} | aliases.get(member_name, set())
    in_vertex = bool(vertex_text) and any(has_word(vertex_text, name) for name in names)
    in_fragment = bool(fragment_text) and any(has_word(fragment_text, name) for name in names)
    if in_vertex and in_fragment:
        return "both"
    if in_fragment:
        return "fragment"
    if in_vertex:
        return "vertex"
    return "none"


# Stage-priority order for push-block placement: fragment-stage constants should
# occupy push block first since they run every pixel and benefit most from the
# lower-latency push-constant path.
_STAGE_PRIORITY: dict[str, int] = {"fragment": 0, "both": 0, "vertex": 1, "none": 2}


def rough_complexity_score(member_name: str, fragment_text: str) -> tuple[int, str]:
    """Estimate importance from rough fragment-stage usage complexity.

    Returns (score, class_label) where class_label is a rough O-notation style
    bucket used for diagnostics: O(n)-hot, O(1)-hot, O(1), or O(0).
    """
    if not fragment_text.strip():
        return 0, "O(0)"

    lines = fragment_text.splitlines()
    hits = 0
    loop_prox_hits = 0
    op_hits = 0
    call_hits = 0

    loop_window = 0
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            loop_window = max(0, loop_window - 1)
            continue

        if re.search(r"\b(for|while)\b", line):
            loop_window = 4
        else:
            loop_window = max(0, loop_window - 1)

        if not has_word(line, member_name):
            continue

        hits += 1
        if loop_window > 0:
            loop_prox_hits += 1
        if re.search(r"[*/+-]", line):
            op_hits += 1
        if "(" in line and ")" in line:
            call_hits += 1

    score = (hits * 3) + (loop_prox_hits * 8) + (op_hits * 2) + (call_hits * 1)
    if loop_prox_hits > 0:
        return score, "O(n)-hot"
    if hits > 0 and (op_hits > 0 or call_hits > 1):
        return score, "O(1)-hot"
    if hits > 0:
        return score, "O(1)"
    return 0, "O(0)"


def choose_candidates_by_priority_budget(
    candidates: list[tuple[str, int, str, bool]],
    budget: int,
    fragment_text: str,
) -> tuple[list[tuple[str, int, str, bool, str]], list[tuple[str, int, str, bool, str]]]:
    """Choose a size-constrained candidate set by stage and rough usage.

    Args:
        candidates: ``(name, size, usage, option_debug)`` entries.
        budget: Maximum total bytes that may be selected.
        fragment_text: Fragment-stage source used for complexity scoring.

    Returns:
        ``(selected, deferred)`` enriched tuples containing the complexity label.
        Fragment-used members outrank vertex-only members, including when
        debug-only. Complexity breaks ties within each stage/debug tier.
    """
    if budget <= 0 or not candidates:
        return [], [(*c, "O(0)") for c in candidates]

    enriched: list[tuple[str, int, str, bool, int, str]] = []
    for name, size, usage, option_debug in candidates:
        complexity_score, complexity_label = rough_complexity_score(name, fragment_text)
        enriched.append((name, size, usage, option_debug, complexity_score, complexity_label))

    dp: list[tuple[int, ...] | None] = [None] * (budget + 1)
    dp[0] = (0, 0, 0, 0, 0, 0, 0)

    picks: list[list[int]] = [[] for _ in range(budget + 1)]
    for idx, (_, size, usage, option_debug, complexity, _) in enumerate(enriched):
        for total in range(budget, size - 1, -1):
            prev = dp[total - size]
            if prev is None:
                continue
            tier = 2 * _STAGE_PRIORITY.get(usage, 2) + int(option_debug)
            candidate = tuple(prev[i] + (i == tier) for i in range(6)) + (prev[6] + complexity,)
            cur = dp[total]
            if cur is None or candidate > cur:
                dp[total] = candidate
                picks[total] = picks[total - size] + [idx]

    best_total = 0
    for total in range(1, budget + 1):
        cur = dp[total]
        best = dp[best_total]
        if cur is not None and best is not None and (cur, total) > (best, best_total):
            best_total = total

    selected_idx = set(picks[best_total])
    selected: list[tuple[str, int, str, bool, str]] = []
    deferred: list[tuple[str, int, str, bool, str]] = []
    for idx, (name, size, usage, option_debug, _, complexity_label) in enumerate(enriched):
        item = (name, size, usage, option_debug, complexity_label)
        if idx in selected_idx:
            selected.append(item)
        else:
            deferred.append(item)

    selected.sort(key=lambda x: (_STAGE_PRIORITY.get(x[2], 2), x[3], x[0]))
    deferred.sort(key=lambda x: (_STAGE_PRIORITY.get(x[2], 2), x[3], x[0]))
    return selected, deferred


def find_fragment_priority_swap(
    push_block: UniformBlock, ubo_block: UniformBlock, vertex_text: str, fragment_text: str,
    aliases: dict[str, set[str]], include_conditional: bool = False,
) -> tuple[list[str], list[str]]:
    """Find a fitting fragment promotion, demoting MVP before lower-priority data."""
    for candidate in ubo_block.members:
        usage = member_stage_usage(candidate.name, vertex_text, fragment_text, aliases)
        if (candidate.conditional and not include_conditional) or usage not in ("fragment", "both"):
            continue
        lower = [
            member for member in push_block.members
            if (include_conditional or not member.conditional)
            and (
                member_stage_usage(member.name, vertex_text, fragment_text, aliases) == "vertex"
                or (member.option_debug_conditional and not candidate.option_debug_conditional)
            )
        ]
        lower.sort(key=lambda member: (member.name != "MVP", not member.option_debug_conditional, member.name))
        candidate_size = block_size_bytes(push_block.members + [candidate], True)
        if candidate_size is None or candidate_size <= 128:
            continue
        removed: list[str] = []
        for member in lower:
            removed.append(member.name)
            remaining = [item for item in push_block.members if item.name not in removed]
            size = block_size_bytes(remaining + [candidate], True)
            if size is not None and size <= 128:
                return [candidate.name], removed
    return [], []


def uniform_member_aliases(lines: list[str]) -> dict[str, set[str]]:
    """Map uniform members to locally declared config/global semantic aliases."""
    aliases: dict[str, set[str]] = {}
    for line in strip_comments_lines(lines):
        match = CONFIG_DEFINE_FULL_PATTERN.match(line) or GLOBAL_DEFINE_FULL_PATTERN.match(line)
        if match:
            aliases.setdefault(match.group(2), set()).add(match.group(1))
    return aliases


def preprocessor_depths(lines: list[str]) -> list[int]:
    """Return active preprocessor conditional depth for each source line.

    Args:
        lines: Source lines to scan.

    Returns:
        A depth list with the same length as ``lines``. A line under ``#if``/
        ``#ifdef``/``#ifndef`` is reported before the depth increment takes effect;
        ``#endif`` decrements before its depth is recorded.

    Invariants:
        Depth never drops below zero.
    """
    depths: list[int] = []
    depth = 0
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("#endif"):
            depth = max(0, depth - 1)

        depths.append(depth)

        if stripped.startswith("#if") or stripped.startswith("#ifdef") or stripped.startswith("#ifndef"):
            depth += 1

    return depths


def lift_insertion_out_of_preprocessor_block(lines: list[str], insert_at: int) -> int:
    """Shift an insertion index upward to avoid an active preprocessor block.

    Args:
        lines: Source lines used to calculate preprocessor depths.
        insert_at: Desired zero-based insertion position.

    Returns:
        A clamped index, moved upward until it is at depth zero or index zero.
    """
    if not lines:
        return 0

    idx = max(0, min(insert_at, len(lines)))
    if idx >= len(lines):
        return idx

    depths = preprocessor_depths(lines)
    while idx > 0 and depths[idx] > 0:
        idx -= 1
    return idx


def apply_push_ubo_member_moves(
    lines: list[str],
    push_block: UniformBlock,
    ubo_block: UniformBlock,
    promote_to_push: list[str],
    demote_to_ubo: list[str],
) -> tuple[list[str], bool]:
    """Move declaration lines between push/UBO blocks and rewrite define mappings.

    Args:
        lines: Shader source lines to rewrite; the input list is not mutated.
        push_block: Parsed push-constant block.
        ubo_block: Parsed UBO block.
        promote_to_push: UBO member names to move into the push block.
        demote_to_ubo: Push member names to move into the UBO.

    Returns:
        ``(rewritten_lines, changed)``. Unknown member names are ignored.

    Invariants:
        Only declaration-backed members present in the supplied parsed blocks are
        moved. Relevant config/global semantic defines are rewritten to keep
        references routed to the destination block.

    Side effects:
        None. The function returns a new line list and does not write ``path``.
        Direct ``config.<member>``/``global.<member>`` references are rewritten
        consistently for moved members.
    """
    if not promote_to_push and not demote_to_ubo:
        return lines, False

    push_members = {member.name: member for member in push_block.members}
    ubo_members = {member.name: member for member in ubo_block.members}

    remove_indices: set[int] = set()
    insert_before_push_close: list[str] = []
    insert_before_ubo_close: list[str] = []

    for member_name in promote_to_push:
        member = ubo_members.get(member_name)
        if member is None:
            continue
        line_idx = member.line - 1
        if 0 <= line_idx < len(lines):
            remove_indices.add(line_idx)
            insert_before_push_close.append(lines[line_idx])

    for member_name in demote_to_ubo:
        member = push_members.get(member_name)
        if member is None:
            continue
        line_idx = member.line - 1
        if 0 <= line_idx < len(lines):
            remove_indices.add(line_idx)
            insert_before_ubo_close.append(lines[line_idx])

    push_close_idx = push_block.end_line - 1
    ubo_close_idx = ubo_block.end_line - 1

    new_lines: list[str] = []
    changed = False
    for idx, line in enumerate(lines):
        if idx == push_close_idx and insert_before_push_close:
            new_lines.extend(insert_before_push_close)
            changed = True
        if idx == ubo_close_idx and insert_before_ubo_close:
            new_lines.extend(insert_before_ubo_close)
            changed = True
        if idx in remove_indices:
            changed = True
            continue
        new_lines.append(line)

    if not changed:
        return lines, False

    # Rewrite semantic define routing for moved members while keeping section
    # order intact: config.* defines must remain in the config define section
    # and global.* defines must remain in the global define section.
    promote_set = set(promote_to_push)
    demote_set = set(demote_to_ubo)
    remove_define_indices: set[int] = set()
    add_config_defines: list[str] = []
    add_global_defines: list[str] = []

    for idx, line in enumerate(new_lines):
        m_cfg = CONFIG_DEFINE_FULL_PATTERN.match(line)
        if m_cfg and m_cfg.group(2) in demote_set:
            macro, member = m_cfg.group(1), m_cfg.group(2)
            remove_define_indices.add(idx)
            add_global_defines.append(f"#define {macro} global.{member}")
            continue

        m_glb = GLOBAL_DEFINE_FULL_PATTERN.match(line)
        if m_glb and m_glb.group(2) in promote_set:
            macro, member = m_glb.group(1), m_glb.group(2)
            remove_define_indices.add(idx)
            add_config_defines.append(f"#define {macro} config.{member}")
            continue

    compact_lines = [line for idx, line in enumerate(new_lines) if idx not in remove_define_indices]

    # Insert config defines before UBO definition, preferring unconditional
    # config define section and never inside an active preprocessor block.
    if add_config_defines:
        ubo_def_idx = next((i for i, line in enumerate(compact_lines) if UBO_LAYOUT_PATTERN.search(line)), len(compact_lines))
        cfg_candidates = [
            i for i, line in enumerate(compact_lines[:ubo_def_idx]) if CONFIG_DEFINE_FULL_PATTERN.match(line)
        ]
        depths = preprocessor_depths(compact_lines)
        unconditional_cfg = [i for i in cfg_candidates if depths[i] == 0]
        if unconditional_cfg:
            insert_at = unconditional_cfg[-1] + 1
        elif cfg_candidates:
            insert_at = lift_insertion_out_of_preprocessor_block(compact_lines, cfg_candidates[0])
        else:
            insert_at = ubo_def_idx
        compact_lines = compact_lines[:insert_at] + add_config_defines + compact_lines[insert_at:]

    # Insert global defines after UBO definition, preferring unconditional
    # global define section and never inside an active preprocessor block.
    if add_global_defines:
        depths = preprocessor_depths(compact_lines)
        all_global_indices = [
            i for i, line in enumerate(compact_lines) if GLOBAL_DEFINE_FULL_PATTERN.match(line)
        ]
        unconditional_global_idx = next((i for i in all_global_indices if depths[i] == 0), None)
        if unconditional_global_idx is not None:
            insert_at = unconditional_global_idx
        elif all_global_indices:
            insert_at = lift_insertion_out_of_preprocessor_block(compact_lines, all_global_indices[0])
        else:
            ubo_idx = next((i for i, line in enumerate(compact_lines) if UBO_LAYOUT_PATTERN.search(line)), None)
            if ubo_idx is None:
                insert_at = len(compact_lines)
            else:
                ubo_blk = parse_uniform_block(compact_lines, ubo_idx)
                insert_at = ubo_blk.end_line if ubo_blk is not None else (ubo_idx + 1)
            insert_at = lift_insertion_out_of_preprocessor_block(compact_lines, insert_at)
        compact_lines = compact_lines[:insert_at] + add_global_defines + compact_lines[insert_at:]

    # Rewrite direct struct-member references to keep semantics aligned even
    # when a member has no semantic #define alias.
    rewritten_lines: list[str] = []
    for line in compact_lines:
        updated = line
        for member in demote_set:
            updated = re.sub(rf"\bconfig\.{re.escape(member)}\b", f"global.{member}", updated)
        for member in promote_set:
            updated = re.sub(rf"\bglobal\.{re.escape(member)}\b", f"config.{member}", updated)
        rewritten_lines.append(updated)

    ubo_idx = next((idx for idx, line in enumerate(rewritten_lines) if UBO_LAYOUT_PATTERN.search(line)), None)
    remaining_ubo = parse_uniform_block(rewritten_lines, ubo_idx) if ubo_idx is not None else None
    if remaining_ubo and not any(not member.conditional for member in remaining_ubo.members):
        if remaining_ubo.members:
            return lines, False
        body = rewritten_lines[remaining_ubo.start_line:remaining_ubo.end_line - 1]
        close = rewritten_lines[remaining_ubo.end_line - 1]
        if (all(line.strip() in ("", "{") for line in body)
                and re.fullmatch(r"\s*}\s*\w+\s*;\s*", close)):
            del rewritten_lines[remaining_ubo.start_line - 1:remaining_ubo.end_line]
        else:
            return lines, False

    return rewritten_lines, True


def structural_autofix_push_ubo(lines: list[str]) -> tuple[list[str], bool]:
    """Suggest and apply bounded push/UBO placement changes within one pass.

    Args:
        lines: Shader source lines. The input list is not mutated.

    Returns:
        ``(rewritten_lines, changed)``. No change is made unless both blocks parse,
        stage text is available, and the computed layout permits a supported move
        or swap.

    Invariants:
        Push-constant layout is calculated with a 128-byte limit. Conditional
        members are not moved; fragment-stage members take priority over MVP
        and other vertex-only members.

    Side effects:
        None; this pure helper delegates declarations and semantic defines to
        ``apply_push_ubo_member_moves`` and returns rewritten lines.
    """
    push_idx = next((idx for idx, line in enumerate(lines) if PUSH_LAYOUT_PATTERN.search(line)), None)
    ubo_idx = next((idx for idx, line in enumerate(lines) if UBO_LAYOUT_PATTERN.search(line)), None)
    if push_idx is None or ubo_idx is None:
        return lines, False

    push_block = parse_uniform_block(lines, push_idx)
    ubo_block = parse_uniform_block(lines, ubo_idx)
    if not push_block or not ubo_block:
        return lines, False
    if push_block.instance_name != "config" or ubo_block.instance_name != "global":
        return lines, False

    push_size_max = block_size_bytes(push_block.members, include_conditional=True)
    if push_size_max is None:
        return lines, False

    push_limit = 128
    vertex_text, fragment_text = extract_stage_texts(lines)
    stages_available = bool(vertex_text or fragment_text)
    if not stages_available:
        return lines, False
    aliases = uniform_member_aliases(lines)
    promote, demote = find_fragment_priority_swap(push_block, ubo_block, vertex_text, fragment_text, aliases)
    if promote:
        return apply_push_ubo_member_moves(lines, push_block, ubo_block, promote, demote)

    def _promotable_ubo_members() -> list[tuple[str, int, str, bool]]:
        """List eligible UBO members that may fit in the push block."""
        out: list[tuple[str, int, str, bool]] = []
        seen: set[str] = set()
        for member in ubo_block.members:
            if member.name in seen:
                continue
            seen.add(member.name)
            if member.conditional:
                continue
            usage = member_stage_usage(member.name, vertex_text, fragment_text, aliases)
            if usage == "none":
                continue
            ly = member_layout(member.type_name, member.array_count)
            if ly is None:
                continue
            out.append((member.name, ly[1], usage, member.option_debug_conditional))
        return out

    changed = False
    working_lines = lines

    if push_size_max < push_limit:
        candidates = _promotable_ubo_members()
        selected, _ = choose_candidates_by_priority_budget(
            candidates,
            budget=push_limit - push_size_max,
            fragment_text=fragment_text,
        )
        promote_names = [name for name, _, _, _, _ in selected]
        members_by_name = {member.name: member for member in ubo_block.members}
        while promote_names:
            moved = [members_by_name[name] for name in promote_names]
            resulting_size = block_size_bytes(push_block.members + moved, True)
            if resulting_size is not None and resulting_size <= push_limit:
                break
            promote_names.pop()
        if promote_names:
            updated, did_change = apply_push_ubo_member_moves(
                working_lines,
                push_block,
                ubo_block,
                promote_to_push=promote_names,
                demote_to_ubo=[],
            )
            if did_change:
                working_lines = updated
                changed = True

    return working_lines, changed


def check_block_order_and_push_budget(
    path: Path,
    lines: list[str],
    issues: list[LintIssue],
    strict_structure: bool,
) -> None:
    """Check section order and push/UBO layout budget.

    Args:
        path: File being checked.
        lines: Source lines used for layout parsing.
        issues: Mutable lint-result list receiving findings.
        strict_structure: Enables section-order and push/UBO optimization checks;
            push-byte reporting also applies outside strict mode.

    Returns:
        ``None``.

    Raises:
        None intentionally; unsupported member types produce a lint finding.

    Invariants:
        Push-block size uses worst-case conditional layout for the 128-byte limit
        and also reports a minimum layout with conditionals excluded.

    Side effects:
        Reads no files and writes no files; appends ``LintIssue`` objects only.
    """
    section_positions: dict[str, int] = {}

    pragma_lines = [idx + 1 for idx, line in enumerate(lines) if PRAGMA_PARAMETER_PATTERN.search(line)]
    if pragma_lines:
        section_positions["parameter_pragmas"] = pragma_lines[0]

    push_idx = next((idx for idx, line in enumerate(lines) if PUSH_LAYOUT_PATTERN.search(line)), None)
    ubo_idx = next((idx for idx, line in enumerate(lines) if UBO_LAYOUT_PATTERN.search(line)), None)
    config_define_lines = [idx + 1 for idx, line in enumerate(lines) if CONFIG_DEFINE_PATTERN.match(line)]
    global_define_matches = [
        (idx + 1, GLOBAL_DEFINE_PATTERN.match(line).group(1))
        for idx, line in enumerate(lines)
        if GLOBAL_DEFINE_PATTERN.match(line)
    ]

    push_block = parse_uniform_block(lines, push_idx) if push_idx is not None else None
    ubo_block = parse_uniform_block(lines, ubo_idx) if ubo_idx is not None else None

    if push_block:
        section_positions["push_block_definition"] = push_block.start_line
    elif push_idx is not None:
        section_positions["push_block_definition"] = push_idx + 1

    if config_define_lines:
        section_positions["push_block_semantic_defines"] = config_define_lines[0]

    if ubo_block:
        section_positions["ubo_definition"] = ubo_block.start_line
    elif ubo_idx is not None:
        section_positions["ubo_definition"] = ubo_idx + 1

    if global_define_matches:
        section_positions["ubo_semantic_defines"] = global_define_matches[0][0]

    if strict_structure:
        ordered_sections = [
            "parameter_pragmas",
            "push_block_definition",
            "push_block_semantic_defines",
            "ubo_definition",
            "ubo_semantic_defines",
        ]

        prev_name: str | None = None
        prev_line: int | None = None
        pretty_names = {
            "parameter_pragmas": "parameter pragmas",
            "push_block_definition": "push block definition",
            "push_block_semantic_defines": "push block semantic defines",
            "ubo_definition": "UBO definition",
            "ubo_semantic_defines": "UBO semantic defines",
        }

        for section in ordered_sections:
            line_no = section_positions.get(section)
            if line_no is None:
                continue
            if prev_line is not None and line_no < prev_line:
                issues.append(
                    LintIssue(
                        path=path,
                        line=line_no,
                        message=(
                            "Section order violation: "
                            f"'{pretty_names[section]}' must appear after '{pretty_names[prev_name]}'"
                        ),
                    )
                )
            else:
                prev_name = section
                prev_line = line_no

    if not push_block:
        if strict_structure and ubo_block and ubo_block.members:
            issues.append(LintIssue(
                path=path, line=ubo_block.start_line,
                message="Push block underutilized: create a push block, prioritizing fragment data before MVP",
            ))
        return

    # Evaluate push-constant budget using maximum possible size across
    # conditional compilation paths, while also reporting a minimum bound.
    push_size_min = block_size_bytes(push_block.members, include_conditional=False)
    push_size_max = block_size_bytes(push_block.members, include_conditional=True)

    if push_size_min is None or push_size_max is None:
        issues.append(
            LintIssue(
                path=path,
                line=push_block.start_line,
                message="Unable to compute push block size due to unsupported push-constant type(s)",
            )
        )
        return

    push_limit = 128
    if push_size_max > push_limit:
        issues.append(
            LintIssue(
                path=path,
                line=push_block.start_line,
                message=(
                    "Push block exceeds 128-byte limit: "
                    f"min={push_size_min}B, max={push_size_max}B"
                ),
            )
        )
        return

    if not strict_structure or not ubo_block:
        return

    ubo_non_mvp_semantics = [name for _, name in global_define_matches if name != "MVP"]
    if not ubo_non_mvp_semantics:
        for member in ubo_block.members:
            if member.name != "MVP":
                ubo_non_mvp_semantics.append(member.name)

    # Determine stage texts so that fragment-stage constants get priority for push
    # block space (push constants are faster; fragment runs every pixel).
    vertex_text, fragment_text = extract_stage_texts(lines)
    stages_available = bool(vertex_text or fragment_text)
    aliases = uniform_member_aliases(lines)

    if stages_available:
        promote, demote = find_fragment_priority_swap(
            push_block, ubo_block, vertex_text, fragment_text, aliases, include_conditional=True,
        )
        if promote:
            issues.append(LintIssue(
                path=path, line=push_block.start_line,
                message=("Push block layout suboptimal: promote fragment member(s) "
                         f"({', '.join(promote)}) and demote lower-priority push member(s) ({', '.join(demote)})"),
            ))
            return

    if push_size_max >= push_limit:
        return

    mvp = next((member for member in ubo_block.members if member.name == "MVP" and not member.conditional), None)
    mvp_size = block_size_bytes(push_block.members + [mvp], True) if mvp else None
    if not ubo_non_mvp_semantics and (mvp_size is None or mvp_size > push_limit):
        return

    # Build stage-prioritized candidates: fragment/both > vertex > none.
    # Fragment-stage constants benefit most from push-block placement and are
    # selected before vertex-only members by the knapsack.
    seen_cand: set[str] = set()
    staged_candidates: list[tuple[str, int, str, bool]] = []
    for member in ubo_block.members:
        if member.name in seen_cand:
            continue
        seen_cand.add(member.name)
        ly = member_layout(member.type_name, member.array_count)
        if ly is None:
            continue
        _, size = ly
        usage = member_stage_usage(member.name, vertex_text, fragment_text, aliases) if stages_available else "none"
        staged_candidates.append((member.name, size, usage, member.option_debug_conditional))

    # Debug members rank below other members of the same stage.
    staged_candidates.sort(key=lambda x: (_STAGE_PRIORITY.get(x[2], 2), x[3], x[0]))

    # Budgeted utility selection with rough O-analysis. Fragment-heavy and
    # higher-complexity constants break ties within each stage/debug tier.
    remaining = push_limit - push_size_max
    selected_enriched, deferred_enriched = choose_candidates_by_priority_budget(
        staged_candidates,
        budget=remaining,
        fragment_text=fragment_text,
    )
    selected = [(n, s) for n, s, _, _, _ in selected_enriched]
    members_by_name = {member.name: member for member in ubo_block.members}
    while selected:
        moved = [members_by_name[name] for name, _ in selected]
        target = block_size_bytes(push_block.members + moved, True)
        if target is not None and target <= push_limit:
            break
        selected.pop()
    target = block_size_bytes(
        push_block.members + [members_by_name[name] for name, _ in selected],
        True,
    )

    usage_map = {n: u for n, _, u, _ in staged_candidates}
    debug_map = {n: dbg for n, _, _, dbg in staged_candidates}

    def _fmt_candidate(name: str, size: int) -> str:
        """Format a candidate name with byte, stage, and debug annotations."""
        u = usage_map.get(name, "none")
        dbg = debug_map.get(name, False)
        if dbg and u != "none":
            tag = f"/{u}/debug"
        elif dbg:
            tag = "/debug"
        elif u != "none":
            tag = f"/{u}"
        else:
            tag = ""
        return f"{name}({size}B{tag})"

    if selected:
        move_list = ", ".join(_fmt_candidate(n, s) for n, s in selected)
        deferred_note = ""
        if deferred_enriched:
            deferred_names = ", ".join(n for n, *_ in deferred_enriched[:6])
            deferred_note = f" Deferred by rough O-priority due to limited push space: {deferred_names}."
        message = (
            "Push block underutilized: "
            f"min={push_size_min}B, max={push_size_max}B (<128B) with UBO semantics; "
            f"move candidate(s) from UBO -> push to approach 128B (target {target}B): {move_list}"
            f"{deferred_note}"
        )
    else:
        message = (
            "Push block underutilized: "
            f"min={push_size_min}B, max={push_size_max}B (<128B) with UBO semantics; "
            "no fit-to-gap suggestion could be derived from parsed UBO members"
        )

    issues.append(LintIssue(path=path, line=push_block.start_line, message=message))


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
                        "'#pragma include_optional \"../config/options.cfg\"' "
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
                f"({used_desc}) but file is missing '#pragma include_optional \"../config/options.cfg\"'"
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


def lint_one_file(
    path: Path,
    fix: bool,
    strict_structure: bool,
    fix_structure: bool,
    dry_run: bool,
) -> tuple[list[LintIssue], bool]:
    """Lint and optionally fix one shader/include file.

    Args:
        fix: Apply whitespace, tab, blank-line, and trailing-newline fixes.
        strict_structure: Enable structural checks.
        fix_structure: Apply supported strict structural block autofixes.
        dry_run: Report potential structural/formatting changes without writing.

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

    try:
        production_relative = path.resolve().relative_to(DEFAULT_SHADER_DIR.resolve()).as_posix()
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


if __name__ == "__main__":
    raise SystemExit(main())
