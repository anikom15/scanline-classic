"""Vulkan checks of production resampling and precomputation arithmetic."""

from fractions import Fraction
import math
import os
from pathlib import Path
import random
import struct
import unittest

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import consumer_precision
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanConsumerPrecisionTests(unittest.TestCase):
    """Compare production expressions and functions with independent rounding."""

    def test_profile_sampling_and_precomputation(self):
        """Check floor, fraction, nearest sample, sync offset and field length."""
        cases = consumer_precision.cases()
        results, device = consumer_precision.compare(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(len(results), len(cases))
        for case, actual, _, expected in results:
            with self.subTest(case=case):
                self.assertEqual(actual, expected)

    def test_float_control_loses_discrete_and_deskew_precision(self):
        """Keep independently derived counterexamples for float narrowing."""
        cases = consumer_precision.cases()
        selected = [
            next(case for case in cases if case.label == "mode=0,rate=0.001,line=17"
                 and case.family == 0 and case.x == 0 and case.shift == -(2**-20)),
            next(case for case in cases if case.label == "mode=0,rate=0.001,line=0"
                 and case.family == 0 and case.x == 0 and case.shift == raster.float_from_bits(0x3effffff)),
            next(case for case in cases if case.label == "mode=0,rate=13.5,line=119"
                 and case.family == 0 and case.x == 0 and case.shift == 0),
            next(case for case in cases if case.label == "seed=42031,length-boundary"),
        ]
        results, _ = consumer_precision.compare(selected)
        for index, (_, actual, narrowed, expected) in enumerate(results):
            self.assertEqual(actual, expected)
            self.assertNotEqual(actual[(0, 2, 3, 4)[index]], narrowed[(0, 2, 3, 4)[index]])

    def test_half_rate_does_not_cancel_fp64_rounding(self):
        """A mathematically exact 2:1 ratio can straddle a sample boundary."""
        case = next(case for case in consumer_precision.cases()
                    if case.label == "mode=1,rate=13.5,line=234"
                    and case.family == 0 and case.x == 1 and case.shift == 0)
        [(case, actual, _, expected)], _ = consumer_precision.compare([case])
        self.assertEqual(actual, expected)
        self.assertEqual(raster.float_from_bits(actual[0]), 200627.0)
        self.assertEqual(2 * (case.start + case.x), 200628.0)

    def test_profile_width_to_bounded_field_length(self):
        """Feed profile-derived width to the FP64-free field-length candidate."""
        rates = [raster.float_bits(value) for value in (0.0, -0.0, 0.001, 13.5, 32.0, 54.0)]
        rates.append(0x4290480f)
        cases = [(mode, rate, height)
                 for mode in range(len(width.profiles())) for rate in rates
                 for height in (1, 240, 262, 313)]
        words = [word for mode, rate, height in cases
                 for word in (mode, rate, raster.float_bits(height), 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-consumer-length.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-length.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        proposed, other = raster.dispatch_words(candidate, words, 5)
        self.assertEqual(device, other)
        for index, (mode, rate, height) in enumerate(cases):
            with self.subTest(mode=mode, rate=hex(rate), height=height):
                working = width.oracle(width.Case(mode, rate, 0, False, 0))
                output_width = max(1.0, working * 0.5)
                expected_length = math.ceil(consumer_precision.f64(Fraction.from_float(output_width) * height))
                self.assertEqual(actual[index * 5 + 3], raster.float_bits(expected_length))
                self.assertEqual(proposed[index * 5 + 3], expected_length)
                self.assertEqual(proposed[index * 5 + 4], actual[index * 5 + 4])

    def test_field_length_candidate_rejects_unsupported_inputs(self):
        """Reject invalid modes, sub-kHz rates and unrepresentable endpoints."""
        valid = (1, raster.float_bits(32), raster.float_bits(240))
        cases = [
            (0xffffffff, valid[1], valid[2]),
            (valid[0], 1, valid[2]),
            (valid[0], 0x80000001, valid[2]),
            (valid[0], raster.float_bits(0.0009), valid[2]),
            (valid[0], 0x7f800000, valid[2]),
            (valid[0], 0x7fc00000, valid[2]),
            (valid[0], valid[1], raster.float_bits(0)),
            (valid[0], valid[1], raster.float_bits(1.5)),
            (valid[0], valid[1], raster.float_bits(2**24)),
            (valid[0], valid[1], raster.float_bits(2**23)),
        ]
        words = [word for case in cases for word in (*case, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-length.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 5)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 5 + 3:index * 5 + 5], [0xffffffff, 0xffffffff])

    def test_bounded_physical_deskew(self):
        """Match separately rounded physical starts and their signed residuals."""
        cases, _ = consumer_precision.deskew_cases(random_count=256)
        results, device = consumer_precision.compare_deskew(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertGreater(len(cases), 500)
        for case, actual, proposed in results:
            expected = raster.double_bits(case.physical)
            offset = consumer_precision.f64(Fraction.from_float(case.physical) - case.stored)
            expected_words = (expected & 0xffffffff, expected >> 32, raster.float_bits(offset))
            with self.subTest(case=case):
                self.assertEqual(actual, expected_words)
                self.assertEqual(proposed, expected_words)

    def test_deskew_below_one_rounding(self):
        """Check sub-unit physical starts at binary32 midpoint neighborhoods."""
        selected = set()
        for clocks, nominal in ((1, 2), (1, 3), (1, 2**24 - 1), (2**23 - 1, 2**23)):
            for physical in (1 / (2**24 - 1), 2**-23, 0.125, 0.25, 0.5, 0.75, 1.0,
                             0.25 + 2**-25, 0.25 + 3 * 2**-25):
                nearest = float(Fraction.from_float(physical) * nominal / clocks)
                for value in (math.nextafter(nearest, -math.inf), nearest, math.nextafter(nearest, math.inf)):
                    if 1.0 <= value <= 2**31:
                        product = consumer_precision.f64(Fraction.from_float(value) * clocks)
                        actual = consumer_precision.f64(Fraction.from_float(product) / nominal)
                        if 0 < actual <= 1:
                            selected.add(consumer_precision.DeskewCase(
                                raster.double_bits(value), clocks, nominal, math.ceil(actual), actual))
        midpoint_cases = []
        for multiplier, delta in ((3, -2**-55), (5, 2**-55)):
            physical = multiplier * 2**-25 + delta
            nominal = 2**24 - 1
            value = float(Fraction.from_float(physical) * nominal)
            actual = consumer_precision.f64(Fraction.from_float(value) / nominal)
            case = consumer_precision.DeskewCase(raster.double_bits(value), 1, nominal, 1, actual)
            selected.add(case)
            midpoint_cases.append(case)
        rng = random.Random(9207)
        for _ in range(1024):
            nominal = rng.randrange(2, 2**24)
            clocks = rng.randrange(1, nominal)
            value = 1.0 + rng.random() * (nominal / clocks - 1.0)
            product = consumer_precision.f64(Fraction.from_float(value) * clocks)
            actual = consumer_precision.f64(Fraction.from_float(product) / nominal)
            if 0 < actual < 1:
                selected.add(consumer_precision.DeskewCase(
                    raster.double_bits(value), clocks, nominal, 1, actual))
        self.assertGreaterEqual(len(selected), 1000)
        results, _ = consumer_precision.compare_deskew(sorted(selected, key=lambda case: (
            case.width_bits, case.clocks, case.nominal)))
        for case, actual, proposed in results:
            bits = raster.double_bits(case.physical)
            residual = consumer_precision.f64(Fraction.from_float(case.physical) - case.stored)
            expected = (bits & 0xffffffff, bits >> 32, raster.float_bits(residual))
            with self.subTest(case=case):
                self.assertEqual(actual, expected)
                self.assertEqual(proposed, expected)
        self.assertLess(midpoint_cases[0].physical, 3 * 2**-25)
        self.assertGreater(midpoint_cases[1].physical, 5 * 2**-25)
        for case in midpoint_cases:
            residual = consumer_precision.f64(Fraction.from_float(case.physical) - 1)
            self.assertEqual(raster.float_bits(residual), 0xbf7ffffe)

    def test_deskew_rejects_unsupported_inputs(self):
        """Reject invalid domains rather than approximating their residuals."""
        one = raster.double_bits(1.0)
        cases = [(one, 1, 0, 0), (one, 1, 2, 0), (one, 1, 1, 0),
                 (one, 0, 1, 1), (one, 2**24, 1, 0), (one, 1, 2**24, 0),
                 (raster.double_bits(0.5), 1, 1, 1),
                 (raster.double_bits(float("inf")), 1, 1, 1)]
        words = [word for bits, clocks, nominal, stored in cases
                 for word in (bits & 0xffffffff, bits >> 32, clocks, nominal, stored, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-consumer-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 8)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 8 + 5:index * 8 + 8], [0xffffffff] * 3)

    def test_profile_geometry_drives_physical_deskew(self):
        """Feed GPU-produced widths and raster descriptors directly to deskew."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        words = [word for mode, rate, height, frame, field, line in cases
                 for word in (mode, rate, raster.float_bits(height), frame, raster.float_bits(field),
                              line, 0xdeadbeef, 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-deskew.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, other)
        supported = unsupported = 0
        for index, (key, case) in enumerate(cases.items()):
            mode, rate, _, _, _, line = key
            nominal = int(raster.float_from_bits(width.profiles()[mode][1]))
            clocks = line * nominal if mode == 0 else case.clocks[0]
            working = width.oracle(width.Case(mode, rate, 0, False, 0))
            output_width = max(1.0, working * 0.5)
            product = consumer_precision.f64(Fraction.from_float(output_width) * clocks)
            physical = consumer_precision.f64(Fraction.from_float(product) / nominal)
            stored = math.ceil(physical)
            offset = consumer_precision.f64(Fraction.from_float(physical) - stored)
            expected = [clocks, stored, raster.float_bits(offset)]
            with self.subTest(case=key):
                self.assertEqual(actual[index * 9 + 6:index * 9 + 9], expected)
                if stored >= 2**24:
                    unsupported += 1
                    self.assertEqual(proposed[index * 9 + 6:index * 9 + 9], [0xffffffff] * 3)
                else:
                    supported += 1
                    self.assertEqual(proposed[index * 9 + 6:index * 9 + 9], expected)
        self.assertGreater(supported, 1000)
        self.assertEqual(supported + unsupported, len(cases))

    def test_profile_deskew_rejects_unsupported_inputs(self):
        """Do not return valid-looking offsets for invalid profile inputs."""
        valid = [1, raster.float_bits(32), raster.float_bits(240), 0, raster.float_bits(0), 0]
        cases = []
        for index, value in ((0, 0xffffffff), (1, 1), (1, 0x80000001),
                             (1, raster.float_bits(1e12)), (2, 0),
                             (4, 0x7fc00000), (5, 2**24)):
            case = valid.copy()
            case[index] = value
            cases.append(case)
        words = [word for case in cases for word in (*case, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 9)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 9 + 6:index * 9 + 9], [0xffffffff] * 3)

    def test_profile_clamp_windows(self):
        """Compare profile-derived clamp windows with independently rounded arithmetic."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        records = []
        for case in cases.values():
            nominal = raster.float_from_bits(width.profiles()[case.mode][1])
            windows = ((0.0, 1.0), (2**-20, 2**-20), (0.09375, 0.09375),
                       (3.25, 79.5), (95.5, 85.25),
                       (0.0, nominal + 100.5), (nominal / 7.0, nominal / 3.0))
            for first, end in windows:
                first = raster.float_from_bits(raster.float_bits(first))
                end = raster.float_from_bits(raster.float_bits(end))
                records.append((case, first, end))
        words = [word for case, first, end in records
                 for word in (case.mode, case.rate, raster.float_bits(case.height), case.frame,
                              raster.float_bits(case.field_odd), case.line, raster.float_bits(first),
                              raster.float_bits(end), 0xdeadbeef, 0xdeadbeef, 0xdeadbeef)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        for index, (case, first, end) in enumerate(records):
            nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
            clocks = case.line * nominal if case.mode == 0 else case.clocks[0]
            start_product = consumer_precision.f64(Fraction.from_float(case.width) * clocks)
            start = consumer_precision.f64(Fraction.from_float(start_product) / nominal)
            bounds = []
            for endpoint in (first, end):
                product = consumer_precision.f64(Fraction.from_float(case.width) * Fraction.from_float(endpoint))
                offset = consumer_precision.f64(Fraction.from_float(product) / nominal)
                bounds.append(math.ceil(consumer_precision.f64(Fraction.from_float(start)
                                                               + Fraction.from_float(offset))))
            low = max(case.bounds[0], bounds[0])
            high = min(case.bounds[1], bounds[1])
            expected = [raster.float_bits(low), raster.float_bits(high), int(high > low)]
            with self.subTest(case=case.label, line=case.line, first=first, end=end):
                if case.mode == 0 and case.rate == raster.float_bits(32) and case.line == 1 \
                        and first == end == 0.09375:
                    combined_product = consumer_precision.f64(
                        (Fraction(clocks) + Fraction.from_float(first)) * Fraction.from_float(case.width))
                    combined = math.ceil(consumer_precision.f64(Fraction.from_float(combined_product) / nominal))
                    self.assertEqual((low, combined), (2035, 2034))
                self.assertEqual(actual[index * 11 + 8:index * 11 + 11], expected)
                self.assertEqual(proposed[index * 11 + 8:index * 11 + 11], expected)

    def test_profile_clamp_rejects_unsupported_inputs(self):
        """Reject invalid endpoints, geometry, rates, and out-of-range boundaries."""
        valid = [1, raster.float_bits(32), raster.float_bits(240), 0, 0, 1,
                 raster.float_bits(3.25), raster.float_bits(79.5)]
        cases = []
        for index, value in ((0, 0xffffffff), (1, 1), (1, 0x7f800000),
                             (2, 0), (4, 0x7fc00000), (5, 2**24),
                             (6, raster.float_bits(-1)), (6, 1),
                             (6, raster.float_bits(2**-21)), (6, 0x7fc00000),
                             (7, raster.float_bits(2**24)), (7, 0x7f800000),
                             (7, raster.float_bits(16777215))):
            case = valid.copy()
            case[index] = value
            cases.append(case)
        words = [word for case in cases for word in (*case, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 11)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(actual[index * 11 + 8:index * 11 + 11], [0xffffffff] * 3)

    def test_profile_clamp_window_generation_and_validity(self):
        """Compare generated current/previous clamp windows and the production validity decision."""
        selected, _ = geometry.cases()
        cases = {}
        for case in selected:
            key = (case.mode, case.rate, case.height, case.frame, case.field_odd, case.line)
            cases.setdefault(key, case)
        records = []
        for case in cases.values():
            nominal = raster.float_from_bits(width.profiles()[case.mode][1])
            for tracks, sync_measurement in ((0.0, 0), (1.0, 0), (0.0, 1), (1.0, 1)):
                for data_length in (16777215.0, float(max(1, case.bounds[0] + 1))):
                    records.append((
                        case, tracks, sync_measurement, raster.float_bits(data_length),
                        raster.float_bits(nominal * 0.2), raster.float_bits(5.0),
                        raster.float_bits(220.0), raster.float_bits(nominal * 0.07),
                        raster.float_bits(nominal * 0.45), raster.float_bits(nominal * 0.2),
                        raster.float_bits(nominal * 0.005), 3, int(nominal) % 3,
                    ))
        words = []
        for (case, tracks, measurement, data_length, active_left, top, active_height, sync,
             porch, maximum, guard, factor, phase) in records:
            words.extend((case.mode, case.rate, raster.float_bits(case.height), case.frame,
                          raster.float_bits(case.field_odd), case.line, data_length, active_left,
                          raster.float_bits(tracks), top, active_height, sync, porch, maximum, guard,
                          factor, phase, measurement, *([0xdeadbeef] * 9)))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp-reference.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp-reference.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 27)
        proposed, other = raster.dispatch_words(candidate, words, 27)
        self.assertEqual(device, other)
        matched_valid = rejected = 0
        for index, record in enumerate(records):
            expected = actual[index * 27 + 18:index * 27 + 27]
            got = proposed[index * 27 + 18:index * 27 + 27]
            with self.subTest(case=(record[0].label, record[0].line, record[1:3])):
                self.assertEqual(got, expected)
            if expected[-1]:
                matched_valid += 1
            else:
                rejected += 1
        self.assertGreater(matched_valid, 1000)
        self.assertGreater(rejected, 0)

    def test_clamp_sample_selection_and_texture_reads(self):
        """Compare actual production and candidate taps on a generated RGBA32F source image."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-clamp-texture.frag",
            [raster.ROOT / "shaders" / "include", width.generated_width_include(),
             geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        words = []
        for sample in range(11):
            values = (float(sample + 1) / 16.0, float(sample * sample) / 64.0,
                      float(10 - sample) / 8.0, 1.0)
            words.extend(raster.float_bits(value) for value in values)
        counts = (1.0, 2.0, 3.0, 4.0, 8.0)
        for case in range(11):
            words.extend((case * 137, raster.float_bits(float(4 + case % 4)),
                          raster.float_bits(counts[case % len(counts)]), case % 5))
        data = struct.pack("<88I", *words)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, buffer_words=88)
        proposed, _ = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, buffer_words=88)
        self.assertEqual(len(actual), 11 * 4 * 4)
        self.assertEqual(proposed, actual)

    def test_profile_display_nearest_sampling(self):
        """Compare profile-derived production display selection and real texture reads."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-display-sampling.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-display-sampling.frag",
            [raster.ROOT / "shaders" / "include", width.generated_width_include(),
             geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        modes = (0, 1, 5, 6, 11, 19, 22, 23, 3, 13, 20)
        rates = (13.5, 54.0, 32.0, 13.5, 54.0, 13.5, 32.0, 54.0, 32.0, 54.0, 13.5)
        words = []
        for sample in range(11):
            values = (float(sample + 1) / 16.0, float(sample * sample) / 64.0,
                      float(10 - sample) / 8.0, 1.0)
            words.extend(raster.float_bits(value) for value in values)
        for output_x, (mode, rate) in enumerate(zip(modes, rates)):
            words.extend((mode, raster.float_bits(rate), output_x, 0xdeadbeef))
        data = struct.pack("<88I", *words)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, buffer_words=88)
        proposed, _ = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, buffer_words=88)
        self.assertEqual(proposed, actual)
        sampled_indices = struct.unpack("<44f", actual)[3::4]
        self.assertEqual(sampled_indices[0], 0.0)
        self.assertGreaterEqual(len(set(sampled_indices)), 6)


if __name__ == "__main__":
    unittest.main()
