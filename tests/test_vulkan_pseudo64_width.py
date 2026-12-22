"""GPU regressions for experimental profile-derived width production."""

import math
import os
from pathlib import Path
import unittest

from harness import pseudo64_raster_experiment as raster
from harness import pseudo64_width_experiment as experiment
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64WidthTests(unittest.TestCase):
    """Compare production FP64 with direct double-free producer/consumer paths."""

    def test_profile_widths_and_adjacent_raster_lines(self):
        """Compare every profile and both width selection paths."""
        selected = [
            experiment.Case(mode, raster.float_bits(rate), output, output_path, line)
            for mode in range(len(experiment.profiles()))
            for rate, output, output_path in (
                (32.0, 0, False),
                (13.5, raster.float_bits(16.0), True),
                (0.0, 0, True),
            )
            for line in (0, 233, 234, 235, 236, 237, 238)
        ]
        selected.extend([
            experiment.Case(-1, raster.float_bits(32), 0, False, 237),
            experiment.Case(len(experiment.profiles()), raster.float_bits(32), 0, False, 237),
        ])
        report = experiment.compare(selected)
        self.assertIn("Vulkan GPU", report["device"])
        for key in ("width_mismatch", "oracle_mismatch", "clock_mismatch", "parts_bits_mismatch",
                    "reconstruction_mismatch", "raster_mismatch", "raster_oracle_mismatch", "raster_omitted"):
            self.assertEqual(report[key], 0, (key, report["examples"]))
        self.assertGreater(report["raster_compared"], 0)

    def test_sfc_pal_boundaries_are_contiguous(self):
        """Retain the two SFC PAL narrowing counterexamples and their neighbors."""
        selected = [
            experiment.Case(2, raster.float_bits(32), 0, False, line)
            for line in (233, 234, 235, 236, 237, 238)
        ]
        words, _ = experiment.run_candidate(selected)
        ranges = [
            tuple(raster.float_from_bits(word) for word in words[index * 14 + 12:index * 14 + 14])
            for index in range(len(selected))
        ]
        self.assertEqual(ranges[1][0], 479934.0)
        self.assertEqual(ranges[4][0], 486086.0)
        for current, following in zip(ranges, ranges[1:]):
            self.assertEqual(current[1], following[0])

    def test_invalid_and_nonfinite_rates(self):
        """Compare invalid modes, rate classifications, and selected fallbacks."""
        selected = [
            experiment.Case(mode, rate, output, output_path, 0)
            for mode in (0, 1, -1, len(experiment.profiles()))
            for rate in (0, 0x80000000, 0xbf800000, 1, 0x7f800000, 0xff800000, 0x7fc00000, 0x7f7fffff)
            for output, output_path in ((0, False), (0, True), (raster.float_bits(16), True),
                                        (0x7f800000, True), (0x7fc00000, True))
        ]
        report = experiment.compare(selected)
        for key in ("width_mismatch", "clock_mismatch", "parts_bits_mismatch", "reconstruction_mismatch",
                    "raster_mismatch", "raster_oracle_mismatch", "raster_omitted"):
            self.assertEqual(report[key], 0, (key, report["examples"]))
        self.assertEqual(report["oracle_mismatch"], report["subnormal_oracle_mismatch"])

    def test_mhz_to_hz_halfway_rounding(self):
        """Check both ties-to-even directions and neighboring binary32 inputs."""
        selected = [
            experiment.Case(mode, midpoint + neighbor, 0, False, 237)
            for mode in (0, 1, 2)
            for midpoint in (0x3f801000, 0x3f803000)
            for neighbor in (-1, 0, 1)
        ]
        report = experiment.compare(selected)
        for key in ("oracle_mismatch", "width_mismatch", "reconstruction_mismatch", "raster_mismatch"):
            self.assertEqual(report[key], 0, (key, report["examples"]))

    def test_synthetic_division_boundaries(self):
        """Check exact-product division near binary64 halfways across width binades."""
        report = experiment.compare_division(experiment.division_cases(random_count=256))
        for key in ("candidate_mismatch", "reference_oracle_mismatch"):
            self.assertEqual(report[key], 0, (key, report["examples"]))

    def test_subnormal_rate_selection(self):
        """Compare candidate and contract without assuming a device's denormal mode."""
        report = experiment.subnormal_study()
        selection = report["selection"]
        for key in ("width_mismatch", "clock_mismatch", "parts_bits_mismatch",
                    "reconstruction_mismatch", "raster_mismatch", "raster_omitted"):
            self.assertEqual(selection[key], 0, (key, selection["examples"]))
        self.assertEqual(selection["oracle_mismatch"], selection["subnormal_oracle_mismatch"])

    def test_packing_residual_rounding(self):
        """Check signed residual ties and exact reconstruction throughout the transport range."""
        report = experiment.compare_packing(experiment.packing_cases(random_count=64))
        for key in ("candidate_mismatch", "reference_oracle_mismatch",
                    "candidate_reconstruction_mismatch", "reference_reconstruction_mismatch"):
            self.assertEqual(report[key], 0, (key, report["examples"]))

    def test_pack_halfway_carry_and_transport_endpoints(self):
        """Compare FP32 halfway ties and values around binary exponent transitions."""
        widths = []
        for exponent in (0, 1, 23, 30, 31):
            base = (1023 + exponent) << 52
            for high in (0, 1):
                midpoint = base + (high << 29) + (1 << 28)
                widths.extend((midpoint - 1, midpoint, midpoint + 1))
            widths.extend((base - 1, base, base + 1))
        widths = [value for value in widths if value >= raster.double_bits(1.0)]
        words = [word for value in widths for word in (value & 0xffffffff, value >> 32, 0, 0, 0, 0)]
        reference_shader = vulkan_compute.compile_shader(
            Path("unit") / "frame-width.comp", [raster.ROOT / "shaders" / "include"]
        )
        candidate_shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-width-pack.comp", [experiment.generated_width_include()]
        )
        raster.require_no_fp64(candidate_shader)
        reference, device = raster.dispatch_words(reference_shader, words, 6)
        candidate, other_device = raster.dispatch_words(candidate_shader, words, 6)
        self.assertEqual(device, other_device)
        for index, value in enumerate(widths):
            actual = candidate[index * 6 + 2:index * 6 + 5]
            expected = reference[index * 6 + 2:index * 6 + 5]
            for a, b in zip(actual, expected):
                self.assertTrue(experiment.same_float(raster.float_from_bits(a), raster.float_from_bits(b)),
                                (hex(value), actual, expected))
            self.assertFalse(any(math.isnan(raster.float_from_bits(part)) for part in actual))


if __name__ == "__main__":
    unittest.main()
