"""CPU checks for the pure text helpers that build the shader test wrappers."""

import unittest

from harness import presentation_filter


class ShaderHarnessStageTests(unittest.TestCase):
    """Check the pure source-splicing helpers against the real production shaders."""

    def test_production_function_returns_one_complete_definition(self):
        """A function is returned from its signature line through its closing brace."""
        source = presentation_filter._production_function("limiter-yc.slang", "vec2 limit_yc(")
        self.assertTrue(source.startswith("vec2 limit_yc("))
        self.assertTrue(source.endswith("\n}\n"))
        self.assertEqual(source.count("\n}\n"), 1)
        self.assertIn("negative_scale", source)

    def test_production_function_rejects_a_missing_signature(self):
        """A signature that is not in the shader raises instead of returning a partial function."""
        with self.assertRaises(ValueError):
            presentation_filter._production_function("limiter-yc.slang", "vec2 no_such_function(")

    def test_production_stages_removes_position_writes_and_interfaces(self):
        """The vertex body keeps its other statements, and the fragment has no interface lines."""
        vertex_body, fragment = presentation_filter._production_stages("limiter-yc.slang")
        self.assertNotIn("gl_Position", vertex_body)
        self.assertIn("compression = min(compression, peak);", vertex_body)
        self.assertNotIn("void main()", fragment)
        self.assertEqual(fragment.count("void production_main()"), 1)
        self.assertFalse(any(line.lstrip().startswith("layout(") for line in fragment.splitlines()))
        self.assertIn("vec2 limit_yc(", fragment)

    def test_render_template_fills_every_slot(self):
        """Each slot is replaced once and no template marker remains."""
        source = presentation_filter._render_template(
            "limiter-yc-wrapper.frag.in",
            PRODUCTION_VERTEX_BODY="    compression = vec2(0.0);",
            PRODUCTION_FRAGMENT_SOURCE="// fragment",
        )
        self.assertIn("    compression = vec2(0.0);", source)
        self.assertIn("// fragment", source)
        self.assertNotIn("@PRODUCTION_", source)

    def test_render_template_rejects_an_unfilled_slot(self):
        """A template with an unfilled marker raises rather than emitting it."""
        with self.assertRaises(ValueError):
            presentation_filter._render_template(
                "limiter-yc-wrapper.frag.in", PRODUCTION_VERTEX_BODY="")


if __name__ == "__main__":
    unittest.main()
