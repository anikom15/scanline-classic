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


"""Validation for direct pseudo-64 shader registrations."""

from __future__ import annotations

import json
from pathlib import Path, PurePosixPath, PureWindowsPath

from .constants import (
    DEFAULT_SHADER_DIR, PSEUDO64_API_SYMBOL_PATTERN, PSEUDO64_IMPLEMENTATION_PATHS,
    ROOT, SHADER_EXTENSIONS,
)
from .models import LintIssue
from .utils import iter_shader_files, strip_comments_lines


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
