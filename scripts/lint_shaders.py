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


"""Command-line entry point and compatibility facade for shader linting."""

from __future__ import annotations

from pathlib import Path

if __package__:
    from .lint.constants import *
    from .lint.models import *
    from .lint.push_layout import *
    from .lint.registration import *
    from .lint.rules import *
    from .lint.stages import *
    from .lint.uniforms import *
    from .lint.utils import *
    from .lint import runner as _runner
else:
    from lint.constants import *
    from lint.models import *
    from lint.push_layout import *
    from lint.registration import *
    from lint.rules import *
    from lint.stages import *
    from lint.uniforms import *
    from lint.utils import *
    from lint import runner as _runner


def lint_one_file(
    path: Path,
    fix: bool,
    strict_structure: bool,
    fix_structure: bool,
    dry_run: bool,
) -> tuple[list[LintIssue], bool]:
    """Lint one shader using the facade's configurable default shader root."""
    return _runner.lint_one_file(
        path, fix, strict_structure, fix_structure, dry_run,
        shader_root=DEFAULT_SHADER_DIR,
    )


def parse_args():
    """Parse command-line arguments for the shader linter."""
    return _runner.parse_args()


def main() -> int:
    """Run the shader linter command-line interface."""
    return _runner.main()


if __name__ == "__main__":
    raise SystemExit(main())
