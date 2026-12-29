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


"""Push-constant placement analysis and structural autofixes."""

from __future__ import annotations

import re
from pathlib import Path

from .constants import (
    CONFIG_DEFINE_FULL_PATTERN,
    CONFIG_DEFINE_PATTERN,
    GLOBAL_DEFINE_FULL_PATTERN,
    GLOBAL_DEFINE_PATTERN,
    PRAGMA_PARAMETER_PATTERN,
    PUSH_LAYOUT_PATTERN,
    STAGE_PATTERN,
    UBO_LAYOUT_PATTERN,
)
from .models import BlockMember, LintIssue, UniformBlock
from .uniforms import block_size_bytes, member_layout, parse_uniform_block
from .utils import has_word, strip_comments_lines


def check_mvp_compatibility(path: Path, lines: list[str], issues: list[LintIssue]) -> None:
    """Reject push-block MVP declarations reachable with the layout opt-out undefined."""
    option = "OPTION_UBO_NONCOMPATIBLE"
    directive = re.compile(r"^\s*#\s*(ifdef|ifndef|if|elif|else|endif)\b(.*)")
    defined = re.compile(rf"(!\s*)?defined\s*(?:\(\s*{option}\s*\)|\s+{option})")
    active = True
    branches: list[tuple[bool, bool]] = []
    default_lines: list[str] = []
    for line in strip_comments_lines(lines):
        match = directive.match(line)
        if not match:
            default_lines.append(line if active else "")
            continue
        default_lines.append("")
        kind, expression = match.group(1), match.group(2).strip()
        if kind == "endif":
            if branches:
                active, _ = branches.pop()
            continue

        # Only resolve the layout switch and literal conditions. Unrelated
        # options can take either branch while the compatibility layout is active.
        condition = None
        if kind in ("ifdef", "ifndef") and expression == option:
            condition = kind == "ifndef"
        elif kind in ("if", "elif"):
            test = defined.fullmatch(expression)
            if test:
                condition = bool(test.group(1))
            elif expression in ("0", "1"):
                condition = expression == "1"
        elif kind == "else":
            condition = True

        if kind in ("if", "ifdef", "ifndef"):
            branches.append((active, active))
        if branches:
            parent, remaining = branches[-1]
            active = remaining and condition is not False
            branches[-1] = (parent, remaining and condition is not True)

    source = "\n".join(default_lines)
    push_block = re.compile(r"\blayout\s*\([^)]*\bpush_constant\b[^)]*\)\s*uniform\s+\w+\s*\{([^{}]*)\}")
    for block in push_block.finditer(source):
        member = re.search(r"\bMVP\b", block.group(1))
        if member:
            issues.append(LintIssue(
                path=path,
                line=source.count("\n", 0, block.start(1) + member.start()) + 1,
                message=f"MVP must use a UBO by default. Guard push-constant MVP with #ifdef {option}",
            ))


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


# Fragment constants have priority because this block serves every pixel.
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
        if candidate.name == "MVP":
            continue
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
        members are not moved. MVP is never promoted to push constants.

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
            if member.conditional or member.name == "MVP":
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
        if strict_structure and ubo_block and any(member.name != "MVP" for member in ubo_block.members):
            issues.append(LintIssue(
                path=path, line=ubo_block.start_line,
                message="Push block underutilized: create a push block, prioritizing fragment data",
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

    if not ubo_non_mvp_semantics:
        return

    # Build stage-prioritized candidates: fragment/both > vertex > none.
    # Fragment-stage constants benefit most from push-block placement and are
    # selected before vertex-only members by the knapsack.
    seen_cand: set[str] = set()
    staged_candidates: list[tuple[str, int, str, bool]] = []
    for member in ubo_block.members:
        if member.name == "MVP" or member.name in seen_cand:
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
