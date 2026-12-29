"""Tests for shader linting, formatting fixes, and layout calculations."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import lint_shaders as lint


class ShaderLintTests(unittest.TestCase):
    """Cover shader discovery, parsing, stage rules, and safe fixes."""

    def test_vertex_position_requires_frontend_mvp(self):
        """Check each vertex position write, including multiline and commented code."""
        fixtures = Path(__file__).parent / "shadercases" / "lint"
        expected = {
            "mvp-valid.slang": [],
            "mvp-invalid.slang": [13, 14, 15, 16],
            "mvp-missing.slang": [3],
            "mvp-wrapper.slang": [],
        }
        for strict in (False, True):
            for name, lines in expected.items():
                with self.subTest(strict=strict, name=name):
                    issues, _ = lint.lint_one_file(fixtures / name, False, strict, False, False)
                    actual = [issue.line for issue in issues if issue.message.startswith("Vertex position")]
                    self.assertEqual(actual, lines)

    def test_push_layout_keeps_mvp_in_ubo_when_push_space_is_available(self):
        """Strict layout lint and autofix preserve the compatible MVP placement."""
        path = Path(__file__).parent / "shadercases" / "lint" / "push-mvp-promote.slang"
        lines = path.read_text(encoding="utf-8").splitlines()
        issues = []
        lint.check_block_order_and_push_budget(path, lines, issues, True)
        self.assertEqual(issues, [])
        fixed, changed = lint.structural_autofix_push_ubo(lines)
        self.assertFalse(changed)
        self.assertEqual(fixed, lines)

    def test_mvp_compatibility_requires_opt_out_for_push_constants(self):
        """Both lint modes enforce the default layout through conditional branches."""
        option = "OPTION_UBO_NONCOMPATIBLE"
        push = "layout(push_constant, std430) uniform Push { mat4 MVP; } config;"
        ubo = "layout(std140, set = 0, binding = 0) uniform UBO { mat4 MVP; } config;"
        cases = {
            "unconditional": ([push], True),
            "guarded block": ([f"#ifdef {option}", push, "#else", ubo, "#endif"], False),
            "guarded member": ([
                "layout(push_constant) uniform Push {", "    vec4 SourceSize;",
                f"#if defined({option})", "    mat4 MVP;", "#endif", "} config;",
            ], False),
            "inverse branch": ([f"#ifndef {option}", ubo, "#else", push, "#endif"], False),
            "wrong branch": ([f"#ifdef {option}", ubo, "#else", push, "#endif"], True),
            "unrelated branch": (["#ifdef OPTION_DEBUG", push, "#endif"], True),
            "nested opt-out": (["#ifdef OPTION_DEBUG", f"#ifdef {option}", push, "#endif", "#endif"], False),
            "opt-out elif": (["#ifdef OPTION_DEBUG", ubo, f"#elif defined {option}", push, "#endif"], False),
            "following elif": ([f"#ifdef {option}", ubo, "#elif defined(OPTION_DEBUG)", push, "#endif"], True),
            "comment": ([f"/* {push} */", ubo], False),
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mvp-compatibility.slang"
            for name, (lines, invalid) in cases.items():
                path.write_text("\n".join(lines) + "\n", encoding="utf-8")
                for strict in (False, True):
                    with self.subTest(name=name, strict=strict):
                        issues, _ = lint.lint_one_file(path, False, strict, False, False)
                        findings = [issue for issue in issues if issue.message.startswith("MVP must use a UBO")]
                        self.assertEqual(len(findings), int(invalid))
                        if invalid:
                            self.assertEqual(findings[0].line, lines.index(push) + 1)

    def test_strict_push_layout_swaps_mvp_first_for_fragment_data(self):
        """Fragment consumers displace MVP even when the push block is not full."""
        path = Path(__file__).parent / "shadercases" / "lint" / "push-fragment-swap.slang"
        lines = path.read_text(encoding="utf-8").splitlines()
        issues = []
        lint.check_block_order_and_push_budget(path, lines, issues, True)
        self.assertTrue(any("suboptimal" in issue.message for issue in issues))
        fixed, changed = lint.structural_autofix_push_ubo(lines)
        self.assertTrue(changed)
        push_index = next(i for i, line in enumerate(fixed) if lint.PUSH_LAYOUT_PATTERN.search(line))
        ubo_index = next(i for i, line in enumerate(fixed) if lint.UBO_LAYOUT_PATTERN.search(line))
        push = lint.parse_uniform_block(fixed, push_index)
        ubo = lint.parse_uniform_block(fixed, ubo_index)
        self.assertIsNotNone(push)
        self.assertIsNotNone(ubo)
        self.assertEqual({member.name for member in push.members}, {"VertexData", "FragmentData"})
        self.assertEqual({member.name for member in ubo.members}, {"MVP"})
        self.assertLessEqual(lint.block_size_bytes(push.members, True), 128)
        self.assertIn("gl_Position = global.MVP * Position;", "\n".join(fixed))
        self.assertIn("config.FragmentData[1]", "\n".join(fixed))

    def test_fragment_candidates_outrank_multiple_vertex_candidates(self):
        """Fragment usage wins even when more vertex-only members would fit."""
        for debug in (False, True):
            with self.subTest(debug=debug):
                candidates = [("Color", 64, "both", debug)]
                candidates.extend((f"Vertex{i}", 16, "vertex", False) for i in range(4))
                selected, _ = lint.choose_candidates_by_priority_budget(candidates, 64, "")
                self.assertEqual([item[0] for item in selected], ["Color"])

    def test_strict_push_layout_reports_conditional_fragment_priority(self):
        """Report conditional fragment data even when it cannot be autofixed."""
        path = Path(__file__).parent / "shadercases" / "lint" / "push-fragment-conditional.slang"
        lines = path.read_text(encoding="utf-8").splitlines()
        issues = []
        lint.check_block_order_and_push_budget(path, lines, issues, True)
        self.assertTrue(any("FragmentData" in issue.message and "MVP" in issue.message for issue in issues))
        fixed, changed = lint.structural_autofix_push_ubo(lines)
        self.assertFalse(changed)
        self.assertEqual(fixed, lines)

    def test_strict_push_layout_preserves_nondebug_fragment_priority(self):
        """Non-debug fragment uniforms outrank debug-only fragment uniforms."""
        path = Path(__file__).parent / "shadercases" / "lint" / "push-debug-priority.slang"
        lines = path.read_text(encoding="utf-8").splitlines()
        issues = []
        lint.check_block_order_and_push_budget(path, lines, issues, True)
        self.assertTrue(any("StableData" in issue.message and "DebugExtra" in issue.message for issue in issues))
        fixed, changed = lint.structural_autofix_push_ubo(lines)
        self.assertFalse(changed)
        self.assertEqual(fixed, lines)

    def test_strict_push_layout_detects_fragment_semantic_aliases(self):
        """Uniform aliases count as fragment uses even when their names differ."""
        path = Path(__file__).parent / "shadercases" / "lint" / "push-fragment-alias.slang"
        lines = path.read_text(encoding="utf-8").splitlines()
        issues = []
        lint.check_block_order_and_push_budget(path, lines, issues, True)
        self.assertTrue(any("suboptimal" in issue.message for issue in issues))
        fixed, changed = lint.structural_autofix_push_ubo(lines)
        self.assertTrue(changed)
        self.assertIn("#define PIXEL_DATA config.FragmentData", "\n".join(fixed))

    def test_strict_fix_accounts_for_promoted_member_alignment(self):
        """Promotion must not exceed the limit after members are reordered."""
        source = Path(__file__).parent / "shadercases" / "lint" / "push-alignment.slang"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / source.name
            path.write_text(source.read_text(encoding="utf-8"), encoding="utf-8")
            issues, changed = lint.lint_one_file(path, False, True, True, False)
            self.assertTrue(changed)
            self.assertFalse(any("exceeds 128-byte" in issue.message for issue in issues))
            lines = path.read_text(encoding="utf-8").splitlines()
            push_index = next(i for i, line in enumerate(lines) if lint.PUSH_LAYOUT_PATTERN.search(line))
            push = lint.parse_uniform_block(lines, push_index)
            self.assertIsNotNone(push)
            self.assertLessEqual(lint.block_size_bytes(push.members, True), 128)

    def test_strict_fix_preserves_comments_and_conditionally_nonempty_ubos(self):
        """Do not delete comments or produce a UBO empty in some variants."""
        fixtures = Path(__file__).parent / "shadercases" / "lint"
        for name in ("push-mvp-commented.slang", "push-mvp-conditional.slang"):
            with self.subTest(name=name):
                lines = (fixtures / name).read_text(encoding="utf-8").splitlines()
                fixed, changed = lint.structural_autofix_push_ubo(lines)
                self.assertFalse(changed)
                self.assertEqual(fixed, lines)

    def test_production_fp64_checks_ignore_comments_and_report_code(self):
        """Native types and identifiable emulation in production are rejected."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "consumer.inc"
            with mock.patch.object(lint, "DEFAULT_SHADER_DIR", root):
                path.write_text("// double fp32x_limb_add\nfloat value;\n", encoding="utf-8")
                issues, _ = lint.lint_one_file(path, False, False, False, False)
                self.assertFalse(any("FP64" in issue.message for issue in issues))
                path.write_text("double value;\nfp32x_limb_add();\n", encoding="utf-8")
                issues, _ = lint.lint_one_file(path, False, False, False, False)
                messages = [issue.message for issue in issues]
                self.assertIn("Production shader source contains a native FP64 type", messages)
                self.assertIn("Production shader source contains identifiable FP64 emulation", messages)

    def check_pseudo64_registrations(self, files, catalog):
        """Check a synthetic source tree against an in-memory catalog."""
        with tempfile.TemporaryDirectory() as directory:
            workspace = Path(directory)
            shader_root = workspace / "shaders"
            for relative_path, source in files.items():
                path = shader_root / relative_path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8")

            registration_path = workspace / "config" / "pseudo64-registrations.json"
            registration_path.parent.mkdir(parents=True)
            if isinstance(catalog, str):
                registration_path.write_text(catalog, encoding="utf-8")
            else:
                registration_path.write_text(json.dumps(catalog), encoding="utf-8")

            issues = []
            lint.check_pseudo64_registrations(shader_root, registration_path, issues)
            return issues

    @staticmethod
    def registration(reason="FP32 changes this computation.", scope="Raster position."):
        """Return valid metadata with optional fields omitted."""
        return {"reason": reason, "scope": scope}

    def test_pseudo64_registration_accepts_direct_slang_and_include_consumers(self):
        """A direct P64 use in either production shader source needs metadata."""
        files = {
            "display.slang": "P64Real value;\n",
            "include/raster.inc": "value = p64_width_from_f32(width);\n",
        }
        catalog = {
            "version": 1,
            "files": {
                "display.slang": self.registration(),
                "include/raster.inc": self.registration(scope="Raster boundary."),
            },
        }
        self.assertEqual(self.check_pseudo64_registrations(files, catalog), [])

    def test_pseudo64_registration_does_not_propagate_through_includes(self):
        """Only the file with direct P64 use registers, not its includer."""
        files = {
            "display.slang": '#include "include/raster.inc"\n',
            "include/raster.inc": "value = p64_raster_position(input);\n",
        }
        catalog = {
            "version": 1,
            "files": {"include/raster.inc": self.registration()},
        }
        self.assertEqual(self.check_pseudo64_registrations(files, catalog), [])

    def test_pseudo64_registration_requires_direct_usage_and_ignores_comments(self):
        """A missing direct-use record is reported, but commented names do not count."""
        files = {
            "include/consumer.inc": (
                "// p64_comment_only()\n"
                "/* P64Width ignored; */\n"
                "P64Width width;\n"
            ),
        }
        issues = self.check_pseudo64_registrations(files, {"version": 1, "files": {}})
        self.assertTrue(any("missing registration" in issue.message for issue in issues))

    def test_pseudo64_registration_validates_required_and_optional_metadata(self):
        """Reason and scope are required; present optional fields must be strings."""
        files = {"include/consumer.inc": "p64_width_from_f32(width);\n"}
        catalog = {
            "version": 1,
            "files": {
                "include/consumer.inc": {
                    "reason": " ",
                    "scope": "Raster position.",
                    "error": 1,
                    "reference": "doc/numerical-analysis.md",
                }
            },
        }
        issues = self.check_pseudo64_registrations(files, catalog)
        self.assertTrue(any("reason" in issue.message for issue in issues))
        self.assertTrue(any("error" in issue.message for issue in issues))

    def test_pseudo64_registration_rejects_stale_and_nonproduction_paths(self):
        """Records must point to current direct consumers inside the shader tree."""
        files = {"include/current.inc": "float value;\n"}
        catalog = {
            "version": 1,
            "files": {
                "include/current.inc": self.registration(),
                "../tests/test_shader.inc": self.registration(),
            },
        }
        issues = self.check_pseudo64_registrations(files, catalog)
        self.assertTrue(any("stale p64 registration" in issue.message.lower() for issue in issues))
        self.assertTrue(any("outside production shader sources" in issue.message for issue in issues))

    def test_pseudo64_registration_exempts_implementation_tests_and_tools(self):
        """P64 implementation modules and files outside shaders need no records."""
        files = {
            "include/p64-real.inc": "P64Real p64_real_add(P64Real a, P64Real b);\n",
            "include/timing-storage-data.inc": "#ifndef TIMING_STORAGE_DATA_INC\n#endif\n",
            "include/p64-phase-fast.inc": "P64Real p64_phase_fast(P64Real value);\n",
            "include/ordinary.inc": "float value;\n",
            "../tests/fixture.inc": "p64_test_reference(value);\n",
            "../tools/probe.inc": "P64Real temporary;\n",
        }
        issues = self.check_pseudo64_registrations(files, {"version": 1, "files": {}})
        self.assertEqual(issues, [])

    def test_timing_storage_data_is_not_exempt_from_pseudo64_registration(self):
        """Production timing data must register any direct P64 use."""
        files = {"include/timing-storage-data.inc": "P64Real value;\n"}
        issues = self.check_pseudo64_registrations(files, {"version": 1, "files": {}})
        self.assertTrue(any("missing" in issue.message.lower() for issue in issues))

    def test_pseudo64_registration_reports_malformed_json(self):
        """An unreadable registration catalog is a lint error."""
        files = {}
        issues = self.check_pseudo64_registrations(files, "{")
        self.assertTrue(any("invalid json" in issue.message.lower() for issue in issues))

    def test_pseudo64_registration_reports_missing_catalog(self):
        """A missing catalog is not treated as an empty successful catalog."""
        with tempfile.TemporaryDirectory() as directory:
            shader_root = Path(directory) / "shaders"
            shader_root.mkdir()
            issues = []
            lint.check_pseudo64_registrations(
                shader_root,
                Path(directory) / "missing.json",
                issues,
            )
        self.assertTrue(any("Cannot read P64 registration catalog" in issue.message for issue in issues))

    def test_strip_comments_preserves_line_boundaries(self):
        """Multiline and single-line comments do not hide adjacent source."""
        self.assertEqual(
            lint.strip_comments_lines(["a /* first", "second */ b // trailing", "c"]),
            ["a ", " b ", "c"],
        )

    def test_std430_vector_matrix_and_conditional_layout(self):
        """Block layout respects vec3 padding and conditional members."""
        self.assertEqual(lint.std430_type_layout("vec3"), (16, 12))
        self.assertEqual(lint.member_layout("vec3", 2), (16, 32))
        self.assertEqual(lint.std430_type_layout("mat3"), (16, 48))
        self.assertIsNone(lint.std430_type_layout("unknown"))
        members = [
            lint.BlockMember(1, "float", "a", 1, False, False),
            lint.BlockMember(2, "vec3", "b", 1, False, False),
            lint.BlockMember(3, "float", "c", 1, True, False),
        ]
        self.assertEqual(lint.block_size_bytes(members, False), 32)
        self.assertEqual(lint.block_size_bytes(members, True), 32)
        members.append(lint.BlockMember(4, "vec4", "d", 1, True, False))
        self.assertEqual(lint.block_size_bytes(members, True), 48)

    def test_stage_flow_enforces_order_and_rejects_stages_in_includes(self):
        """Only ordered vertex/fragment stages are allowed in shader files."""
        path = Path("example.slang")
        issues = []
        lint.check_shader_stage_flow(path, [
            "#pragma stage fragment", "void main() {}", "#pragma stage vertex", "void main() {}",
        ], issues)
        self.assertTrue(any("vertex shader section must appear before" in issue.message for issue in issues))
        issues = []
        lint.check_shader_stage_flow(Path("example.inc"), [
            "// #pragma stage vertex", "#pragma stage fragment", "void main() {}",
        ], issues)
        self.assertEqual(len(issues), 2)
        self.assertTrue(any("stage declaration" in issue.message for issue in issues))
        self.assertTrue(any("main declaration" in issue.message for issue in issues))

    def test_shader_coordinate_convention(self):
        """Require stage coordinate declarations and data flow; ignore comments and substrings."""
        source = (
            "#version 450\n"
            "// gl_FragCoord in a comment is ignored\n"
            "/* gl_FragCoord\n"
            "   is ignored across lines */\n"
            "#pragma stage vertex\n"
            "layout(location = 1) in vec2 TexCoord;\n"
            "layout(location = 0) out vec2 vTexCoord;\n"
            "void main() {\n"
            "    gl_Position = vec4(0.0);\n"
            "    vTexCoord = TexCoord;\n"
            "}\n"
            "#pragma stage fragment\n"
            "layout(location = 0) in vec2 vTexCoord;\n"
            "layout(location = 0) out vec4 FragColor;\n"
            "void main() {\n"
            "    float my_gl_FragCoord = 0.0;\n"
            "    float gl_FragCoordCache = 0.0;\n"
            "    FragColor = vec4(vTexCoord, 0.0, 1.0);\n"
            "}\n"
        )
        prefix = "Shader coordinate convention violation:"

        def convention_messages(shader_source):
            """Run the regular linter and return only coordinate diagnostics."""
            with tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "coordinates.slang"
                path.write_text(shader_source, encoding="utf-8")
                issues, _ = lint.lint_one_file(path, False, True, False, False)
            return [issue.message for issue in issues if issue.message.startswith(prefix)]

        self.assertEqual(convention_messages(source), [])

        invalid_cases = (
            (
                "missing vertex TexCoord input",
                source.replace("layout(location = 1) in vec2 TexCoord;\n", ""),
                "vertex stage must declare 'TexCoord' as a vec2 input",
            ),
            (
                "missing vertex varying output",
                source.replace("layout(location = 0) out vec2 vTexCoord;\n", ""),
                "vertex stage must declare 'vTexCoord' as a vec2 output",
            ),
            (
                "missing fragment varying input",
                source.replace(
                    "layout(location = 0) in vec2 vTexCoord;\n",
                    "",
                ),
                "fragment stage must declare 'vTexCoord' as a vec2 input",
            ),
            (
                "wrong-stage TexCoord declaration",
                source.replace("in vec2 TexCoord;", "out vec2 TexCoord;"),
                "vertex stage must declare 'TexCoord' as a vec2 input",
            ),
            (
                "wrong-stage vertex varying declaration",
                source.replace(
                    "layout(location = 0) out vec2 vTexCoord;",
                    "layout(location = 0) in vec2 vTexCoord;",
                ),
                "vertex stage must declare 'vTexCoord' as a vec2 output",
            ),
            (
                "wrong-stage fragment varying declaration",
                source.replace(
                    "layout(location = 0) in vec2 vTexCoord;",
                    "layout(location = 0) out vec2 vTexCoord;",
                ),
                "fragment stage must declare 'vTexCoord' as a vec2 input",
            ),
            (
                "missing vertex assignment",
                source.replace("vTexCoord = TexCoord;", "vTexCoord = vec2(0.0);"),
                "vertex stage must assign 'vTexCoord' from 'TexCoord'",
            ),
            (
                "unused fragment varying",
                source.replace("vec4(vTexCoord, 0.0, 1.0)", "vec4(0.0)"),
                "fragment stage must consume 'vTexCoord'",
            ),
            (
                "gl_FragCoord in executable code",
                source.replace(
                    "vec4(vTexCoord, 0.0, 1.0)",
                    "vec4(vTexCoord, gl_FragCoord.x, 1.0)",
                ),
                "gl_FragCoord is prohibited",
            ),
        )
        for name, invalid_source, expected in invalid_cases:
            with self.subTest(name=name):
                self.assertTrue(
                    any(expected in message for message in convention_messages(invalid_source))
                )

    def test_shader_wrappers_follow_includes_and_reject_duplicate_stages(self):
        """Included stages count toward a wrapper's effective shader flow."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shared = root / "shared.slang"
            shared.write_text(
                "#pragma stage vertex\nvoid main() {}\n#pragma stage fragment\nvoid main() {}\n",
                encoding="utf-8",
            )
            wrapper = root / "wrapper.slang"
            source = ['#include "shared.slang"']
            issues = []
            lint.check_shader_stage_flow(wrapper, source, issues)
            self.assertEqual(issues, [])
            lint.check_shader_stage_flow(wrapper, source + ["#pragma stage fragment"], issues)
            self.assertTrue(any("found 2" in issue.message for issue in issues))

    def test_push_constants_enforce_128_byte_worst_case(self):
        """Conditional push-block members count toward the maximum size."""
        source = [
            "layout(push_constant) uniform Push {",
            "    vec4 values[8];",
            "#if OPTION_DEBUG",
            "    vec4 extra;",
            "#endif",
            "} params;",
        ]
        issues = []
        lint.check_block_order_and_push_budget(Path("example.slang"), source, issues, False)
        self.assertTrue(any("128-byte limit" in issue.message and "max=144B" in issue.message for issue in issues))
        source.pop(3)
        issues = []
        lint.check_block_order_and_push_budget(Path("example.slang"), source, issues, False)
        self.assertFalse(any("128-byte limit" in issue.message for issue in issues))

    def test_preprocessor_and_control_flow_style(self):
        """Conditional directives and misplaced control braces are diagnosed."""
        source = ["#if 1", '#include "x.inc"', "#pragma stage vertex", "#endif", "if (x)", "{", "}"]
        issues = []
        lint.check_unconditional_preprocessor_directives(Path("example.slang"), source, issues)
        lint.check_control_kr_braces(Path("example.slang"), source, issues)
        self.assertTrue(any("Conditional #include" in issue.message for issue in issues))
        self.assertTrue(any("Conditional #pragma" in issue.message for issue in issues))
        self.assertTrue(any("move '{' onto the same line" in issue.message for issue in issues))

    def test_nested_shader_can_load_options_before_shared_include(self):
        """A nested pass can load the package options before a shared check."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shader = root / "shaders" / "tools" / "example.slang"
            shader.parent.mkdir(parents=True)
            (shader.parent.parent / "shared.inc").write_text(
                "#ifndef OPTION_UBO_NONCOMPATIBLE\n#endif\n", encoding="utf-8",
            )
            source = [
                '#pragma include_optional "../../config/options.cfg"',
                '#include "../shared.inc"',
            ]
            issues = []
            lint.check_transitive_options_order(shader, source, issues)
            self.assertEqual(issues, [])

            lint.check_transitive_options_order(shader, source[::-1], issues)
            self.assertEqual(len(issues), 1)
            self.assertIn("before the optional options include", issues[0].message)

    def test_transitive_includes_detect_missing_files_and_cycles(self):
        """Strict include checking reports missing files and recursive cycles."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            shader = root / "example.slang"
            included = root / "shared.inc"
            included.write_text('#include "example.slang"\n', encoding="utf-8")
            shader.write_text('#include "shared.inc"\n', encoding="utf-8")
            issues = []
            lint.check_transitive_options_order(shader, shader.read_text().splitlines(), issues)
            self.assertTrue(any("include cycle" in issue.message for issue in issues))
            issues = []
            lint.check_transitive_options_order(shader, ['#include "missing.inc"'], issues)
            self.assertTrue(any("include not found" in issue.message for issue in issues))

    def test_format_fixes_and_dry_run(self):
        """Dry-run previews changes while fix mode writes normalized source."""
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "example.inc"
            original = "\tfloat x;  \n\n\n\nfloat y;"
            path.write_text(original, encoding="utf-8")
            issues, changed = lint.lint_one_file(path, False, False, False, False)
            self.assertFalse(changed)
            self.assertTrue(any("Tab character" in issue.message for issue in issues))
            self.assertTrue(any("Missing trailing newline" in issue.message for issue in issues))
            _, changed = lint.lint_one_file(path, True, False, False, True)
            self.assertTrue(changed)
            self.assertEqual(path.read_text(encoding="utf-8"), original)
            _, changed = lint.lint_one_file(path, True, False, False, False)
            self.assertTrue(changed)
            self.assertEqual(path.read_text(encoding="utf-8"), "    float x;\n\n\nfloat y;\n")

    def test_shader_file_discovery_filters_extensions(self):
        """Only shader and include files are discovered recursively."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ("a.slang", "b.inc", "c.txt"):
                (root / name).touch()
            self.assertEqual([path.name for path in lint.iter_shader_files(root)], ["a.slang", "b.inc"])


if __name__ == "__main__":
    unittest.main()
