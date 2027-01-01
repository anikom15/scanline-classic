"""Check the beam fragment stage on the GPU: invalid-setup diagnostics and the bloom integral.

The stage runs the production crt-beam fragment body through the fragment runner. The bloom
test uses a horizontal ramp source. For a ramp, each mip level's sampled value at a coordinate u
is u clamped to the outermost texel centers, so the integrated bloom has a closed form that the
test evaluates independently of the shader.
"""

import math
import os
import struct
import sys
import unittest
from pathlib import Path

# The characterization helpers live with the experiments; they are reused, not copied.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments" / "harness"))
import beam_characterization as bc  # noqa: E402
from harness import timing_texture  # noqa: E402
from harness import vulkan_compute  # noqa: E402

# The display beam resolve scales the user bloom control by this factor before the integral.
RESOLVE_BLOOM_SCALE = 0.07
TARGET_NITS = 100.0
# Width of the ramp picture and the level count of its complete mip chain.
RAMP_WIDTH = 1024
LEVEL_COUNT = 11
# Output sample count across the raster and rows used for the stage renders.
COLUMNS = bc.OUTPUT_COLUMNS
STAGE_ROWS = 4
TOLERANCE = 5e-3

# A neutral set: no deflection, magnetic or service correction, full size and centred position.
NEUTRAL = {"name": "neutral", "deflection": 0.0, "magnetic": 0.0, "size": 50.0,
           "underscan_toggle": 0.0, "trapezoid": 0.0, "s_vertical": 0.0, "aspect": 0.0}


def clamp(value, low, high):
    """Clamp a value to an interval."""
    return min(max(value, low), high)


def ramp_level_value(u, level):
    """Return the mip level's value at u: texel centers of a linear ramp, clamped at the ends."""
    width = max(RAMP_WIDTH >> level, 1)
    return clamp(u, 0.5 / width, 1.0 - 0.5 / width)


def expected_bloom(frame_x, bloom, texels, line_scale):
    """Return the ramp colour the stage should output at one frame coordinate, with bloom applied.

    The bloom integral samples each level at the unbloomed source coordinate. The output then
    scales the frame coordinate about the centre by the integral and samples the ramp there.
    """
    center_x = texels[2][0]
    scale_x = min(texels[0][2], float(RAMP_WIDTH)) / RAMP_WIDTH
    source_x = (frame_x + center_x) * scale_x
    integrated = 0.0
    if bloom != 0.0:
        for level in range(LEVEL_COUNT):
            mean = ramp_level_value(source_x, level)
            # Mean colour is grey, so the dot product over the three channels is the mean itself.
            field = mean * line_scale
            drive = field / TARGET_NITS
            integrated += bloom * drive / 2.0 ** (LEVEL_COUNT - (level + 1))
    bloomed_frame_x = ((2.0 * frame_x - 1.0) / (1.0 + integrated)) * 0.5 + 0.5
    return clamp((bloomed_frame_x + center_x) * scale_x, 0.0, 1.0 - 1e-6)


def column_frame_x(column, reference_x):
    """Return the frame coordinate of an output column under the neutral mapping."""
    uv = (column + 0.5) / COLUMNS
    return 0.5 * ((2.0 * uv - 1.0) / reference_x + 1.0)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanBeamStageTests(unittest.TestCase):
    """Render the beam stage and check its output against the invalid-setup and bloom oracles."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared vertex, setup producer, setup send and picture shaders once."""
        cls.cache = {
            "vertex": vulkan_compute.compile_shader(
                vulkan_compute.Path("integration") / "timing-texture.vert", []),
            "producer": timing_texture.compile_producer(),
            "send": bc.compile_setup_send(),
        }
        cls.ramp = vulkan_compute.compile_shader(
            vulkan_compute.Path("integration") / "beam-bloom-ramp-source.frag", [])
        cls.alternating = vulkan_compute.compile_shader(
            vulkan_compute.Path("integration") / "beam-alternating-alpha-source.frag", [])
        cls.bypass = vulkan_compute.compile_shader(
            vulkan_compute.Path("integration") / "beam-bypass-source.frag", [])
        cls.readers = {}

    def reader(self, mip, debug):
        """Return the beam fragment for the stage row count, with or without mips and debug."""
        key = (mip, debug)
        if key not in self.readers:
            self.readers[key] = bc.compile_beam_reader(STAGE_ROWS, mip, debug=debug)
        return self.readers[key]

    def render(self, preset, bloom, texels, mip, picture=None, debug=False, extra=None):
        """Render a picture (the ramp by default) through the beam stage; return RGBA rows.

        extra holds push values that override the preset, such as the debug members.
        """
        values = bc.beam_word_values(preset)
        values["BEAM_BLOOM"] = bloom
        values.update(extra or {})
        buffer_words = max(bc.BEAM_BUFFER_WORDS, STAGE_ROWS * COLUMNS * 4)
        words = [0] * buffer_words
        layout = bc.beam_push_layout(bc.extract_fragment_body("shaders/crt-beam.slang")[0])
        for kind, member, word in layout:
            value = values.get(member, 0.0)
            if kind == "vec4":
                for index, component in enumerate(value):
                    words[word + index] = bc.float_bits(component)
            else:
                words[word] = bc.float_bits(value)
        if texels is not None:
            for index, texel in enumerate(texels):
                for channel, component in enumerate(texel):
                    words[bc.SETUP_WORDS + index * 4 + channel] = bc.float_bits(component)
        overrides = {"SCANLINE_VULKAN_LINEAR": "1",
                     "SCANLINE_VULKAN_SETUP_WORDS": str(bc.SETUP_WORDS)}
        if mip:
            overrides["SCANLINE_VULKAN_FULL_MIPS"] = "1"
        output = bc.run_runner(self.cache["vertex"], picture or self.ramp,
                               self.reader(mip, debug),
                               struct.pack(f"<{len(words)}I", *words),
                               STAGE_ROWS, buffer_words, bc.SOURCE_SIZE, overrides)
        values_out = [tuple(value) for value in struct.iter_unpack("<4f", output)]
        return [values_out[row * COLUMNS:(row + 1) * COLUMNS] for row in range(STAGE_ROWS)]

    def setup_texels(self, aspect):
        """Return the three setup texels the production send writes for progressive timing."""
        return bc.run_setup_send(bc.TIMINGS["progressive"], aspect, self.cache)

    def test_invalid_setup_gives_diagnostic(self):
        """With no valid setup, every pixel is the diagnostic colour, carrying the source alpha."""
        rows = self.render(NEUTRAL, 0.7, None, mip=False)
        for row in rows:
            for pixel in row:
                self.assertAlmostEqual(pixel[0], 0.299 * TARGET_NITS, places=3)
                self.assertAlmostEqual(pixel[1], 0.0, places=5)
                self.assertAlmostEqual(pixel[2], 0.114 * TARGET_NITS, places=3)
                self.assertAlmostEqual(pixel[3], 0.5, places=5)

    def test_invalid_setup_alpha_is_level_zero(self):
        """The diagnostic alpha is the level-zero bilinear sample, not a mip-averaged one."""
        rows = self.render(NEUTRAL, 0.7, None, mip=True, picture=self.alternating)
        for column, pixel in enumerate(rows[0]):
            with self.subTest(column=column):
                # Bilinear weights between texel centres (j + 0.5) of the alternating alpha.
                position = (column + 0.5) / COLUMNS * RAMP_WIDTH - 0.5
                first = math.floor(position)
                fraction = position - first
                expected = ((1.0 - fraction) * (first % 2)
                            + fraction * ((first + 1) % 2))
                self.assertAlmostEqual(pixel[3], expected, delta=1e-2)

    def test_bloom_zero_samples_ramp_directly(self):
        """With bloom off, the output is the ramp at the unbloomed frame coordinate."""
        texels = self.setup_texels(NEUTRAL["aspect"])
        rows = self.render(NEUTRAL, 0.0, texels, mip=True)
        reference_x = texels[1][0]
        line_scale = bc.SOURCE_SIZE[1] / bc.TIMINGS["progressive"][1]
        for column, pixel in enumerate(rows[0]):
            with self.subTest(column=column):
                expected = expected_bloom(column_frame_x(column, reference_x), 0.0, texels,
                                          line_scale)
                self.assertAlmostEqual(pixel[0], expected, delta=TOLERANCE)
                self.assertAlmostEqual(pixel[1], expected, delta=TOLERANCE)
                self.assertAlmostEqual(pixel[3], 0.5, places=5)

    def test_bloom_on_matches_mip_integral(self):
        """With bloom on, each column samples the ramp where the mip-chain integral moves it."""
        texels = self.setup_texels(NEUTRAL["aspect"])
        # A production bloom value moves this dim ramp by about 5e-4, below the shift check, so
        # the test uses a large control value. The oracle is the same at any value.
        bloom = 100.0
        rows = self.render(NEUTRAL, bloom, texels, mip=True)
        reference_x = texels[1][0]
        line_scale = bc.SOURCE_SIZE[1] / bc.TIMINGS["progressive"][1]
        off = self.render(NEUTRAL, 0.0, texels, mip=True)
        largest_shift = 0.0
        for column, pixel in enumerate(rows[0]):
            with self.subTest(column=column):
                expected = expected_bloom(column_frame_x(column, reference_x),
                                          bloom * RESOLVE_BLOOM_SCALE, texels, line_scale)
                self.assertAlmostEqual(pixel[0], expected, delta=TOLERANCE)
                largest_shift = max(largest_shift, abs(pixel[0] - off[0][column][0]))
        # The integral must move the samples by a visible amount, or the check proves nothing.
        self.assertGreater(largest_shift, 0.01)


    def assert_bypass_copy(self, rows):
        """Check that every pixel reports the source texel under its own coordinate."""
        for row_index, row in enumerate(rows):
            for column, pixel in enumerate(row):
                with self.subTest(row=row_index, column=column):
                    # The texel is floor of the output coordinate times the source size. A position
                    # that falls on a texel boundary may land on either side within float error.
                    x = (column + 0.5) / COLUMNS * RAMP_WIDTH
                    y = (row_index + 0.5) / STAGE_ROWS * bc.SOURCE_SIZE[1]
                    self.assertIn(round(pixel[0]), {math.floor(x - 1e-3), math.floor(x + 1e-3)})
                    self.assertIn(round(pixel[1]), {math.floor(y - 1e-3), math.floor(y + 1e-3)})
                    self.assertAlmostEqual(pixel[2], 0.25, places=5)
                    self.assertAlmostEqual(pixel[3], 0.5, places=5)

    def test_bypass_copies_source_texels(self):
        """With bypass on and no valid setup, every pixel copies its source texel exactly."""
        rows = self.render(NEUTRAL, 0.7, None, mip=False, picture=self.bypass, debug=True,
                           extra={"BEAM_BYPASS": 1.0})
        self.assert_bypass_copy(rows)

    def test_bypass_ignores_setup(self):
        """A valid setup does not change the bypass output."""
        texels = self.setup_texels(NEUTRAL["aspect"])
        rows = self.render(NEUTRAL, 0.7, texels, mip=True, picture=self.bypass, debug=True,
                           extra={"BEAM_BYPASS": 1.0})
        self.assert_bypass_copy(rows)

    def test_bypass_identical_across_filters(self):
        """The filter type has no effect on the bypass output."""
        for filter_type in (0.0, 1.0, 2.0):
            with self.subTest(filter_type=filter_type):
                rows = self.render(NEUTRAL, 0.7, None, mip=False, picture=self.bypass,
                                   debug=True, extra={"BEAM_BYPASS": 1.0,
                                                      "BEAM_FILTER_TYPE": filter_type})
                self.assert_bypass_copy(rows)

    def test_bypass_off_keeps_diagnostic(self):
        """With bypass off, a debug build still gives the diagnostic colour for invalid setup."""
        rows = self.render(NEUTRAL, 0.7, None, mip=False, debug=True,
                           extra={"BEAM_BYPASS": 0.0})
        for row in rows:
            for pixel in row:
                self.assertAlmostEqual(pixel[0], 0.299 * TARGET_NITS, places=3)
                self.assertAlmostEqual(pixel[2], 0.114 * TARGET_NITS, places=3)
                self.assertAlmostEqual(pixel[3], 0.5, places=5)


if __name__ == "__main__":
    unittest.main()
