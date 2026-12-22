"""GPU regressions for experimental profile-derived width production."""

import os
import unittest

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as experiment


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64WidthTests(unittest.TestCase):
    """Evaluate synthetic division and candidate-only raster boundaries."""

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

    def test_synthetic_division_boundaries(self):
        """Check exact-product division near binary64 halfways across width binades."""
        report = experiment.compare_division(experiment.division_cases(random_count=256))
        for key in ("candidate_mismatch", "reference_oracle_mismatch"):
            self.assertEqual(report[key], 0, (key, report["examples"]))



if __name__ == "__main__":
    unittest.main()
