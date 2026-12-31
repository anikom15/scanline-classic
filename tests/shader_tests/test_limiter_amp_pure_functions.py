"""GPU checks for the pure Y/C limiter and YBR amplifier helpers.

The helpers are spliced unchanged from limiter-yc.slang and display-yc-sharpen-amp.slang.
Each expected value is derived by hand in a comment or from the documented formula, and
none is read back from the shader.
"""

import math
import os
import struct
import unittest
from pathlib import Path

from harness import presentation_filter
from harness import reference_math
from harness import vulkan_compute

# Texels in one runner row; record index is row * COLUMNS + column.
COLUMNS = 11
# Words per harness record: the operation code and 15 arguments.
RECORD_WORDS = 16
# Absolute tolerance for comparing shader output with expected values.
TOLERANCE = 1e-5
# Operation code: limit_yc from limiter-yc.slang.
LIMIT_YC = 8
# Operation code: apply_display_yc_amp from display-yc-sharpen-amp.slang.
AMPLIFY = 9


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanLimiterAmpPureFunctionTests(unittest.TestCase):
    """Check the limiter and amplifier helpers against derived values."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, producer and pure limiter and amplifier harness once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.reader = presentation_filter.compile_limiter_amp_pure_functions()

    def _evaluate(self, records):
        """Evaluate records through the harness and return one vec4 per record.

        Parameters:
          - `records`: sequences of (operation, argument, ...) floats, at most 15 arguments

        Returns: list of (x, y, z, w) tuples, one for each input record
        """
        rows = -(-len(records) // COLUMNS)
        padded = list(records) + [(0.0,)] * (rows * COLUMNS - len(records))
        words = []
        for record in padded:
            if len(record) > RECORD_WORDS:
                raise ValueError("record exceeds the harness word count")
            values = list(record) + [0.0] * (RECORD_WORDS - len(record))
            words.extend(reference_math.float_word(value) for value in values)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, self.reader, struct.pack(f"<{len(words)}I", *words),
            rows=rows, buffer_words=len(words), source_size=(COLUMNS, 1))
        return list(struct.iter_unpack("<4f", output))[:len(records)]

    def _assert_close(self, got, want, label):
        """Compare each listed channel with the absolute tolerance.

        Parameters:
          - `got`: output channels from the shader
          - `want`: expected channels
          - `label`: description included in failure messages

        Returns: none; fails the test on the first mismatching channel
        """
        for index, (actual, expected) in enumerate(zip(got, want)):
            self.assertTrue(math.isclose(actual, expected, rel_tol=0.0, abs_tol=TOLERANCE),
                            (label, index, got, want))

    def test_limit_yc_hard_knee(self):
        """Hard knee: negative luma clips at half the compression point; chroma is symmetric."""
        # yc, compression (1.0, 0.33), peak (1.1, 0.40), hard -> expected yc
        cases = (
            ((-0.80, 0.50), (-0.50, 0.33)),
            ((-0.80, -0.20), (-0.50, -0.20)),
            ((0.0, -0.50), (0.0, -0.33)),
            ((0.60, 0.50), (0.60, 0.33)),
            ((1.30, -0.50), (1.0, -0.33)),
        )
        out = self._evaluate([(LIMIT_YC, y, c, 1.0, 0.33, 1.1, 0.40, 1.0)
                              for (y, c), _ in cases])
        for ((y, c), want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("hard", y, c))

    def test_limit_yc_soft_knee(self):
        """Soft knee: values past the compression point approach the half-range asymptote."""
        # yc, compression (1.0, 0.33), peak (1.1, 0.40), soft -> expected yc
        cases = (
            ((0.90, 0.47), (0.90, 0.3974819)),
            ((-0.60, 0.20), (-0.5482014, 0.20)),
            ((1.20, -0.47), (1.0964028, -0.3974819)),
            ((-0.50, -0.20), (-0.50, -0.20)),
        )
        out = self._evaluate([(LIMIT_YC, y, c, 1.0, 0.33, 1.1, 0.40, 0.0)
                              for (y, c), _ in cases])
        for ((y, c), want), texel in zip(cases, out):
            self._assert_close(texel[:2], want, ("soft", y, c))

    def test_amplifier_applies_drive_and_bias_per_component(self):
        """Output is gain * (input + bias * 0.01) per component; alpha is unchanged."""
        records = [
            # ybr (Y, B-Y, R-Y, A), gain (Y, B-Y, R-Y), bias (Y, B-Y, R-Y)
            (AMPLIFY, 0.5, 0.2, -0.3, 0.75, 1.0, 1.0, 1.0, 0.0, 0.0, 0.0),
            (AMPLIFY, 0.5, 0.2, -0.3, 0.75, 2.0, 0.5, 3.0, 10.0, -20.0, 5.0),
        ]
        # Y: 2 * (0.5 + 0.1) = 1.2; B-Y: 0.5 * (0.2 - 0.2) = 0; R-Y: 3 * (-0.3 + 0.05) = -0.75
        expected = ((0.5, 0.2, -0.3, 0.75), (1.2, 0.0, -0.75, 0.75))
        out = self._evaluate(records)
        for index, want in enumerate(expected):
            self._assert_close(out[index], want, ("amplifier", index))


if __name__ == "__main__":
    unittest.main()
