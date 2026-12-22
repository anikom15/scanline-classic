"""Experiment-only checks for bounded binary64 addition using integer limbs."""

from fractions import Fraction
import math
import os
import random
import struct
import unittest

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanClampAddExperiment(unittest.TestCase):
    """Compare the candidate's addition against independently rounded rational sums."""

    def test_rounding_and_alignment(self):
        """Cover half-ULP ties, carry, zero, and deterministic exponent alignment."""
        selected = {(0.0, 0.0)}
        for exponent in (-40, -20, 0, 12, 23):
            large = 2.0**exponent
            for value in (large, math.nextafter(large, math.inf),
                          math.nextafter(2.0 * large, 0.0)):
                for small in (0.0, 2.0**(exponent - 53), 2.0**(exponent - 52)):
                    neighbors = ((0.0,) if small == 0.0 else
                                 (math.nextafter(small, 0.0), small, math.nextafter(small, math.inf)))
                    for neighbor in neighbors:
                        if neighbor >= 0.0:
                            selected.add((value, neighbor))
                            selected.add((neighbor, value))
        rng = random.Random(77319)
        for _ in range(16384):
            pair = []
            for _ in range(2):
                bits = ((rng.randrange(-44, 24) + 1023) << 52) | rng.getrandbits(52)
                pair.append(struct.unpack("<d", struct.pack("<Q", bits))[0])
            selected.add(tuple(pair))
        words = []
        for a, b in selected:
            left = raster.double_bits(a)
            right = raster.double_bits(b)
            words.extend((left & 0xffffffff, left >> 32, right & 0xffffffff, right >> 32, 0, 0))
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-clamp-add.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 6)
        for index, (a, b) in enumerate(selected):
            expected = raster.double_bits(float(Fraction.from_float(a) + Fraction.from_float(b)))
            with self.subTest(a=a, b=b):
                self.assertEqual(actual[index * 6 + 4:index * 6 + 6],
                                 [expected & 0xffffffff, expected >> 32])

    def test_fractional_clock_scaling(self):
        """Check separately rounded products and quotients across bounded exponents."""
        selected = [(1.0, 2**24 - 1, 2**-20), (float(2**31), 1, 0.0),
                    (float(2**31), 2**24 - 1, 2**-20), (1.0, 1, 2**-20)]
        rng = random.Random(77320)
        for _ in range(16384):
            bits = ((rng.randrange(32) + 1023) << 52) | rng.getrandbits(52)
            value = struct.unpack("<d", struct.pack("<Q", bits))[0]
            if value > 2**31:
                continue
            offset_bits = ((rng.randrange(-20, 24) + 127) << 23) | rng.getrandbits(23)
            selected.append((value, rng.randrange(1, 2**24), raster.float_from_bits(offset_bits)))
        words = []
        for value, nominal, offset in selected:
            bits = raster.double_bits(value)
            words.extend((bits & 0xffffffff, bits >> 32, nominal, raster.float_bits(offset), 0, 0))
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-clamp-offset.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 6)
        for index, (value, nominal, offset) in enumerate(selected):
            product = float(Fraction.from_float(value) * Fraction.from_float(offset))
            quotient = float(Fraction.from_float(product) / nominal)
            bits = raster.double_bits(quotient)
            expected = ([0xffffffff, 0xffffffff] if quotient >= 2**24
                        else [bits & 0xffffffff, bits >> 32])
            with self.subTest(value=value, nominal=nominal, offset=offset):
                self.assertEqual(actual[index * 6 + 4:index * 6 + 6], expected)


if __name__ == "__main__":
    unittest.main()
