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


"""Data models shared by shader-linter checks."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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

__all__ = ["LintIssue", "BlockMember", "UniformBlock", "UniversalSymbol"]
