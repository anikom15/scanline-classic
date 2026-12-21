"""GPU tests for frame-width transport using the production GLSL functions."""

from fractions import Fraction
import json
import math
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

from harness import vulkan_compute


def bits(value):
    """Return a binary64 value's unsigned bit representation."""
    return struct.unpack("<Q", struct.pack("<d", value))[0]


def sfc_pal_width():
    """Derive the SFC PAL 32 MHz width from the profile's timing values."""
    profiles = json.loads((vulkan_compute.ROOT / "presetdata" / "timing-profiles.json").read_text(
        encoding="utf-8"
    ))
    sfc = next(profile for profile in profiles["profiles"] if profile["name"] == "sfc")
    pal = next(mode for mode in sfc["modes"] if mode["name"] == "pal")
    pixel_clock = Fraction(str(pal["subcarrier_hz"])) * Fraction(*pal["pixel_clock_multiplier"])
    return float(Fraction(pal["clocks_per_line"] * 32000000, 1) / pixel_clock)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFrameWidthTests(unittest.TestCase):
    """Execute frame-width transport on a physical Vulkan GPU."""

    def test_roundtrip_profile_width_and_validation(self):
        """Preserve valid widths and classify invalid width inputs on the GPU."""
        width = sfc_pal_width()
        values = [
            1.0,
            math.nextafter(1.0, math.inf),
            float.fromhex("0x1.0000008000008p+0"),
            math.nextafter(width, -math.inf),
            width,
            math.nextafter(width, math.inf),
            float(2**31),
            0.0,
            -1.0,
            math.inf,
            -math.inf,
            math.nan,
        ]
        words = []
        for value in values:
            raw = bits(value)
            words.extend((raw & 0xFFFFFFFF, raw >> 32, 0xDEADBEEF, 0xDEADBEEF, 0xDEADBEEF, 0xDEADBEEF))
        data = struct.pack(f"<{len(words)}I", *words)
        include = vulkan_compute.ROOT / "shaders" / "include"
        spirv = vulkan_compute.compile_shader(Path("unit") / "frame-width.comp", [include])
        output, device = vulkan_compute.execute(spirv, data, len(values))
        self.assertIn("Vulkan GPU", device)
        print(device, file=sys.stderr)
        actual = struct.unpack(f"<{len(words)}I", output)
        for index, value in enumerate(values):
            with self.subTest(value=value):
                result = actual[index * 6:index * 6 + 6]
                self.assertEqual(result[5], int(value > 0.0 and math.isfinite(value)))
                if 1.0 <= value <= 2**31:
                    self.assertEqual(result[0] | result[1] << 32, bits(value))

    def test_profile_raster_boundaries_after_width_transport(self):
        """Check profile-derived raster boundaries and a float-narrowed control."""
        width = sfc_pal_width()
        width32 = struct.unpack("<f", struct.pack("<f", width))[0]
        lines = (234, 237)
        words = []
        raw_width = bits(width)
        for line in lines:
            raw_line = struct.unpack("<I", struct.pack("<f", line))[0]
            words.extend((raw_width & 0xFFFFFFFF, raw_width >> 32, raw_line, 0xDEADBEEF, 0xDEADBEEF))
        include = vulkan_compute.ROOT / "shaders" / "include"
        generated = vulkan_compute.generate_timing_include()
        spirv = vulkan_compute.compile_shader(Path("integration") / "raster-width.comp", [generated, include])
        output, device = vulkan_compute.execute(spirv, struct.pack(f"<{len(words)}I", *words), len(lines))
        print(device, file=sys.stderr)
        actual = struct.unpack(f"<{len(words)}I", output)
        for index, line in enumerate(lines):
            with self.subTest(line=line):
                precise = struct.unpack("<f", struct.pack("<I", actual[index * 5 + 3]))[0]
                narrowed = struct.unpack("<f", struct.pack("<I", actual[index * 5 + 4]))[0]
                self.assertEqual(precise, math.ceil(float(Fraction.from_float(width) * line)))
                self.assertEqual(narrowed, math.ceil(float(Fraction.from_float(width32) * line)))
        self.assertNotEqual(actual[8], actual[9], "line 237 must expose float width narrowing")

    def test_shader_cache_tracks_includes(self):
        """A changed transitive include must produce and execute new SPIR-V."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "cache.comp"
            outer = root / "outer.inc"
            include = root / "value.inc"
            source.write_text(
                '#version 450\n'
                '#extension GL_GOOGLE_include_directive : require\n'
                '#include "outer.inc"\n'
                'layout(local_size_x = 1) in;\n'
                'layout(set = 0, binding = 0, std430) buffer Result { uint value; } result;\n'
                'void main() { result.value = VALUE; }\n',
                encoding="utf-8",
            )
            outer.write_text('#include "value.inc"\n', encoding="utf-8")
            previous = None
            for value in (1, 2):
                include.write_text(f"const uint VALUE = {value}u;\n", encoding="utf-8")
                spirv = vulkan_compute.compile_shader(source, [root])
                if previous is not None:
                    self.assertNotEqual(spirv, previous)
                output, _ = vulkan_compute.execute(spirv, b"\0" * 4, 1)
                self.assertEqual(struct.unpack("<I", output)[0], value)
                previous = spirv

    def test_invalid_gpu_selection_fails(self):
        """An invalid device index cannot silently fall back to another GPU."""
        include = vulkan_compute.ROOT / "shaders" / "include"
        spirv = vulkan_compute.compile_shader(Path("unit") / "frame-width.comp", [include])
        with patch.dict(os.environ, {"SCANLINE_VULKAN_DEVICE": "4294967294"}):
            with self.assertRaisesRegex(RuntimeError, "Select a physical GPU"):
                vulkan_compute.execute(spirv, b"\0" * 24, 1)


if __name__ == "__main__":
    unittest.main()
