"""Regression tests for the bounded integer-field phase experiment."""

from fractions import Fraction
import os
import random
import unittest

from experiments.harness import pseudo64_field_phase_experiment as experiment
from experiments.harness import pseudo64_phase_experiment as modular
from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


class PhaseOracleTests(unittest.TestCase):
    """Verify independent exact-rational binary32 rounding at ties and wrap."""

    def test_fraction_rounding(self):
        """Check halfway ties, exponent transitions and a value rounding to one."""
        cases = [
            (Fraction(0), 0x00000000),
            (Fraction(1, 2), 0x3f000000),
            (Fraction(1, 2) + Fraction(1, 2**25), 0x3f000000),
            (Fraction(1, 2) + Fraction(3, 2**25), 0x3f000002),
            (Fraction(2**53 - 2, 2**53 - 1), 0x3f800000),
            (Fraction(1, 2**150), 0),
            (Fraction(3, 2**150), 2),
            (Fraction(1, 2**149), 1),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(experiment.fraction_float_bits(value), expected)

    def test_summary_treats_wrap_endpoints_as_equal(self):
        """Report endpoint bit differences without treating them as phase errors."""
        case = experiment.Case("wrap", 0, 1, 0, 0, 1, 1, 0, 1, False)
        result = {"case": case, "oracle": Fraction(0), "expected": 0,
                  "fp64": 0, "limbs": 0x3f800000}
        summary = experiment.summarize([result])["limbs"]
        self.assertEqual(summary["bit_mismatches"], 1)
        self.assertEqual(summary["phase_mismatches"], 0)
        self.assertEqual(summary["max_circular_error_cycles"], 0)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFieldPhaseTests(unittest.TestCase):
    """Exercise phase composition and ratio rounding on the Vulkan GPU."""

    def test_ratio_rounding(self):
        """Check limb division at ties, tiny ratios and a phase wrap."""
        values = [
            Fraction(0), Fraction(1, 2), Fraction(2**24 + 1, 2**25),
            Fraction(2**24 + 3, 2**25), Fraction(1, 2**52 + 1),
            Fraction(2**53 - 2, 2**53 - 1),
        ]
        rng = random.Random(7411)
        for _ in range(128):
            denominator = rng.randrange(1, 2**53)
            values.append(Fraction(rng.randrange(denominator), denominator))
        shader = vulkan_compute.compile_shader(raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-phase-ratio.comp", [])
        raster.require_no_fp64(shader)
        words = []
        for value in values:
            words.extend((*modular.limbs(value.numerator), *modular.limbs(value.denominator), 0))
        actual, _ = raster.dispatch_words(shader, words, 5)
        for index, value in enumerate(values):
            with self.subTest(value=value):
                self.assertEqual(actual[index * 5 + 4], experiment.fraction_float_bits(value))

    def test_profile_ratio_validation(self):
        """Exercise valid receivers, invalid clocks and bounded-product overflow."""
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-profile-ratio.comp", [experiment.generated_profile_include()]
        )
        raster.require_no_fp64(shader)
        cases = [
            (24000000, 1, 0, True, (-1.0, 0.0, 0.0), Fraction(0)),
            (24000000, 1, 0, True, (3.0, 575611.0, 0.0), Fraction(357561100000, 2400000000000)),
            (6, 1, 357954500000, False, (3.0, 575611.0, 0.0),
             Fraction(357561100000, 357954500000 * 6)),
            (0, 1, 357954500000, False, (-1.0, 0.0, 0.0), None),
            (501, 1, 357954500000, False, (-1.0, 0.0, 0.0), None),
            (6, 1, 357954500000, False, (0.0, 0.0, 0.0), None),
            (6, 1, 357954500000, False, (3.0, 1000000.0, 0.0), None),
            (6, 1, 357954500000, False, (float("nan"), 0.0, 0.0), None),
            (16777213, 16777199, 357954500000, False, (3.0, 0.0, 1.0), None),
        ]
        words = []
        for numerator, denominator, ticks, fixed, receiver, _ in cases:
            words.extend((numerator, denominator, *modular.limbs(ticks), int(fixed),
                          *(raster.float_bits(value) for value in receiver), *([0] * 5)))
        output, _ = raster.dispatch_words(shader, words, 13)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                result = output[index * 13:index * 13 + 13]
                expected = case[-1]
                self.assertEqual(bool(result[8]), expected is not None)
                if expected is not None:
                    numerator = result[9] | result[10] << 32
                    denominator = result[11] | result[12] << 32
                    self.assertEqual(Fraction(numerator, denominator), expected)



if __name__ == "__main__":
    unittest.main()
