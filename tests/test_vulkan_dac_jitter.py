"""GPU tests for DAC stage jitter."""

import os
from pathlib import Path
import struct
import unittest

from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanDacJitterTests(unittest.TestCase):
    """Exercise the split into per-line and per-sample jitter."""

    def test_fine_jitter_omits_the_line_offset(self):
        """The full jitter adds to the fine part the offset two samples of a line share."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        spirv = vulkan_compute.compile_shader(Path("unit") / "dac-jitter.comp", include)
        output, _ = vulkan_compute.execute(spirv, b"\0" * 16, 1)
        full_a, fine_a, full_b, fine_b = struct.unpack("<4f", output)
        self.assertAlmostEqual(full_a - fine_a, full_b - fine_b, places=6)
        self.assertGreater(abs(full_a - fine_a), 1e-4)
        # Half a TPDF high-pass of amplitude 0.06 is bounded by 0.015 samples.
        for fine in (fine_a, fine_b):
            self.assertLessEqual(abs(fine), 0.015)


if __name__ == "__main__":
    unittest.main()
