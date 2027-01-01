"""Check that the beam pass reads only level zero of its mipmapped source.

Implicit derivatives jump where the bicubic taps cross a texel, which blended a coarser level
into isolated pixels. The source here holds one color at level zero and a marker at level one.
"""

import os
import struct
import unittest

from harness import vulkan_compute

# Color and alpha written to source level zero.
EXPECTED = (0.25, 0.5, 0.75, 0.5)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanBeamLevelZeroTests(unittest.TestCase):
    """The minified beam render never mixes in a coarser mip level."""

    def test_filters_and_alpha_ignore_coarser_levels(self):
        """Every resampling filter returns the level-zero color and alpha."""
        cases = vulkan_compute.Path("integration")
        includes = [vulkan_compute.ROOT / "shaders" / "include"]
        vertex = vulkan_compute.compile_shader(cases / "timing-texture.vert", [])
        writer = vulkan_compute.compile_shader(cases / "beam-level-zero-source.frag", [])
        reader = vulkan_compute.compile_shader(cases / "beam-level-zero-reader.frag", includes)
        words = 11 * 4
        for name, filter_type in (("fast bicubic", 0.0), ("bicubic", 1.0), ("bilinear", 2.0)):
            with self.subTest(filter=name):
                data = struct.pack(f"<{words}f", filter_type, *[0.0] * (words - 1))
                output, _ = vulkan_compute.execute_fragments(
                    vertex, writer, reader, data, buffer_words=words,
                    source_size=(64, 64), mip_marker=True)
                for column, pixel in enumerate(struct.iter_unpack("<4f", output)):
                    for actual, expected in zip(pixel, EXPECTED):
                        self.assertAlmostEqual(actual, expected, places=5, msg=f"column {column}")


if __name__ == "__main__":
    unittest.main()
