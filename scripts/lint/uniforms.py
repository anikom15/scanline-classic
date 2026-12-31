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


"""Uniform-block parsing and std430 layout calculations."""

from __future__ import annotations

import re

from .constants import BLOCK_MEMBER_PATTERN, COMMENT_BLOCK_PATTERN
from .models import BlockMember, UniformBlock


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
