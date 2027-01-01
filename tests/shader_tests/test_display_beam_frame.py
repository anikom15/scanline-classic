"""Check the pure display beam frame functions on the GPU."""

import json
import math
import os
import struct
import unittest

from harness import presentation_filter
from harness import timing_texture
from harness import vulkan_compute


def _profile_modes():
    """Return every timing mode in generated mode-index order, starting at one."""
    data = json.loads((vulkan_compute.ROOT / "presetdata" / "timing-profiles.json")
                      .read_text(encoding="utf-8"))
    return [mode for profile in data["profiles"] for mode in profile["modes"]]


def float_bits(value):
    """Return the binary32 encoding of a value as an unsigned word."""
    return struct.unpack("<I", struct.pack("<f", value))[0]


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanDisplayBeamFrameTests(unittest.TestCase):
    """Check pixel aspect derivation and beam frame assembly."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared compute wrapper once."""
        cls.shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "display-beam-frame.comp",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

    def run_cases(self, cases):
        """Dispatch (selector, a, b, c) inputs and return one vec4 per input."""
        values = [float(value) for case in cases for value in case]
        output, _ = vulkan_compute.execute(
            self.shader, struct.pack(f"<{len(values)}f", *values), len(cases))
        return list(struct.iter_unpack("<4f", output))

    def test_clock_pixel_aspect(self):
        """PAR is the reference clock over the dot clock, doubled when interlaced."""
        actual = self.run_cases([(0, 135.0e6 / 22.0, 6.0 * 3579545.0, 4),
                                 (0, 7.375e6, 24167829.0, 4)])
        for observed, expected in zip(actual, (8.0 / 7.0, 7.375e6 * 4 / 24167829.0)):
            self.assertAlmostEqual(observed[0], expected, places=5)
            self.assertAlmostEqual(observed[1], 2.0 * expected, places=5)

    def test_fallback_pixel_aspect(self):
        """The fallback divides display aspect by storage aspect."""
        actual = self.run_cases([(1, 4.0 / 3.0, 320, 240), (1, 4.0 / 3.0, 256, 224)])
        self.assertAlmostEqual(actual[0][0], 1.0, places=6)
        self.assertAlmostEqual(actual[1][0], 7.0 / 6.0, places=6)

    def test_reference_fill_scale(self):
        """The frame fills a 4:3 raster regardless of the tube shape."""
        actual = self.run_cases([(6, 4.0 / 3.0, 0, 0), (6, 16.0 / 9.0, 0, 0), (6, 1.0, 0, 0)])
        for observed, expected in zip(actual, ((1.0, 1.0), (4.0 / 3.0, 1.0), (1.0, 4.0 / 3.0))):
            for value, reference in zip(observed[:2], expected):
                self.assertAlmostEqual(value, reference, places=6)

    def test_reference_clock_by_mode(self):
        """Only modes with real horizontal divisors report a line-standard clock."""
        modes = _profile_modes()
        actual = self.run_cases([(2, index, 0, 0) for index in range(len(modes) + 2)])
        self.assertEqual(actual[0][0], 0.0)
        for mode, observed in zip(modes, actual[1:]):
            expected = 0.0
            if mode["raster"].get("horizontal_modes"):
                lines = mode["field_lines"]["progressive"]["even"]
                expected = 7.375e6 if lines > 290 else 135.0e6 / 22.0
            with self.subTest(mode=mode["name"], clocks=mode["clocks_per_line"]):
                self.assertAlmostEqual(observed[0], expected, delta=0.5)
        self.assertTrue(math.isnan(actual[-1][0]))

    def run_beam_setup(self, words):
        """Run the display beam setup send on one 44-word timing input and return its records."""
        setup = presentation_filter.compile_display_beam_setup()
        vertex = vulkan_compute.compile_shader(
            vulkan_compute.Path("integration") / "timing-texture.vert", [])
        producer = timing_texture.compile_producer()
        output, _ = vulkan_compute.execute_fragments(
            vertex, producer, setup, struct.pack("<44I", *words),
            buffer_words=44, source_size=(64, 1))
        return list(struct.iter_unpack("<4f", output))

    def test_display_beam_setup_publishes_reference_scale(self):
        """Publish a reference scale that fills the 4:3 raster on one axis, for each timing.

        The send no longer publishes the pixel aspect. The exact scale follows from the pixel
        aspect, which the characterization renders check against the pre-change output.
        """
        # (mode, width, height): SFC NTSC, its interlaced frame and 512-wide mode, then the
        # generic NTSC fallback.
        for mode, width, height in ((1, 256, 240), (1, 256, 480), (1, 512, 240), (7, 320, 240)):
            with self.subTest(mode=mode, width=width, height=height):
                words = [0] * 44
                words[0] = mode
                words[1] = float_bits(float(height))
                words[16] = float_bits(float(width))
                words[39] = float_bits(1.5)
                words[41] = float_bits(64.0)
                words[42] = float_bits(1.0)
                scale = self.run_beam_setup(words)[1]
                self.assertAlmostEqual(min(scale[:2]), 1.0, places=6)
                self.assertTrue(all(value >= 1.0 - 1e-6 for value in scale[:2]))

    def test_display_beam_setup_writes_zero_for_invalid_core_inputs(self):
        """An invalid core value makes the send write the zero payload, which fails the version."""
        for name, edits in (("timing height", {42: float_bits(2.0)}),
                            ("zero source height", {1: float_bits(0.0)})):
            with self.subTest(case=name):
                words = [0] * 44
                words[0] = 1
                words[1] = float_bits(240.0)
                words[16] = float_bits(256.0)
                words[39] = float_bits(1.5)
                words[41] = float_bits(64.0)
                words[42] = float_bits(1.0)
                for index, value in edits.items():
                    words[index] = value
                records = self.run_beam_setup(words)
                self.assertTrue(all(record == (0.0, 0.0, 0.0, 0.0) for record in records[:3]))

    def test_frame_from_timing(self):
        """Assemble progressive and interlaced frames and carry the pixel aspect."""
        actual = self.run_cases([(selector, interlaced, 1, 1.25)
                                 for interlaced in (0, 1) for selector in (3, 4, 5)])
        for interlaced, records in enumerate((actual[:3], actual[3:])):
            with self.subTest(interlaced=interlaced):
                height = 262.5 if interlaced else 262.0
                presented = 525.0 if interlaced else 262.0
                self.assertAlmostEqual(records[0][0], 16.0 / 9.0, places=6)
                self.assertEqual(records[0][1:], (341.0, height, 1.25))
                self.assertEqual(records[1], (525.0, float(interlaced), 1017.0, presented))
                source_height, top = (448.0, 36.0) if interlaced else (224.0, 18.0)
                self.assertAlmostEqual(records[2][0], (280 + 512) / 1364 - 0.5, places=6)
                self.assertAlmostEqual(
                    records[2][1], (top + source_height / 2) / presented - 0.5, places=6)

    def test_arcade_general_frame_uses_the_published_geometry(self):
        """Mode 0 takes its line width and active center from the timing records."""
        for interlaced in (0, 1):
            with self.subTest(interlaced=interlaced):
                center_x, center_y, width, _ = self.run_cases([(7, interlaced, 1, 1.25)])[0]
                presented = 525.0 if interlaced else 262.0
                source_height, top = (448.0, 36.0) if interlaced else (224.0, 18.0)
                self.assertEqual(width, 341.0)
                self.assertAlmostEqual(center_x, (280 + 512) / 1364 - 0.5, places=6)
                self.assertAlmostEqual(center_y, (top + source_height / 2) / presented - 0.5, places=6)


if __name__ == "__main__":
    unittest.main()
