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
    DEFAULT_SHADER_DIR,
    LintIssue,
    check_control_kr_braces,
    check_header_section_order,
    check_transitive_options_order,
    check_shader_stage_flow,
    check_unconditional_preprocessor_directives,
    check_unused_includes,
    lint_one_file,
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

    def test_parameter_metadata_include_is_not_unused(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parameters = root / 'menus' / 'parameters'
            parameters.mkdir(parents=True)
            (parameters / 'menu.inc').write_text(
                '#pragma parameter VALUE "Value" 0.0 0.0 1.0 0.1\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_unused_includes(root / 'host.slang', ['#include "menus/parameters/menu.inc"'], issues)
            self.assertEqual(issues, [])

    def test_parameter_include_with_code_is_still_checked(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parameters = root / 'menus' / 'parameters'
            parameters.mkdir(parents=True)
            (parameters / 'menu.inc').write_text(
                '#pragma parameter VALUE "Value" 0.0 0.0 1.0 0.1\n'
                'float helper() { return 1.0; }\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_unused_includes(root / 'host.slang', ['#include "menus/parameters/menu.inc"'], issues)
            self.assertEqual(len(issues), 1)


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

    def test_header_order_reports_version_after_first_line(self):
        issues: list[LintIssue] = []
        check_header_section_order(Path('valid.slang'), [
            '// comment', '#version 450', '', '// Filename: valid.slang',
            '//', '// Copyright (C) 2026 Example',
        ], issues)
        self.assertTrue(any("'#version' must be the first line" in issue.message for issue in issues))

    def test_header_order_allows_interleaved_includes_and_options(self):
        lines = [
            '#version 450', '', '// Filename: valid.slang', '//',
            '// Copyright (C) 2026 Example', '',
            '#pragma name Valid',
            '#include "common.inc"',
            '#include "menus/parameters/one.inc"',
            '#pragma include_optional "../config/options.cfg"',
            '#include "menus/parameters/two.inc"',
            '#pragma parameter VALUE "Value" 0.0 0.0 1.0 0.1',
            '#include "shared.inc"',
        ]
        issues: list[LintIssue] = []
        check_header_section_order(Path('valid.slang'), lines, issues)
        self.assertEqual(issues, [])

    def test_header_order_requires_name_before_format(self):
        issues: list[LintIssue] = []
        check_header_section_order(Path('valid.slang'), [
            '#version 450', '', '// Filename: valid.slang', '//',
            '// Copyright (C) 2026 Example', '',
            '#pragma format R8G8B8A8_UNORM', '#pragma name Valid',
        ], issues)
        self.assertTrue(any("'#pragma name' must precede" in issue.message for issue in issues))

    def test_structural_fix_does_not_reorder_header_includes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / 'valid.slang'
            source = (
                '#version 450\n\n// Filename: valid.slang\n//\n'
                '// Copyright (C) 2026 Example\n\n'
                '#include "common.inc"\n'
                '#pragma include_optional "../config/options.cfg"\n'
                '#include "region.inc"\n'
                '#pragma stage vertex\nvoid main() {}\n'
                '#pragma stage fragment\nvoid main() {}\n'
            )
            path.write_text(source, encoding='utf-8')
            lint_one_file(path, fix=False, strict_structure=True, fix_structure=True, dry_run=False)
            self.assertEqual(path.read_text(encoding='utf-8'), source)

    def test_transitive_options_follow_include_order(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            shader = root / 'host.slang'
            (root / 'wrapper.inc').write_text('#include "helper.inc"\n', encoding='utf-8')
            (root / 'helper.inc').write_text('#ifdef OPTION_DEBUG\n#endif\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_transitive_options_order(shader, [
                '#include "wrapper.inc"',
                '#pragma include_optional "../config/options.cfg"',
            ], issues)
            self.assertEqual(len(issues), 1)
            self.assertEqual(issues[0].line, 1)
            self.assertIn('helper.inc:1', issues[0].message)

            issues.clear()
            check_transitive_options_order(shader, [
                '#pragma include_optional "../config/options.cfg"',
                '#include "wrapper.inc"',
            ], issues)
            self.assertEqual(issues, [])

    def test_transitive_options_accept_config_inside_include(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'wrapper.inc').write_text(
                '#pragma include_optional "../config/options.cfg"\n'
                '#include "helper.inc"\n', encoding='utf-8')
            (root / 'helper.inc').write_text(
                '/* #ifdef OPTION_DEBUG */\n#ifdef OPTION_DEBUG\n#endif\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_transitive_options_order(root / 'host.slang', ['#include "wrapper.inc"'], issues)
            self.assertEqual(issues, [])

    def test_transitive_options_propagates_config_to_next_include(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'options.inc').write_text(
                '#pragma include_optional "../config/options.cfg"\n', encoding='utf-8')
            (root / 'helper.inc').write_text('#ifdef OPTION_DEBUG\n#endif\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_transitive_options_order(
                root / 'host.slang', ['#include "options.inc"', '#include "helper.inc"'], issues)
            self.assertEqual(issues, [])

    def test_transitive_options_checks_generated_timing_include(self):
        issues: list[LintIssue] = []
        check_transitive_options_order(
            DEFAULT_SHADER_DIR / 'example.slang', ['#include "timing-profiles.inc"'], issues)
        self.assertEqual(len(issues), 1)
        self.assertIn('timing-profiles.inc:', issues[0].message)
        self.assertIn('before the optional options include', issues[0].message)
        issues.clear()
        check_transitive_options_order(DEFAULT_SHADER_DIR / 'example.slang', [
            '#pragma include_optional "../config/options.cfg"',
            '#include "timing-profiles.inc"',
        ], issues)
        self.assertEqual(issues, [])

    def test_transitive_options_reports_missing_include_and_cycle(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'wrapper.inc').write_text(
                '#include "wrapper.inc"\n', encoding='utf-8')
            for include, expected in [('missing.inc', 'not found'), ('wrapper.inc', 'cycle')]:
                with self.subTest(include=include):
                    issues: list[LintIssue] = []
                    check_transitive_options_order(
                        root / 'host.slang', [f'#include "{include}"'], issues)
                    self.assertEqual(len(issues), 1)
                    self.assertIn(expected, issues[0].message)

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

    def test_stage_flow_allows_explicit_complete_stage_templates(self):
        issues: list[LintIssue] = []
        check_shader_stage_flow(Path('shared.inc'), [
            '// lint: allow-stage-template', '#pragma stage vertex', '#pragma stage fragment',
        ], issues)
        self.assertEqual(issues, [])

    def test_stage_flow_rejects_malformed_stage_template(self):
        issues: list[LintIssue] = []
        check_shader_stage_flow(Path('shared.inc'), [
            '// lint: allow-stage-template', '#pragma stage fragment', '#pragma stage vertex',
        ], issues)
        self.assertTrue(any('vertex' in issue.message and 'fragment' in issue.message for issue in issues))

    def test_stage_flow_checks_order_of_included_stages(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            (root / 'stages.inc').write_text(
                '#pragma stage fragment\n#pragma stage vertex\n', encoding='utf-8')
            issues: list[LintIssue] = []
            check_shader_stage_flow(root / 'host.slang', ['#include "stages.inc"'], issues)
            self.assertTrue(any('vertex shader section must appear before fragment' in issue.message
                                for issue in issues))

    def test_stage_flow_tracks_macro_alias_usage(self):
        lines = [
            'const float VALUE = 1.0;',
            '#define FIRST VALUE',
            '#define SECOND FIRST',
            '#pragma stage vertex', 'void main() { float x = SECOND; }',
            '#pragma stage fragment', 'void main() { float x = FIRST; }',
        ]
        issues: list[LintIssue] = []
        check_shader_stage_flow(Path('valid.slang'), lines, issues)
        self.assertEqual(issues, [])

        issues.clear()
        lines[-1] = 'void main() {}'
        check_shader_stage_flow(Path('valid.slang'), lines, issues)
        self.assertTrue(any("'VALUE' is used in vertex section only" in issue.message for issue in issues))

    def test_stage_flow_tracks_macros_used_in_universal_functions(self):
        issues: list[LintIssue] = []
        check_shader_stage_flow(Path('valid.slang'), [
            'const float VALUE = 1.0;',
            '#define ALIAS VALUE',
            'float helper() { return ALIAS; }',
            '#pragma stage vertex', 'void main() { float x = helper(); }',
            '#pragma stage fragment', 'void main() { float x = helper(); }',
        ], issues)
        self.assertEqual(issues, [])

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
