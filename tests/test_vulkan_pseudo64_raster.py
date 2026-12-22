"""GPU regression cases for the experimental FP32 raster boundary."""

from fractions import Fraction
import os
import unittest

from experiments.harness import pseudo64_raster_experiment as experiment


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64RasterTests(unittest.TestCase):
    """Compare experimental candidates with the real GPU FP64 function."""

    def test_rounding_and_two_float_counterexamples(self):
        """Exercise independently checked cases that distinguish the candidates."""
        cases = [
            experiment.Case("binary64 product rounding", float.fromhex("0x1.fc71c71c71c72p+10"), 9),
            experiment.Case("two-float input loss", float.fromhex("0x1.02aaaaaaaaaaap+5"), 3),
        ]
        results, device = experiment.compare(cases)
        self.assertIn("Vulkan GPU", device)
        rounded, two_float = results
        self.assertEqual(experiment.float_from_bits(rounded["fp64"]), 18304.0)
        self.assertEqual(experiment.float_from_bits(rounded["exact"]), 18305.0)
        self.assertEqual(rounded["three_float"], rounded["exact"])
        self.assertEqual(rounded["rounded_three_float"], rounded["fp64"])
        self.assertEqual(experiment.float_from_bits(two_float["fp64"]), 97.0)
        self.assertEqual(experiment.float_from_bits(two_float["two_float"]), 98.0)
        self.assertEqual(two_float["rounded_three_float"], two_float["fp64"])
        parts = [Fraction.from_float(experiment.float_from_bits(word)) for word in two_float["parts"]]
        self.assertGreater((parts[0] + parts[1]) * 3, 97)
        self.assertLess(sum(parts, Fraction()) * 3, 97)

    def test_profile_geometry_uses_exact_working_clock(self):
        """Check the production working-width and alternating raster contracts."""
        selected = [
            case for case in experiment.profile_cases()
            if (case.label == "sfc/paln/32000000" and case.line == 139)
            or (case.label == "psx/ntsc/32000000" and case.line in (1, 2, 3))
        ]
        self.assertEqual(len(selected), 4)
        report = experiment.compare_profile_geometry(selected)
        self.assertEqual(report["cases"], 4)
        self.assertEqual(report["fp64_vs_physical_mismatches"], 0)


if __name__ == "__main__":
    unittest.main()
