"""Check how many samples the beam pass takes across an output pixel."""

import os
import struct
import unittest

from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanBeamFootprintTests(unittest.TestCase):
    """One sample until a pixel spans more than a stored row."""

    def test_samples_follow_rows_per_pixel(self):
        """The shipped 4-row hi frame keeps one sample at 1080p and takes two at 720p."""
        # stored rows, output height, vertical size, expected samples
        cases = ((1048, 2160, 53, 1), (1048, 1080, 53, 1), (1048, 720, 53, 2),
                 (2096, 1080, 53, 2), (3144, 1080, 53, 3), (12576, 1080, 50, 4))
        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "beam-row-footprint.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])
        values = [float(value) for rows, height, size, _ in cases
                  for value in (rows, height, size, 0)]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), len(cases))

        for (rows, height, size, expected), (footprint, taps, _, _) in zip(
                cases, struct.iter_unpack("<4f", output)):
            with self.subTest(rows=rows, height=height):
                self.assertAlmostEqual(footprint, rows / (height * size / 50), places=5)
                self.assertEqual(taps, expected)


if __name__ == "__main__":
    unittest.main()
