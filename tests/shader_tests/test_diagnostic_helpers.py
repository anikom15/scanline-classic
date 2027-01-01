"""Check that every stage diagnostic decodes to magenta and keeps the metadata alpha."""

import os
import struct
import unittest

from harness import vulkan_compute

# Rec. 601 luma weights and the luma of magenta, stated independently of the shader.
WEIGHTS = (0.299, 0.587, 0.114)
MAGENTA_LUMA = WEIGHTS[0] + WEIGHTS[2]
# Alpha values that carry metadata: composite sync, TTL sync, blanking and make-up gain.
ALPHAS = (-0.4, -1.4, 0.0, 0.53125, 1.0)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanDiagnosticHelperTests(unittest.TestCase):
    """Check the colour each signal domain writes on a failed stage."""

    @classmethod
    def setUpClass(cls):
        """Compile the compute wrapper once and run every helper with every alpha."""
        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "diagnostic.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])
        cases = [(selector, alpha, 0.0, 0.0) for selector in range(5) for alpha in ALPHAS]
        values = [value for case in cases for value in case]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), len(cases))
        cls.results = list(struct.iter_unpack("<4f", output))

    def colors(self, selector):
        """Return the colour of one helper after checking that it kept each alpha.

        Parameters:
          - `selector`: helper number in the compute wrapper

        Returns: (x, y, z) tuple
        """
        rows = self.results[selector * len(ALPHAS):(selector + 1) * len(ALPHAS)]
        for row, alpha in zip(rows, ALPHAS):
            self.assertAlmostEqual(row[3], alpha, places=6)
        return rows[0][:3]

    def assert_close(self, actual, expected):
        """Compare two colours channel by channel."""
        for got, want in zip(actual, expected):
            self.assertAlmostEqual(got, want, places=3)

    def test_rgb_is_magenta(self):
        """The RGB and linear-light diagnostic is magenta."""
        self.assert_close(self.colors(0), (1.0, 0.0, 1.0))

    def test_component_decodes_to_magenta(self):
        """(Y, B-Y, R-Y) converts back to magenta."""
        luma, blue_difference, red_difference = self.colors(1)
        red = luma + red_difference
        blue = luma + blue_difference
        green = (luma - WEIGHTS[0] * red - WEIGHTS[2] * blue) / WEIGHTS[1]
        self.assert_close((red, green, blue), (1.0, 0.0, 1.0))

    def test_composite_carries_magenta_luma_without_chroma(self):
        """A carrier signal holds the luma of magenta and no chroma."""
        self.assert_close(self.colors(2), (MAGENTA_LUMA, 0.0, 0.0))

    def test_rf_amplitude_demodulates_to_magenta_luma(self):
        """The RF amplitude demodulates to the same luma (100% to 10% modulation)."""
        amplitude, quadrature, _ = self.colors(3)
        self.assert_close(((1.0 - amplitude) / 0.9, quadrature, 0.0), (MAGENTA_LUMA, 0.0, 0.0))

    def test_nits_are_magenta_at_the_target_white(self):
        """Luminance per primary is the magenta share of a 100 nit white."""
        self.assert_close(self.colors(4), (100.0 * WEIGHTS[0], 0.0, 100.0 * WEIGHTS[2]))


if __name__ == "__main__":
    unittest.main()
