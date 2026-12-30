"""Regression tests for the bounded integer-field phase experiment."""

from dataclasses import replace
from fractions import Fraction
import math
import os
from pathlib import Path
import unittest

from experiments.harness import pseudo64_field_phase_experiment as experiment
from experiments.harness import pseudo64_phase_experiment as modular
from experiments.harness import pseudo64_raster_experiment as raster
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFieldPhaseTests(unittest.TestCase):
    """Exercise phase composition and ratio rounding on the Vulkan GPU."""

    def test_profile_field_phase(self):
        """Compare real profile contract and limb phase in both field orders."""
        cases, _ = experiment.profile_cases()
        selected = [
            case for case in cases
            if case.label in ("sfc/ntsc/progressive", "sfc/pal/interlaced",
                              "neogeo/aes/progressive", "neogeo/mvs/progressive")
            and case.frame in (0, 1, 2, 3, 2**32 - 1)
        ]
        self.assertEqual(len(selected), 40)
        results, _ = experiment.compare(selected)
        for item in results:
            with self.subTest(case=item["case"]):
                self.assertEqual(item["limbs"], item["expected"])
                self.assertEqual(raster.float_from_bits(item["fp64"]),
                                 raster.float_from_bits(item["expected"]))

    def test_receiver_overrides(self):
        """Check reduced receiver ratios against real profile phase calculations."""
        cases, _ = experiment.profile_cases()
        overrides, _ = experiment.receiver_profile_cases(cases)
        selected = [
            case for case in overrides
            if case.label in ("sfc/ntsc/progressive", "canonical/paln/interlaced",
                              "neogeo/mvs/progressive")
            and case.frame in (1, 2**32 - 1)
        ]
        self.assertEqual(len(selected), 24)
        results, _ = experiment.compare(selected)
        for item in results:
            with self.subTest(case=item["case"]):
                self.assertEqual(item["limbs"], item["expected"])
                self.assertEqual(item["fp64"], item["expected"])

    def test_nonzero_offset(self):
        """Check nonzero offsets against the production phase and rational oracle."""
        cases, _ = experiment.profile_cases()
        selected = [
            replace(case, phase_zero=offset)
            for case in cases
            if case.label in ("sfc/ntsc/progressive", "psx/pal/progressive")
            and case.frame == 1 and case.field_odd == 0
            for offset in (0.1, -180.0)
        ]
        self.assertEqual(len(selected), 4)
        results, _ = experiment.compare(selected)
        for item in results:
            with self.subTest(case=item["case"]):
                for key in ("fp64", "limbs"):
                    actual = Fraction.from_float(raster.float_from_bits(item[key])) % 1
                    delta = abs(actual - item["oracle"])
                    self.assertLess(float(min(delta, 1 - delta)), 2**-22)
        ntsc = next(item for item in results
                    if item["case"].label == "sfc/ntsc/progressive" and item["case"].phase_zero == 0.1)
        self.assertEqual(ntsc["expected"], 0x3eaacf13)
        self.assertEqual(ntsc["fp64"], ntsc["expected"])
        self.assertEqual(ntsc["limbs"], ntsc["expected"])

    def test_offset_near_cancellation(self):
        """Retain phase precision when a receiver offset nearly cancels it."""
        cases, _ = experiment.profile_cases()
        case = next(case for case in cases
                    if case.label == "neogeo/aes_pal/progressive"
                    and case.frame == 3338865849 and case.field_odd == 1)
        results, _ = experiment.compare(
            [replace(case, phase_zero=-29.88070297241211)], generated_profiles=True
        )
        self.assertEqual(results[0]["expected"], 0x2da4be8d)
        self.assertEqual(results[0]["limbs"], results[0]["expected"])

    def test_tiny_normal_offset(self):
        """Preserve subnormal phase results without relying on FP32 denormals."""
        cases, _ = experiment.profile_cases()
        case = next(case for case in cases if case.frame == 0 and case.numerator == 0)
        offsets = (0x00800000, 0x00800001, 0x04800000, 0x04ffffff, 0x08800000,
                   0x80800000, 0x80800001, 0x84800000)
        results, _ = experiment.compare(
            [replace(case, phase_zero=raster.float_from_bits(bits)) for bits in offsets],
            generated_profiles=True,
        )
        for item in results:
            with self.subTest(case=item["case"]):
                self.assertEqual(item["limbs"], item["expected"])
                self.assertEqual(item["fp64"], item["expected"])

    def test_full_range_normalized_offsets(self):
        """Bound circular error against the oracle and normalized FP64 contract."""
        cases, _ = experiment.profile_cases()
        selected = experiment.full_range_offset_cases(cases)
        actual, _ = experiment.compare(selected, generated_profiles=True)
        normalized = [replace(case, phase_zero=experiment.normalize_offset(case.phase_zero))
                      for case in selected]
        reference, _ = experiment.compare(normalized, generated_profiles=True)
        for item, baseline in zip(actual, reference):
            with self.subTest(case=item["case"]):
                result = Fraction.from_float(raster.float_from_bits(item["limbs"])) % 1
                fp64 = Fraction.from_float(raster.float_from_bits(baseline["fp64"])) % 1
                for expected in (item["oracle"], fp64):
                    distance = abs(result - expected)
                    self.assertLessEqual(min(distance, 1 - distance), Fraction(1, 360))

    def test_positive_offsets_keep_phase(self):
        """Older positive offsets retain their phase after bounded migration."""
        cases, _ = experiment.profile_cases()
        case = next(case for case in cases
                    if case.label == "sfc/ntsc/progressive" and case.frame == 3 and case.field_odd == 0)
        pairs = ((0.0, 0.0), (180.0, -180.0), (181.0, -179.0),
                 (270.0, -90.0), (359.0, -1.0), (360.0, 0.0))
        selected = [replace(case, phase_zero=value) for pair in pairs for value in pair]
        results, _ = experiment.compare(selected, generated_profiles=True)
        for index, pair in enumerate(pairs):
            with self.subTest(offsets=pair):
                original, migrated = results[index * 2:index * 2 + 2]
                self.assertEqual(original["oracle"], migrated["oracle"])
                self.assertEqual(Fraction.from_float(raster.float_from_bits(original["limbs"])) % 1,
                                 Fraction.from_float(raster.float_from_bits(migrated["limbs"])) % 1)

    def test_profile_phase_error_bound(self):
        """Check the one-degree limit across profile, receiver and wrap samples."""
        cases, _ = experiment.profile_cases()
        overrides, omitted = experiment.receiver_profile_cases(cases)
        seeded_receivers, seeded_omitted = experiment.seeded_receiver_cases(cases)
        self.assertFalse(omitted or seeded_omitted)
        offsets = [replace(case, phase_zero=offset)
                   for case in cases if case.frame in (1, 2**32 - 1)
                   for offset in (-180.0, -1.0, 0.1, 1.0, 180.0)]
        selected = (cases + overrides + offsets + experiment.wrap_boundary_cases(cases)
                    + experiment.seeded_offset_cases(cases) + seeded_receivers)
        results, _ = experiment.compare(selected, generated_profiles=True)
        for item in results:
            with self.subTest(case=item["case"]):
                result = Fraction.from_float(raster.float_from_bits(item["limbs"])) % 1
                fp64 = Fraction.from_float(raster.float_from_bits(item["fp64"])) % 1
                for expected in (item["oracle"], fp64):
                    distance = abs(result - expected)
                    self.assertLessEqual(min(distance, 1 - distance), Fraction(1, 360))

    def test_generated_profile_and_receiver(self):
        """Use GPU-generated field and carrier values for profile phase."""
        cases, _ = experiment.profile_cases()
        overrides, _ = experiment.receiver_profile_cases(cases)
        selected = [
            replace(case, phase_zero=0.1)
            for case in cases + overrides
            if case.label in ("sfc/ntsc/progressive", "canonical/paln/interlaced",
                              "neogeo/mvs/progressive", "pcengine/line262/progressive")
            and case.frame in (1, 2**32 - 1)
        ]
        self.assertEqual(len(selected), 48)
        results, _ = experiment.compare(
            selected, generated_profiles=True, production_api=True)
        for item in results:
            with self.subTest(case=item["case"]):
                actual = Fraction.from_float(raster.float_from_bits(item["limbs"])) % 1
                reference = Fraction.from_float(raster.float_from_bits(item["fp64"])) % 1
                for expected in (item["oracle"], reference):
                    delta = abs(actual - expected)
                    self.assertLessEqual(min(delta, 1 - delta), Fraction(1, 360))

    def test_production_profile_and_receiver_domain(self):
        """Check 32-bit modular phase across catalog fields and receiver overrides."""
        cases, _ = experiment.profile_cases()
        overrides, omitted = experiment.receiver_profile_cases(cases)
        self.assertFalse(omitted)
        selected = [
            replace(case, phase_zero=float(offset))
            for case in cases + overrides
            if case.frame in (0, 1, 3, 0xFFFFFFFF)
            for offset in (-180, -91, -1, 0, 1, 90, 179, 180)
        ]
        psx = next(case for case in cases
                   if case.label == "psx/ntsc/progressive"
                   and case.frame == 1 and case.field_odd == 0)
        selected.append(replace(psx, frame=75))
        results, _ = experiment.compare(
            selected, generated_profiles=True, production_api=True)
        for item in results:
            with self.subTest(case=item["case"]):
                actual = Fraction.from_float(raster.float_from_bits(item["limbs"])) % 1
                reference = Fraction.from_float(raster.float_from_bits(item["fp64"])) % 1
                for expected in (item["oracle"], reference):
                    delta = abs(actual - expected)
                    self.assertLessEqual(min(delta, 1 - delta), Fraction(1, 360))
        self.assertEqual(results[-1]["oracle"], 0)
        self.assertEqual(raster.float_from_bits(results[-1]["limbs"]), 0.0)

    def test_modular_multiply_overflow_boundaries(self):
        """Reduce 32-bit products correctly without overflowing intermediate sums."""
        include = raster.ROOT / "shaders" / "include"
        shader = vulkan_compute.compile_shader(
            Path("unit") / "phase-mod.comp",
            [vulkan_compute.generate_timing_include(), include],
        )
        cases = (
            (0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF),
            (0xFFFFFFFE, 0xFFFFFFFD, 0xFFFFFFFF),
            (0xFFFFFFFF, 0xFFFFFFFF, 0x80000001),
            (0xF1234567, 0xFEDCBA98, 0xFFFFFFFB),
            (0xFFFFFFFF, 0xFFFFFFFF, 1),
            (0, 0xFFFFFFFF, 17),
        )
        words = [value for case in cases for value in (*case, 0)]
        actual, _ = raster.dispatch_words(shader, words, 4)
        for index, (a, b, modulus) in enumerate(cases):
            with self.subTest(a=a, b=b, modulus=modulus):
                self.assertEqual(actual[index * 4 + 3], (a * b) % modulus)

    def test_production_phase_offset_boundaries(self):
        """Match the FP64 phase and rational oracle at supported offset endpoints."""
        cases, _ = experiment.profile_cases()
        selected = [
            replace(case, phase_zero=offset)
            for case in cases
            if case.label in ("sfc/ntsc/progressive", "psx/pal/progressive")
            and case.frame in (0, 1, 0xFFFFFFFF)
            for offset in (-180.0, 0.0, 180.0)
        ]
        results, _ = experiment.compare(
            selected, generated_profiles=True, production_api=True)
        for item in results:
            with self.subTest(case=item["case"]):
                reference = raster.float_from_bits(item["fp64"])
                actual = raster.float_from_bits(item["limbs"])
                expected = Fraction.from_float(raster.float_from_bits(item["expected"]))
                for value in (reference, actual):
                    distance = abs(Fraction.from_float(value) - expected)
                    self.assertLessEqual(min(distance, 1 - distance), Fraction(1, 360))
                reference_bin = int(math.floor(12.0 * reference + 1e-4)) % 12
                actual_bin = int(math.floor(12.0 * actual + 1e-4)) % 12
                self.assertEqual(actual_bin, reference_bin)

    def test_profile_invalid_and_mode_zero(self):
        """Compare invalid-mode and receiver handling, plus mode zero."""
        include = raster.ROOT / "shaders" / "include"
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-field-phase.comp",
            [vulkan_compute.generate_timing_include(), include],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-phase.comp",
            [vulkan_compute.generate_timing_include(), include],
        )
        raster.require_no_fp64(candidate)
        cases = [
            (0xFFFFFFFF, (-1.0, 0.0, 0.0), 0.0, None),
            (1, (3.0, 1000000.0, 0.0), 0.0, None),
            (1, (0.0, 0.0, 0.0), 0.0, None),
            (0, (-1.0, 0.0, 0.0), float("inf"), None),
            (0, (-1.0, 0.0, 0.0), float("nan"), None),
            (0, (0.0, 0.0, 0.0), 90.0, 0.25),
        ]
        words = []
        for mode, receiver, offset, _ in cases:
            words.extend((mode, raster.float_bits(240.0), 1, 0, *([0] * 9),
                          *(raster.float_bits(value) for value in receiver),
                          raster.float_bits(offset), 0))
        baseline, _ = raster.dispatch_words(reference, words, 18)
        proposed, _ = raster.dispatch_words(candidate, words, 18)
        for index, (_, _, _, expected) in enumerate(cases):
            with self.subTest(case=cases[index]):
                for values in (baseline, proposed):
                    actual = raster.float_from_bits(values[index * 18 + 17])
                    if expected is None:
                        self.assertTrue(math.isnan(actual))
                    else:
                        self.assertEqual(actual, expected)

        unsupported = [
            1, raster.float_bits(240.0), 1, 0, *([0] * 9),
            *(raster.float_bits(value) for value in (3.0, 0.0, 1.0)),
            raster.float_bits(0.0), 0,
        ]
        result, _ = raster.dispatch_words(candidate, unsupported, 18)
        self.assertTrue(math.isnan(raster.float_from_bits(result[17])))

    def test_synthetic_gcd_and_overflow(self):
        """Check a long GCD and an overflow against the real FP64 procedure."""
        include = raster.ROOT / "shaders" / "include"
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-synthetic-phase.comp",
            [vulkan_compute.generate_timing_include(), include],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-synthetic-phase.comp",
            [experiment.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        cases = [
            (6, 1, 225851433717, (3.0, 654352.0, 96162.0), 0xFFFFFFFF, True),
            (0, 1, 357954500000, (-1.0, 0.0, 0.0), 1, False),
            (501, 1, 357954500000, (-1.0, 0.0, 0.0), 1, False),
            (6, 0, 357954500000, (-1.0, 0.0, 0.0), 1, False),
            (6, 1, 0, (3.0, 0.0, 0.0), 1, False),
            (6, 1, 357954500000, (0.0, 0.0, 0.0), 1, False),
            (6, 1, 357954500000, (3.0, 1000000.0, 0.0), 1, False),
            (6, 1, 357954500000, (float("nan"), 0.0, 0.0), 1, False),
            (16777213, 16777199, 357954500000, (3.0, 0.0, 1.0), 1, False),
        ]
        words = []
        for numerator, denominator, ticks, receiver, frame, _ in cases:
            words.extend((0, 0, frame, 0, *modular.limbs(357368), *modular.limbs(357364),
                          *modular.limbs(ticks), numerator, denominator, 1,
                          *(raster.float_bits(value) for value in receiver), raster.float_bits(0.1), 0))
        baseline, _ = raster.dispatch_words(reference, words, 18)
        proposed, _ = raster.dispatch_words(candidate, words, 18)
        ratio = Fraction(365435296162, 225851433717 * 6)
        oracle_case = experiment.Case("synthetic", 0, 1, 0xFFFFFFFF, 0, 357368, 357364,
                                      ratio.numerator, ratio.denominator, True, phase_zero=0.1)
        expected = experiment.fraction_float_bits(experiment.oracle(oracle_case))
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                for values in (baseline, proposed):
                    actual = values[index * 18 + 17]
                    if case[-1]:
                        self.assertEqual(actual, expected)
                    else:
                        self.assertTrue(math.isnan(raster.float_from_bits(actual)))

    def test_signed_zero_consumers(self):
        """Check production modulation and trace helpers with both zero signs."""
        shader = vulkan_compute.compile_shader(
            Path("integration") / "phase-zero-consumers.comp",
            [raster.ROOT / "shaders" / "include"],
        )
        words = []
        for fsc in (0.0, 3579545.0):
            for index in (0.0, 1.0, 1364.0, 1000000.0):
                for phase in (0x00000000, 0x80000000):
                    words.extend((raster.float_bits(index), raster.float_bits(fsc),
                                  raster.float_bits(32000000.0), phase, *([0] * 7)))
        actual, _ = raster.dispatch_words(shader, words, 11)
        for pair in range(len(words) // 22):
            positive = actual[pair * 22 + 4:pair * 22 + 11]
            negative = actual[pair * 22 + 15:pair * 22 + 22]
            for index, (plus, minus) in enumerate(zip(positive, negative)):
                with self.subTest(pair=pair, output=index):
                    plus_value, minus_value = raster.float_from_bits(plus), raster.float_from_bits(minus)
                    self.assertTrue(math.isfinite(plus_value) and math.isfinite(minus_value))
                    self.assertEqual(plus_value, minus_value)
            if pair < 4:
                self.assertEqual([raster.float_from_bits(value) for value in positive[:6]],
                                 [0.5, 0.0, 0.5, 0.0, 0.0, 0.0])

    def test_phase_endpoint_consumers(self):
        """A full-cycle phase and zero must produce identical consumer results."""
        shader = vulkan_compute.compile_shader(
            Path("integration") / "phase-zero-consumers.comp",
            [raster.ROOT / "shaders" / "include"],
        )
        words = []
        for fsc in (0.0, 3579545.0):
            for index in (0.0, 1.0, 1364.0, 1000000.0):
                for phase in (0.0, 1.0):
                    words.extend((raster.float_bits(index), raster.float_bits(fsc),
                                  raster.float_bits(32000000.0), raster.float_bits(phase), *([0] * 7)))
        actual, _ = raster.dispatch_words(shader, words, 11)
        for pair in range(len(words) // 22):
            zero = actual[pair * 22 + 4:pair * 22 + 11]
            one = actual[pair * 22 + 15:pair * 22 + 22]
            for index, (first, second) in enumerate(zip(zero, one)):
                with self.subTest(pair=pair, output=index):
                    self.assertTrue(math.isfinite(raster.float_from_bits(first)))
                    self.assertEqual(raster.float_from_bits(first), raster.float_from_bits(second))


if __name__ == "__main__":
    unittest.main()
