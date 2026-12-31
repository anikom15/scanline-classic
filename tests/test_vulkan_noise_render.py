"""GPU regression tests for packed Tx/Rx noise signals."""

import os
from pathlib import Path
import struct
import unittest

from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanNoiseRenderTests(unittest.TestCase):
    """Exercise the shared renderer against a sampled RGBA signal."""

    def test_carrier_absence_preserves_rgb_and_noise(self):
        """Preserve green for both raster domains and reject invalid carrier data."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        shaders = [
            vulkan_compute.compile_shader(Path("integration") / name, include)
            for name in ("timing-texture.vert", "clamp-texture-producer.frag", "noise-render-reader.frag")
        ]
        signal = (0.25, 0.5, 0.75, 1.0)
        output, _ = vulkan_compute.execute_fragments(*shaders, struct.pack("<44f", *(signal * 11)))
        pixels = list(struct.iter_unpack("<4f", output))
        for index in (0, 1, 2, 5, 6):
            with self.subTest(record=index):
                self.assertEqual(pixels[index], signal)
        self.assertEqual(pixels[3], (1.0, 0.0, 1.0, 1.0))
        self.assertEqual(pixels[4], (0.25, 0.625, 0.75, 1.0))
