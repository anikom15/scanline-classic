"""GPU regressions for experimental profile-derived width production."""

import math
import os
import random
import struct
from fractions import Fraction
from pathlib import Path
import unittest

from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as experiment
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64WidthTests(unittest.TestCase):
    """Compare production FP64 with direct double-free producer/consumer paths."""

    def test_scalar_width_promotion_and_overflow(self):
        """Promote supported rates exactly and reject finite intermediate overflow."""
        cases = [(mode, rate) for mode in range(len(experiment.profiles()))
                 for rate in (0.0, 0.1, 16.0, 32.0, 300.0)]
        cases.append((1, 1.0e30))
        includes = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        geometry_shader = vulkan_compute.compile_shader(Path("integration") / "adjusted-width.comp", includes)
        width_shader = vulkan_compute.compile_shader(Path("integration") / "pseudo64-width-producer.comp", includes)
        geometry_words = [word for mode, rate in cases
                          for word in (mode, raster.float_bits(rate), 0, 0)]
        width_words = [word for mode, rate in cases
                       for word in (mode, raster.float_bits(rate), 0, 0, 0, 0)]
        geometry, _ = raster.dispatch_words(geometry_shader, geometry_words, 4)
        widths, _ = raster.dispatch_words(width_shader, width_words, 6)
        for index, (_, rate) in enumerate(cases):
            scalar = raster.float_from_bits(geometry[index * 4 + 2])
            value = struct.unpack("<d", struct.pack("<2I", *widths[index * 6 + 4:index * 6 + 6]))[0]
            if rate == 1.0e30:
                self.assertTrue(math.isnan(scalar) and math.isnan(value))
                self.assertTrue(math.isnan(raster.float_from_bits(geometry[index * 4 + 3])))
            else:
                self.assertTrue(math.isfinite(scalar) and scalar >= 1.0)
                self.assertEqual(value, scalar)

    def test_production_adjusted_sample_geometry(self):
        """Check fixed, selectable, fallback, and invalid profile geometry."""
        cases = [(mode, rate) for mode in range(len(experiment.profiles()))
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

    def test_working_width_priority_controls(self):
        """Compare real-preset widths with named lower-priority controls."""
        cases = [(23, 0.0), (23, 25.0), (23, 32.0), (13, 32.0)]
        words = [word for mode, rate in cases
                 for word in (mode, raster.float_bits(rate), *([0] * 8))]
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "control-working-width-priorities.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        values, device = raster.dispatch_words(control, words, 10)
        selected = [experiment.Case(mode, raster.float_bits(rate), 0, False, 0)
                    for mode, rate in cases]
        reference, reference_device = experiment.run_reference(selected)
        candidate, candidate_device = experiment.run_candidate(selected)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, reference_device)
        self.assertEqual(device, candidate_device)
        for index, case in enumerate(selected):
            output = values[index * 10:index * 10 + 10]
            expected = raster.double_bits(experiment.oracle(case))
            self.assertEqual(output[2] | output[3] << 32, expected, cases[index])
            self.assertEqual(reference[index * 14 + 5] | reference[index * 14 + 6] << 32, expected)
            self.assertEqual(candidate[index * 14 + 5] | candidate[index * 14 + 6] << 32, expected)

        fallback, vga, pc_engine = (values[index * 10:index * 10 + 10] for index in range(3))
        self.assertEqual(fallback[2] | fallback[3] << 32, raster.double_bits(1365.0))
        self.assertNotEqual(vga[2:4], pc_engine[2:4])
        self.assertEqual(pc_engine[2] | pc_engine[3] << 32, 0x409fc71cb57a7aff)
        self.assertEqual(pc_engine[4] | pc_engine[5] << 32, 0x409fc71cb57a7b00)
        self.assertEqual(pc_engine[6], 0x44fe38e5)
        self.assertEqual(raster.float_bits(experiment.oracle(selected[2])), 0x44fe38e6)
        self.assertEqual(pc_engine[7] | pc_engine[8] << 32, 0x409fc71cb57a7b00)
        ratio = Fraction(1365 * 32000000, 21477270)
        self.assertEqual(ratio, Fraction(1456000000, 715909))
        self.assertNotEqual(ratio, Fraction.from_float(experiment.oracle(selected[2])))
        self.assertEqual(Fraction.from_float(experiment.oracle(selected[2])).numerator.bit_length(), 53)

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

    def test_compensated_working_width_control(self):
        """Check a split-clock compensated quotient against real profile widths."""
        cases = [(5, 32.0), (23, 32.0)]
        words = [word for mode, rate in cases
                 for word in (mode, raster.float_bits(rate), 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "control-working-width-compensated.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, device = raster.dispatch_words(shader, words, 5)
        self.assertIn("Vulkan GPU", device)
        results = []
        for index, (mode, rate) in enumerate(cases):
            terms = (raster.float_from_bits(word) for word in actual[index * 5 + 2:index * 5 + 5])
            exact_sum = sum((Fraction.from_float(term) for term in terms), Fraction())
            expected = experiment.oracle(experiment.Case(mode, raster.float_bits(rate), 0, False, 0))
            results.append((raster.double_bits(float(exact_sum)), raster.double_bits(expected)))
        self.assertEqual(results[0], (0x409fc84dd9a05866, 0x409fc84dd9a0585c))
        self.assertEqual(results[1][0], results[1][1])

    def test_working_width_unquantized_rate(self):
        """Check distinct representable rates between VGA menu steps."""
        rates = (raster.float_bits(25.0), raster.float_bits(25.0) + 1)
        cases = [experiment.Case(23, rate, 0, False, 0) for rate in rates]
        words, device = experiment.run_reference(cases)
        candidate, other_device = experiment.run_candidate(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, other_device)
        outputs = []
        for index, case in enumerate(cases):
            expected = raster.double_bits(experiment.oracle(case))
            self.assertEqual(words[index * 14 + 5] | words[index * 14 + 6] << 32, expected)
            self.assertEqual(candidate[index * 14 + 5] | candidate[index * 14 + 6] << 32, expected)
            outputs.append(expected)
        self.assertNotEqual(*outputs)

    def test_adjusted_fp32_width_rate_error(self):
        """Bound implied-rate error for fixed and shipped VGA sample rates."""
        rates = [raster.float_bits(step / 10) for step in range(1, 3001)]
        rates.extend((raster.float_bits(25.0) - 1, raster.float_bits(25.0) + 1))
        cases = [(mode, raster.float_bits(rate))
                 for mode in range(len(experiment.profiles())) for rate in (16.0, 32.0)]
        cases.extend((mode, rate) for mode in (*range(11, 19), 22, 23) for rate in rates)
        rng = random.Random(42055)
        cases.extend((rng.choice((*range(11, 19), 22, 23)), raster.float_bits(rng.uniform(0.016, 300.0)))
                     for _ in range(1024))
        cases.extend((mode, raster.float_bits(0.001)) for mode in range(len(experiment.profiles())))
        cases.extend((mode, 0) for mode in (0, 1, 23))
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
        for mode in range(len(experiment.profiles())):
            output = raster.float_from_bits(actual[mode * 8 + 2])
            working = raster.float_from_bits(actual[mode * 8 + 6])
            self.assertEqual(output, working * 0.5)
        self.assertLess(float(largest_adjustment), 0.0000005)
        self.assertLess(float(largest_rate_rounding), 0.0000005)

    def test_precomputed_fp32_width_rate_error(self):
        """Check generated fixed widths and their effective rates on the GPU."""
        cases = [(mode, rate) for mode in range(len(experiment.profiles())) for rate in (16.0, 32.0)]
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
        for mode in range(len(experiment.profiles())):
            output = raster.float_from_bits(actual[mode * 8 + 2])
            working = raster.float_from_bits(actual[mode * 8 + 6])
            self.assertEqual(output, working * 0.5)
        canonical = experiment.Case(7, raster.float_bits(32.0), 0, False, 0)
        old_width = experiment.oracle(canonical)
        adjusted_width = raster.float_from_bits(actual[(7 * 2 + 1) * 4 + 2])
        self.assertEqual((math.ceil(261 * old_width), math.ceil(261 * adjusted_width)),
                         (530816, 530817))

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
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-width-pack.comp", [experiment.generated_width_include()]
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
