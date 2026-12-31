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


"""Small shared utilities for shader source processing."""

from __future__ import annotations

from pathlib import Path
import re

from .constants import SHADER_EXTENSIONS


def iter_shader_files(root: Path) -> list[Path]:
    """Return sorted shader/include files below ``root``."""
    return sorted(
        path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in SHADER_EXTENSIONS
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
