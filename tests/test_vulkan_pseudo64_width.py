"""GPU regressions for current profile-derived width production."""

import math
import os
import random
from fractions import Fraction
from pathlib import Path
import unittest

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as experiment
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64WidthTests(unittest.TestCase):
    """Verify adjusted widths and rates on the GPU."""

    def test_scalar_width_and_overflow(self):
        """Return finite supported widths and reject finite intermediate overflow."""
        cases = [(mode, rate) for mode in range(1, len(experiment.profiles()))
                 for rate in (0.0, 0.1, 16.0, 32.0, 250.0)]
        cases.append((1, 1.0e30))
        includes = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        geometry_shader = vulkan_compute.compile_shader(Path("integration") / "adjusted-width.comp", includes)
        geometry_words = [word for mode, rate in cases
                          for word in (mode, raster.float_bits(rate), 0, 0)]
        geometry, _ = raster.dispatch_words(geometry_shader, geometry_words, 4)
        for index, (_, rate) in enumerate(cases):
            scalar = raster.float_from_bits(geometry[index * 4 + 2])
            if rate == 1.0e30:
                self.assertTrue(math.isnan(scalar))
                self.assertTrue(math.isnan(raster.float_from_bits(geometry[index * 4 + 3])))
            else:
                self.assertTrue(math.isfinite(scalar) and scalar >= 1.0)

    def test_production_adjusted_sample_geometry(self):
        """Check fixed, selectable, fallback, and invalid profile geometry."""
        cases = [(mode, rate) for mode in range(1, len(experiment.profiles()))
                 for rate in (16.0, 32.0, 25.0, 0.001, 0.0)]
        cases.append((-1, 32.0))
        words = [word for mode, rate in cases
                 for word in (mode & 0xffffffff, raster.float_bits(rate), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, device = raster.dispatch_words(shader, words, 4)
        self.assertIn("Vulkan GPU", device)
        for index, (mode, rate) in enumerate(cases):
            width = raster.float_from_bits(actual[index * 4 + 2])
            effective = raster.float_from_bits(actual[index * 4 + 3])
            if mode < 0:
                self.assertTrue(math.isnan(width) and math.isnan(effective))
                continue
            clock, nominal_bits = experiment.profiles()[mode]
            nominal = raster.float_from_bits(nominal_bits)
            if rate == 0:
                self.assertEqual(width, nominal)
                self.assertEqual(effective, raster.float_from_bits(raster.float_bits(float(clock))))
            elif rate == 0.001:
                self.assertEqual(width, 1.0)
                self.assertEqual(effective, raster.float_from_bits(raster.float_bits(
                    raster.float_from_bits(raster.float_bits(rate)) * 1.0e6)))
            else:
                requested = raster.float_from_bits(raster.float_bits(rate * 1.0e6))
                implied = Fraction.from_float(width) * Fraction.from_float(float(clock)) \
                    / Fraction.from_float(nominal)
                self.assertLess(float(abs(implied / requested - 1)), 0.0000005)
                self.assertLess(float(abs(Fraction.from_float(effective) / implied - 1)), 0.0000005)
                if rate in (16.0, 32.0):
                    expected = experiment.oracle(
                        experiment.Case(mode, raster.float_bits(rate), 0, False, 0))
                    self.assertEqual(width, raster.float_from_bits(raster.float_bits(expected)))

    def test_adjusted_fp32_width_rate_error(self):
        """Bound implied-rate error for fixed and shipped VGA sample rates."""
        rates = [raster.float_bits(step / 10) for step in range(1, 2501)]
        rates.extend((raster.float_bits(25.0) - 1, raster.float_bits(25.0) + 1))
        cases = [(mode, raster.float_bits(rate))
                 for mode in range(1, len(experiment.profiles())) for rate in (16.0, 32.0)]
        cases.extend((mode, rate) for mode in (*range(11, 19), 22, 23) for rate in rates)
        rng = random.Random(42055)
        cases.extend((rng.choice((*range(11, 19), 22, 23)), raster.float_bits(rng.uniform(0.016, 250.0)))
                     for _ in range(1024))
        cases.extend((mode, raster.float_bits(0.001)) for mode in range(1, len(experiment.profiles())))
        cases.extend((mode, 0) for mode in (1, 2, 23))
        cases.append((-1, raster.float_bits(32.0)))
        words = [word for mode, rate in cases
                 for word in (mode & 0xffffffff, rate, 0, 0)]
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "control-adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, device = raster.dispatch_words(shader, words, 4)
        self.assertIn("Vulkan GPU", device)
        largest_adjustment = Fraction()
        largest_rate_rounding = Fraction()
        for index, (mode, rate_bits) in enumerate(cases):
            width = raster.float_from_bits(actual[index * 4 + 2])
            effective = raster.float_from_bits(actual[index * 4 + 3])
            if mode < 0:
                self.assertTrue(math.isnan(width))
                self.assertTrue(math.isnan(effective))
                continue
            clock, nominal_bits = experiment.profiles()[mode]
            nominal = Fraction.from_float(raster.float_from_bits(nominal_bits))
            clock = Fraction.from_float(float(clock))
            if rate_bits == 0:
                self.assertEqual(width, float(nominal))
                continue
            requested = raster.float_from_bits(raster.float_bits(
                raster.float_from_bits(rate_bits) * 1.0e6))
            if rate_bits == raster.float_bits(0.001):
                self.assertEqual(width, 1.0)
                self.assertEqual(effective, requested)
                continue
            implied = Fraction.from_float(width) * clock / nominal
            largest_adjustment = max(largest_adjustment,
                                     abs(implied / Fraction.from_float(requested) - 1))
            largest_rate_rounding = max(largest_rate_rounding,
                                        abs(Fraction.from_float(effective) / implied - 1))
            self.assertTrue(math.isfinite(width) and width >= 1.0)
        for mode in range(1, len(experiment.profiles())):
            output = raster.float_from_bits(actual[(mode - 1) * 8 + 2])
            working = raster.float_from_bits(actual[(mode - 1) * 8 + 6])
            self.assertEqual(output, working * 0.5)
        self.assertLess(float(largest_adjustment), 0.0000005)
        self.assertLess(float(largest_rate_rounding), 0.0000005)

    def test_precomputed_fp32_width_rate_error(self):
        """Check generated fixed widths and their effective rates on the GPU."""
        cases = [(mode, rate) for mode in range(1, len(experiment.profiles())) for rate in (16.0, 32.0)]
        words = []
        for mode, rate in cases:
            rate_bits = raster.float_bits(rate)
            exact = experiment.oracle(experiment.Case(mode, rate_bits, 0, False, 0))
            words.extend((mode, rate_bits, raster.float_bits(exact), 0))
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "control-adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, device = raster.dispatch_words(shader, words, 4)
        self.assertIn("Vulkan GPU", device)
        for index, (mode, rate) in enumerate(cases):
            self.assertEqual(actual[index * 4 + 2], words[index * 4 + 2])
            width = Fraction.from_float(raster.float_from_bits(actual[index * 4 + 2]))
            effective = Fraction.from_float(raster.float_from_bits(actual[index * 4 + 3]))
            clock, nominal_bits = experiment.profiles()[mode]
            implied = width * Fraction.from_float(float(clock)) \
                / Fraction.from_float(raster.float_from_bits(nominal_bits))
            self.assertLess(float(abs(implied / int(rate * 1.0e6) - 1)), 0.0000001)
            self.assertLess(float(abs(effective / implied - 1)), 0.0000005)
        for mode in range(1, len(experiment.profiles())):
            output = raster.float_from_bits(actual[(mode - 1) * 8 + 2])
            working = raster.float_from_bits(actual[(mode - 1) * 8 + 6])
            self.assertEqual(output, working * 0.5)
        canonical = experiment.Case(7, raster.float_bits(32.0), 0, False, 0)
        old_width = experiment.oracle(canonical)
        adjusted_width = raster.float_from_bits(actual[((7 - 1) * 2 + 1) * 4 + 2])
        self.assertEqual((math.ceil(261 * old_width), math.ceil(261 * adjusted_width)),
                         (530816, 530817))







if __name__ == "__main__":
    unittest.main()
