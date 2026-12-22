"""GPU regression tests for bounded integer-limb timing arithmetic."""

import os
import unittest

from experiments.harness import pseudo64_phase_experiment as experiment


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64PhaseTests(unittest.TestCase):
    """Compare modular multiplication with GPU FP64 and Python integer results."""

    def test_modular_multiply_at_limb_and_integer_boundaries(self):
        """Check carries, reduction, modulus one, and operands near 2^53."""
        cases = [
            experiment.Case("zero", 0, experiment.LIMIT - 1, 1),
            experiment.Case("limb carry", 2**32 - 1, 2**32 - 1, 2**32 + 1),
            experiment.Case("maximum", experiment.LIMIT - 1, experiment.LIMIT - 2, 2**52 + 1),
            experiment.Case("small modulus", experiment.LIMIT - 1, experiment.LIMIT - 1, 3),
        ]
        results, device = experiment.compare(cases)
        self.assertIn("Vulkan GPU", device)
        for item in results:
            with self.subTest(case=item["case"]):
                self.assertEqual(item["fp64"], item["oracle"])
                self.assertEqual(item["limbs"], item["oracle"])


if __name__ == "__main__":
    unittest.main()
