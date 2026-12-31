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


"""Shared shader-linter paths, patterns, and recognized options."""

from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent.parent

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

INCLUDE_OPTIONS_CFG_PATTERN = re.compile(r'^\s*#pragma\s+include_optional\s+"(?:\.\./)+config/options\.cfg"\s*$')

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

__all__ = [name for name in globals() if name.isupper()] + ["load_valid_options_from_skeleton"]
