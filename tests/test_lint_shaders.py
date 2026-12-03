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

import tempfile
import unittest
from pathlib import Path

from scripts.lint_shaders import (
    LintIssue,
    check_control_kr_braces,
    check_header_section_order,
    check_shader_stage_flow,
    check_unconditional_preprocessor_directives,
    check_unused_includes,
    member_layout,
    strip_comments_lines,
)


class UnusedIncludeTests(unittest.TestCase):
    def lint_include(self, include_source):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            host_path = root / 'host.slang'
            include_path = root / 'unused.inc'
            include_path.write_text(include_source, encoding='utf-8')

            issues: list[LintIssue] = []
            check_unused_includes(host_path, ['#include "unused.inc"'], issues)
            return issues

    def test_unused_include_with_main_function_is_allowed(self):
        issues = self.lint_include(
            '#pragma parameter Unused "Unused" 0.0 0.0 1.0 0.1\n'
            'void main()\n'
            '{\n'
            '}\n'
        )

        self.assertEqual(issues, [])

    def test_unused_include_without_main_function_is_reported(self):
        issues = self.lint_include(
            '#pragma parameter Unused "Unused" 0.0 0.0 1.0 0.1\n'
            'void helper()\n'
            '{\n'
            '}\n'
        )

        self.assertEqual(len(issues), 1)
        self.assertIn('Unused include', issues[0].message)


class ShaderLintHelperTests(unittest.TestCase):
    def test_shader_version_directive_remains_first_line(self):
        shader_root = Path(__file__).resolve().parent.parent / 'shaders'

        for path in shader_root.rglob('*.slang'):
            lines = path.read_text(encoding='utf-8').splitlines()
            if any(line.startswith('#version ') for line in lines):
                with self.subTest(path=path):
                    self.assertTrue(lines[0].startswith('#version '))

    def test_substantial_shader_files_have_full_license_boilerplate(self):
        shader_root = Path(__file__).resolve().parent.parent / 'shaders'
        gpl_notice = (
            'This program is free software',
            'GNU General Public License',
            'WITHOUT ANY WARRANTY',
            'https://www.gnu.org/licenses/',
        )
        apache_notice = (
            'Licensed under the Apache License, Version 2.0',
            'http://www.apache.org/licenses/LICENSE-2.0',
            'AS IS',
            'limitations under the License',
        )

        for path in (*shader_root.rglob('*.slang'), *shader_root.rglob('*.inc')):
            if path.stat().st_size < 1000:
                continue
            contents = path.read_text(encoding='utf-8')
            required_notice = apache_notice if 'Apache License, Version 2.0' in contents else gpl_notice
            with self.subTest(path=path):
                for phrase in required_notice:
                    self.assertIn(phrase, contents)

    def test_strip_comments_removes_line_and_multiline_comments(self):
        self.assertEqual(
            strip_comments_lines(
                [
                    'value /* start',
                    'end */ = 1; // trailing',
                    '// whole line',
                ]
            ),
            ['value ', ' = 1; ', ''],
        )

    def test_header_order_accepts_full_shader_header(self):
        path = Path('valid.slang')
        lines = [
            '#version 450',
            '',
            '// Filename: valid.slang',
            '//',
            '// Copyright (C) 2026 Example',
            '// This program is free software under the GNU GPL.',
            '',
            '#pragma name Valid',
            '#pragma format R8G8B8A8_UNORM',
            '#include "common.inc"',
            '#pragma include_optional "../config/options.cfg"',
            '#pragma parameter VALUE "Value" 0.0 0.0 1.0 0.1',
        ]

        issues: list[LintIssue] = []
        check_header_section_order(path, lines, issues)

        self.assertEqual(issues, [])

    def test_header_order_reports_filename_mismatch(self):
        path = Path('actual.slang')
        lines = [
            '#version 450',
            '',
            '// Filename: other.slang',
            '//',
            '// Copyright (C) 2026 Example',
        ]

        issues: list[LintIssue] = []
        check_header_section_order(path, lines, issues)

        self.assertTrue(any('Filename identifier mismatch' in issue.message for issue in issues))

    def test_stage_flow_accepts_one_vertex_and_fragment_stage(self):
        path = Path('valid.slang')
        lines = [
            '#pragma stage vertex',
            'void main() { gl_Position = vec4(0.0); }',
            '#pragma stage fragment',
            'void main() { FragColor = vec4(1.0); }',
        ]

        issues: list[LintIssue] = []
        check_shader_stage_flow(path, lines, issues)

        self.assertEqual(issues, [])

    def test_stage_flow_rejects_stage_markers_in_include_files(self):
        path = Path('shared.inc')
        issues: list[LintIssue] = []

        check_shader_stage_flow(path, ['#pragma stage vertex'], issues)

        self.assertEqual(len(issues), 1)
        self.assertIn('not allowed in .inc files', issues[0].message)

    def test_preprocessor_pragmas_and_includes_must_be_unconditional(self):
        lines = [
            '#pragma name Valid',
            '#include "common.inc"',
            '#if defined(OPTION_DEBUG)',
            '#pragma parameter DEBUG_VALUE "Debug" 0.0 0.0 1.0 1.0',
            '#ifdef ENABLE_FEATURE',
            '#include "feature.inc"',
            '#endif',
            '#endif',
        ]
        issues: list[LintIssue] = []

        check_unconditional_preprocessor_directives(Path('shader.slang'), lines, issues)

        self.assertEqual([issue.line for issue in issues], [4, 6])
        self.assertTrue(all('directive is ambiguous' in issue.message for issue in issues))

    def test_preprocessor_directive_check_ignores_comments(self):
        lines = [
            '// #include "commented.inc"',
            '/*',
            '#pragma parameter COMMENTED "Commented" 0.0 0.0 1.0 1.0',
            '*/',
            '#if defined(OPTION_DEBUG)',
            '// #pragma parameter ALSO_COMMENTED "Commented" 0.0 0.0 1.0 1.0',
            '#endif',
        ]
        issues: list[LintIssue] = []

        check_unconditional_preprocessor_directives(Path('shader.slang'), lines, issues)

        self.assertEqual(issues, [])

    def test_control_flow_requires_opening_brace_on_keyword_line(self):
        issues: list[LintIssue] = []

        check_control_kr_braces(Path('shader.slang'), ['if (enabled)', '{'], issues)

        self.assertEqual(len(issues), 2)
        self.assertIn("move '{' onto the same line", issues[0].message)

    def test_member_layout_accounts_for_array_stride(self):
        self.assertEqual(member_layout('vec3', 2), (16, 32))
        self.assertIsNone(member_layout('unsupported', 1))


if __name__ == '__main__':
    unittest.main()
