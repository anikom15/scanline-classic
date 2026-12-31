"""CPU checks for the rejection paths of the pure text helpers that build the shader test wrappers.

The spliced source text itself is exercised by the GPU stage tests, so these tests check only
that the helpers refuse bad input.
"""

import unittest

from harness import presentation_filter


class ShaderHarnessStageTests(unittest.TestCase):
    """Check that the source-splicing helpers raise on input they cannot complete."""

    def test_production_function_rejects_a_missing_signature(self):
        """A signature that is not in the shader raises instead of returning a partial function."""
        with self.assertRaises(ValueError):
            presentation_filter._production_function("limiter-yc.slang", "vec2 no_such_function(")

    def test_render_template_rejects_an_unfilled_slot(self):
        """A template with an unfilled marker raises rather than emitting it."""
        with self.assertRaises(ValueError):
            presentation_filter._render_template(
                "limiter-yc-wrapper.frag.in", PRODUCTION_VERTEX_BODY="")


if __name__ == "__main__":
    unittest.main()
