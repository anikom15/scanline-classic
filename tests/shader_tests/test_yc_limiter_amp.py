"""GPU checks for the Y/C limiter and the YBR amplifier stages."""

import math
import os
import struct
import unittest
from pathlib import Path

from harness import presentation_filter
from harness import vulkan_compute

# Texels in one runner row, matching the 11-texel timing layout.
TEXELS = 11
# First parameter word; words before it hold the 44 source-texel words.
PARAMETER_WORD = 44
# Absolute tolerance for comparing shader output with expected values.
ABS_TOLERANCE = 1e-5
# Filler texel past the used rows; its expected limiter output is (0, 0, 0, 1).
UNUSED_LIMITER_TEXEL = (0.0, 0.0, 0.7, 0.3)
# Hard-knee limiter parameters: type, Y and C compression, Y and C maximum (IRE), bypass.
LIMITER_HARD = (1.0, 100.0, 33.0, 110.0, 40.0, 0.0)
# Soft-knee limiter parameters, in the same order as LIMITER_HARD.
LIMITER_SOFT = (0.0, 100.0, 33.0, 110.0, 40.0, 0.0)
# Amplifier input texel: Y, B-Y, R-Y and alpha.
AMP_INPUT = (0.5, 0.2, -0.3, 0.75)

# Hard-knee rows: (input Y, input C) -> expected (Y, C). Expected alpha is 1.
HARD_CASES = (
    ((-0.80, 0.50), (-0.50, 0.33)),
    ((-0.80, -0.20), (-0.50, -0.20)),
    ((-0.50, 0.20), (-0.50, 0.20)),
    ((-0.40, -0.20), (-0.40, -0.20)),
    ((0.0, -0.50), (0.0, -0.33)),
    ((0.60, 0.50), (0.60, 0.33)),
    ((1.30, -0.50), (1.0, -0.33)),
    ((1.30, 0.20), (1.0, 0.20)),
)
# Soft-knee rows: (input Y, input C) -> expected (Y, C). Expected alpha is 1.
SOFT_CASES = (
    ((-2.0, 0.47), (-0.55, 0.3974819)),
    ((-2.0, -0.20), (-0.55, -0.20)),
    ((-0.60, 0.20), (-0.5482014, 0.20)),
    ((-0.50, -0.20), (-0.50, -0.20)),
    ((-0.40, -0.47), (-0.40, -0.3974819)),
    ((0.90, 0.47), (0.90, 0.3974819)),
    ((1.20, -0.47), (1.0964028, -0.3974819)),
    ((1.20, 0.20), (1.0964028, 0.20)),
)

# Amplifier rows: (name, controls that differ from zero, expected YBR-alpha output).
AMP_CASES = (
    ("none", {}, (0.5, 0.2, -0.3, 0.75)),
    ("DISPLAY_GAIN_Y", {"DISPLAY_GAIN_Y": 6.0206}, (1.0, 0.2, -0.3, 0.75)),
    ("DISPLAY_GAIN_BY", {"DISPLAY_GAIN_BY": 6.0206}, (0.5, 0.4, -0.3, 0.75)),
    ("DISPLAY_GAIN_RY", {"DISPLAY_GAIN_RY": 6.0206}, (0.5, 0.2, -0.6, 0.75)),
    ("DISPLAY_BIAS_Y", {"DISPLAY_BIAS_Y": 10.0}, (0.6, 0.2, -0.3, 0.75)),
    ("DISPLAY_BIAS_BY", {"DISPLAY_BIAS_BY": 10.0}, (0.5, 0.3, -0.3, 0.75)),
    ("DISPLAY_BIAS_RY", {"DISPLAY_BIAS_RY": 10.0}, (0.5, 0.2, -0.2, 0.75)),
    ("all components", {
        "DISPLAY_GAIN_Y": 6.0206, "DISPLAY_GAIN_BY": -6.0206, "DISPLAY_GAIN_RY": 3.5218,
        "DISPLAY_BIAS_Y": 10.0, "DISPLAY_BIAS_BY": -20.0, "DISPLAY_BIAS_RY": 5.0,
    }, (1.2, 0.0, -0.375, 0.75)),
)
# Drive control names in parameter-word order.
AMP_GAIN_NAMES = ("DISPLAY_GAIN_Y", "DISPLAY_GAIN_BY", "DISPLAY_GAIN_RY")
# Bias control names in parameter-word order, after the drive names.
AMP_BIAS_NAMES = ("DISPLAY_BIAS_Y", "DISPLAY_BIAS_BY", "DISPLAY_BIAS_RY")


def _float_word(value):
    """Return the binary32 bit pattern of a value.

    Parameters:
      - `value`: number to encode

    Returns: unsigned 32-bit integer with the binary32 encoding of `value`
    """
    return struct.unpack("<I", struct.pack("<f", value))[0]


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanYCLimiterAmpTests(unittest.TestCase):
    """Check the production Y/C limiter and YBR amplifier stage by stage."""

    @classmethod
    def setUpClass(cls):
        """Compile the vertex, producer and production stage wrappers once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        cls.writer = vulkan_compute.compile_shader(
            Path("integration") / "clamp-texture-producer.frag", [])
        cls.limiter = presentation_filter.compile_limiter_yc()
        cls.amplifier = presentation_filter.compile_display_yc_amp()

    def _render(self, reader, texels, parameters):
        """Render 11 source texels and the parameter words through one production stage.

        Parameters:
          - `reader`: compiled production stage wrapper
          - `texels`: 11 (x, y, z, w) source texels, stored in the first 44 words
          - `parameters`: float parameter values, stored from word 44 onward

        Returns: list of 11 (x, y, z, w) output texels
        """
        words = []
        for texel in texels:
            words.extend(_float_word(value) for value in texel)
        words.extend([0] * (PARAMETER_WORD - len(words)))
        words.extend(_float_word(value) for value in parameters)
        output, _ = vulkan_compute.execute_fragments(
            self.vertex, self.writer, reader, struct.pack(f"<{len(words)}I", *words),
            rows=1, buffer_words=len(words), source_size=(TEXELS, 1))
        return list(struct.iter_unpack("<4f", output))

    def _assert_channels(self, got, want, label):
        """Compare all four channels with the absolute tolerance.

        Parameters:
          - `got`: output channels from the shader
          - `want`: expected channels
          - `label`: description included in failure messages

        Returns: none; fails the test when any channel differs by more than the tolerance
        """
        for index, (actual, expected) in enumerate(zip(got, want)):
            self.assertTrue(math.isclose(actual, expected, rel_tol=0.0, abs_tol=ABS_TOLERANCE),
                            (label, index, got, want))

    def _run_limiter(self, cases, parameters):
        """Limit one row of (Y, C) inputs per texel and return the output texels.

        Parameters:
          - `cases`: ((Y, C), expected) pairs; only the inputs are used here
          - `parameters`: limiter parameter tuple from LIMITER_HARD or LIMITER_SOFT

        Returns: list of 11 (x, y, z, w) output texels
        """
        texels = [(y, c, 0.7, 0.3) for (y, c), _ in cases]
        texels.extend([UNUSED_LIMITER_TEXEL] * (TEXELS - len(texels)))
        return self._render(self.limiter, texels, parameters)

    def test_limiter_hard_knee(self):
        """Hard limits clip negative luma at half the compression point and keep chroma symmetric."""
        out = self._run_limiter(HARD_CASES, LIMITER_HARD)
        for index, (inputs, expected) in enumerate(HARD_CASES):
            self._assert_channels(out[index], (expected[0], expected[1], 0.0, 1.0),
                                  ("hard", inputs))
        for texel in out[len(HARD_CASES):]:
            self._assert_channels(texel, (0.0, 0.0, 0.0, 1.0), "unused hard texel")

    def test_limiter_soft_knee(self):
        """Soft limits level negative luma off at half the maximum and keep chroma symmetric."""
        out = self._run_limiter(SOFT_CASES, LIMITER_SOFT)
        for index, (inputs, expected) in enumerate(SOFT_CASES):
            self._assert_channels(out[index], (expected[0], expected[1], 0.0, 1.0),
                                  ("soft", inputs))
        for texel in out[len(SOFT_CASES):]:
            self._assert_channels(texel, (0.0, 0.0, 0.0, 1.0), "unused soft texel")

    def test_limiter_compression_above_maximum_is_clamped_to_maximum(self):
        """A compression point above the maximum is limited to the maximum."""
        cases = (((2.0, 0.50), (1.1, 0.33)), ((-2.0, -0.50), (-0.55, -0.33)))
        out = self._run_limiter(cases, (1.0, 120.0, 33.0, 110.0, 40.0, 0.0))
        for index, (inputs, expected) in enumerate(cases):
            self._assert_channels(out[index], (expected[0], expected[1], 0.0, 1.0),
                                  ("compression above maximum", inputs))

    def test_amplifier_controls_reach_their_channels(self):
        """Each drive and bias control changes only its own YBR component."""
        for bypass in (0.0, 1.0):
            for name, overrides, expected in AMP_CASES:
                with self.subTest(case=name, bypass=bypass):
                    parameters = [overrides.get(key, 0.0)
                                  for key in AMP_GAIN_NAMES + AMP_BIAS_NAMES]
                    parameters.extend([bypass, 1.0])
                    texels = [AMP_INPUT] + [(0.0, 0.0, 0.0, 0.0)] * (TEXELS - 1)
                    out = self._render(self.amplifier, texels, parameters)
                    self._assert_channels(out[0], expected, (name, bypass))

    def test_amplifier_unlocked_signal_has_no_chroma(self):
        """With color lock off, B-Y and R-Y are zero while luma keeps its drive and bias."""
        parameters = [6.0206, -6.0206, 3.5218, 10.0, -20.0, 5.0, 0.0, 0.0]
        texels = [AMP_INPUT] + [(0.0, 0.0, 0.0, 0.0)] * (TEXELS - 1)
        out = self._render(self.amplifier, texels, parameters)
        self._assert_channels(out[0], (1.2, 0.0, 0.0, 0.75), "color lock off")


if __name__ == "__main__":
    unittest.main()
