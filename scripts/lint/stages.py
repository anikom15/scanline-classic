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


"""Shader stage, coordinate, and universal-declaration checks."""

from __future__ import annotations

from pathlib import Path
import re

from .constants import (
    ALLOW_STAGE_LOCAL_DIRECTIVE,
    COMMENT_OR_STRING_PATTERN,
    DEFAULT_SHADER_DIR,
    DEFINE_VALUE_PATTERN,
    FRAG_COORD_PATTERN,
    INCLUDE_PATTERN,
    INCLUDE_STAGE_PATTERN,
    MAIN_DECLARATION_PATTERN,
    SHADER_EXTENSIONS,
    STAGE_PATTERN,
    TEXCOORD_INPUT_PATTERN,
    VARIABLE_DECL_PATTERN,
    VTEXCOORD_DECLARATION_PATTERN,
    VTEXCOORD_INPUT_PATTERN,
    VTEXCOORD_OUTPUT_PATTERN,
)
from .models import LintIssue, UniversalSymbol
from .utils import find_next_significant, has_word, strip_comments_lines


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
