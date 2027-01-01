"""Check that the make-up gain pair survives half-float pass storage."""

import os
import struct
import unittest

from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanGainPackTests(unittest.TestCase):
    """Round-trip every representable average and peak gain."""

    def test_round_trip_through_half_storage(self):
        """Average gain keeps 8 bits and peak gain 6 bits, with no crosstalk."""
        cases = [(avg / 255.0, peak / 63.0) for avg in range(256) for peak in range(64)]
        shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "gain-pack.comp",
            [vulkan_compute.ROOT / "shaders" / "include"])
        values = [value for case in cases for value in (*case, 0.0, 0.0)]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(values)}f", *values), (len(cases) + 63) // 64)

        wrong = [(case, (avg, peak))
                 for case, (avg, peak, _, _) in zip(cases, struct.iter_unpack("<4f", output))
                 if abs(avg - case[0]) > 1e-6 or abs(peak - case[1]) > 1e-6]
        self.assertEqual(wrong, [])


if __name__ == "__main__":
    unittest.main()
