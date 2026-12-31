"""GPU regressions for experimental profile raster geometry."""

import math
import os
from pathlib import Path
import unittest

from experiments.harness import pseudo64_profile_geometry_experiment as experiment
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64ProfileGeometryTests(unittest.TestCase):
    """Compare bounded raster calculations against FP64 references."""


    def test_zero_length_nonuniform_lines(self):
        """Check duplicated sample boundaries and their selected positions."""
        reference = vulkan_compute.compile_shader(
            Path("unit") / "reference-empty-lines.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include",
             raster.ROOT / "tests" / "shadercases" / "integration"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-empty-lines.comp",
            [width.generated_width_include(), experiment.generated_geometry_include(),
             raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(candidate)
        starts = [math.ceil(clock / 3) for clock in (0, 1, 4, 5, 8, 9, 12)]
        words = [word for line in range(6) for sample in range(starts[-1])
                 for word in (line, sample, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(reference, words, 6)
        proposed, _ = raster.dispatch_words(candidate, words, 6)
        self.assertIn(0, [starts[i + 1] - starts[i] for i in range(6)])
        for index in range(len(words) // 6):
            line, sample = words[index * 6:index * 6 + 2]
            position_line = max(i for i, start in enumerate(starts[:-1]) if start <= sample)
            expected = (starts[line], starts[line + 1], sample - starts[position_line], position_line)
            expected_bits = [raster.float_bits(value) for value in expected]
            self.assertEqual(actual[index * 6 + 2:index * 6 + 6], expected_bits)
            self.assertEqual(proposed[index * 6 + 2:index * 6 + 6], expected_bits)





if __name__ == "__main__":
    unittest.main()
