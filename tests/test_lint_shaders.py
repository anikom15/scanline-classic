"""Tests for shader linting, formatting fixes, and layout calculations."""

from pathlib import Path
import tempfile
import unittest

from scripts import lint_shaders as lint


class ShaderLintTests(unittest.TestCase):
    """Cover shader discovery, parsing, stage rules, and safe fixes."""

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
