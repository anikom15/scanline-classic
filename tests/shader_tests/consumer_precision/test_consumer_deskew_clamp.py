"""Check deskew and clamp geometry and sampling."""

from fractions import Fraction
import math
import os
from pathlib import Path
import random
import struct
import unittest
import json

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import consumer_precision
from harness import presentation_filter
from harness.quiet import report
from harness import timing_texture
from harness import vulkan_compute

from shader_tests.consumer_precision.support import (
    _all_preset_presentation_cases,
    _clamp_nonuniform_subminimum,
)

# Preset files whose PCE clamp windows the physical-porch test checks.
_PCE_CV_PRESET_NAMES = frozenset({"consumer/pce-cv.json", "professional/pce-cv.json"})


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanDeskewClampPrecisionTests(unittest.TestCase):
    """Check deskew and clamp geometry and sampling."""

    def test_preset_bounded_offset_deskew_sampling(self):
        """Check deskew decisions against an independently rounded reference."""
        presets = _all_preset_presentation_cases()
        selected = [
            ("professional/psx-rgb.json", 5, 240, 0, 0, 0, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 55, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 73, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 255, 16.0, False),
            ("professional/psx-rgb.json", 5, 240, 0, 0, 262, 16.0, False),
            ("professional/sfc-rgb.json", 1, 224, 0, 1, 260, 16.0, False),
            ("computer/pckd863g.json", 23, 242, 0, 0, 233, 25.0, True),
            ("computer/teradrive.json", 11, 224, 0, 0, 233, 30.0, True),
        ]
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        words = []
        for preset, mode, height, frame, field, line, rate, vga in selected:
            self.assertTrue(any(case[0] == preset and case[8] == mode and case[3][1] == height
                                for case in presets), (preset, mode, height))
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + field) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {item["line"]: item["clocks"] for item in profile.get("line_overrides", [])
                         if item["scan"] == scan and item["field"] == parity}
            clocks = sum(overrides.get(index + 1, pair["odd" if index % 2 == 0 else "even"])
                         for index in range(line))
            for lane in range(4):
                records.append((preset, mode, line, lane, nominal, clocks))
                words.extend((mode, raster.float_bits(float(height)), frame, raster.float_bits(float(field)),
                              line, raster.float_bits(rate), int(vga), lane, 0, *([0] * 15)))
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-deskew-offset.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include",
             raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(shader)
        geometry_words, device = raster.dispatch_words(shader, words, 24)
        for index, record in enumerate(records):
            _, _, _, _, nominal, clocks = record
            base = index * 24
            self.assertEqual(geometry_words[base + 9], raster.float_bits(float(clocks)), record)
            stored = raster.float_from_bits(geometry_words[base + 10])
            output_width = raster.float_from_bits(geometry_words[base + 11])
            product = float(Fraction(clocks) * Fraction.from_float(output_width))
            physical = float(Fraction.from_float(product) / nominal)
            self.assertEqual(stored, math.ceil(physical), record)
            words[base + 8] = raster.float_bits(float(Fraction.from_float(physical) - int(stored)))
        actual, other = raster.dispatch_words(shader, words, 24)
        self.assertEqual(device, other)
        for index, record in enumerate(records):
            base = index * 24
            with self.subTest(case=record):
                self.assertEqual(actual[base + 14:base + 16], actual[base + 19:base + 21])
                self.assertEqual(actual[base + 14], 1)
                if actual[base + 15]:
                    self.assertEqual(actual[base + 16:base + 18], actual[base + 21:base + 23])
                    self.assertLessEqual(abs(raster.float_from_bits(actual[base + 18])
                                             - raster.float_from_bits(actual[base + 23])), 2**-20)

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
                self.assertEqual(actual[:2], expected_words[:2])
                actual_offset = raster.float_from_bits(actual[2])
                proposed_offset = raster.float_from_bits(proposed[2])
                self.assertLessEqual(abs(actual_offset - offset), 2**-20)
                self.assertLessEqual(abs(proposed_offset - offset), 2**-20)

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
                self.assertEqual(actual[:2], expected[:2])
                actual_residual = raster.float_from_bits(actual[2])
                proposed_residual = raster.float_from_bits(proposed[2])
                self.assertLessEqual(abs(actual_residual - residual), 2**-20)
                self.assertLessEqual(abs(proposed_residual - residual), 2**-20)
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
                              line, 0xdeadbeef, 0xdeadbeef, 0xdeadbeef, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-deskew.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 10)
        candidate_words = list(words)
        for index in range(len(cases)):
            candidate_words[index * 10 + 9] = actual[index * 10 + 9]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 10)
        self.assertEqual(device, other)
        supported = unsupported = 0
        for index, (key, case) in enumerate(cases.items()):
            mode, rate, _, _, _, line = key
            nominal = int(raster.float_from_bits(width.profiles()[mode][1]))
            clocks = line * nominal if mode == 0 else case.clocks[0]
            output_width = raster.float_from_bits(actual[index * 10 + 9])
            product = consumer_precision.f64(Fraction.from_float(output_width) * clocks)
            physical = consumer_precision.f64(Fraction.from_float(product) / nominal)
            stored = math.ceil(physical)
            offset = consumer_precision.f64(Fraction.from_float(physical) - stored)
            expected = [clocks, stored, raster.float_bits(offset)]
            with self.subTest(case=key):
                actual_result = actual[index * 10 + 6:index * 10 + 9]
                self.assertEqual(actual_result[:2], expected[:2])
                if stored >= 2**24:
                    unsupported += 1
                    self.assertTrue(math.isnan(raster.float_from_bits(actual_result[2])))
                    self.assertEqual(proposed[index * 10 + 6:index * 10 + 9], [0xffffffff] * 3)
                else:
                    supported += 1
                    proposed_result = proposed[index * 10 + 6:index * 10 + 9]
                    self.assertEqual(proposed_result[:2], expected[:2])
                    proposed_offset = raster.float_from_bits(proposed_result[2])
                    self.assertLessEqual(abs(proposed_offset - offset), 2**-20)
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
        words = [word for case in cases for word in
                 (*case, 0, 0, 0, raster.float_bits(1e12 if case[1] == raster.float_bits(1e12) else 1.0))]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-deskew.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 10)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 10 + 6:index * 10 + 9], [0xffffffff] * 3)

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
                              raster.float_bits(end), 0xdeadbeef, 0xdeadbeef, 0xdeadbeef, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 12)
        candidate_words = list(words)
        for index in range(len(records)):
            candidate_words[index * 12 + 11] = actual[index * 12 + 11]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 12)
        self.assertEqual(device, other)
        for index, (case, first, end) in enumerate(records):
            nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
            clocks = case.line * nominal if case.mode == 0 else case.clocks[0]
            adjusted_width = raster.float_from_bits(actual[index * 12 + 11])
            start_product = consumer_precision.f64(Fraction.from_float(adjusted_width) * clocks)
            start = consumer_precision.f64(Fraction.from_float(start_product) / nominal)
            bounds = []
            for endpoint in (first, end):
                product = consumer_precision.f64(Fraction.from_float(adjusted_width) * Fraction.from_float(endpoint))
                offset = consumer_precision.f64(Fraction.from_float(product) / nominal)
                bounds.append(math.ceil(consumer_precision.f64(Fraction.from_float(start)
                                                               + Fraction.from_float(offset))))
            denominator = 1 if case.mode == 0 else nominal
            range_bounds = [math.ceil(consumer_precision.f64(Fraction.from_float(consumer_precision.f64(
                Fraction.from_float(adjusted_width) * clock)) / denominator)) for clock in case.clocks]
            low = max(range_bounds[0], bounds[0])
            high = min(range_bounds[1], bounds[1])
            expected = [raster.float_bits(low), raster.float_bits(high), int(high > low)]
            with self.subTest(case=case.label, line=case.line, first=first, end=end):
                proposed_window = proposed[index * 12 + 8:index * 12 + 11]
                if proposed_window[2] == 0xffffffff:
                    self.assertEqual(proposed_window, [0xffffffff] * 3)
                else:
                    self.assertIn(proposed_window[2], (0, 1))
                    if proposed_window[2]:
                        proposed_low = raster.float_from_bits(proposed_window[0])
                        proposed_high = raster.float_from_bits(proposed_window[1])
                        self.assertLess(proposed_low, proposed_high)
                result = actual[index * 12 + 8:index * 12 + 11]
                if _clamp_nonuniform_subminimum(case, adjusted_width):
                    self.assertTrue(all(math.isnan(raster.float_from_bits(bits)) for bits in result[:2]))
                    self.assertEqual(result[2], 0)
                else:
                    if result[2]:
                        result_low = raster.float_from_bits(result[0])
                        result_high = raster.float_from_bits(result[1])
                        self.assertLess(result_low, result_high)

    def test_preset_pixel_clamp_windows(self):
        """Check pixel-domain clamp windows for automatically selected preset fields."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, field)
                  for case in _all_preset_presentation_cases()
                  if case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1) for field in (0.0, 1.0)}
        cases = []
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field)) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(count):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            lines = {0, 1, count - 1}
            lines.update(value for exception in overrides for value in (exception - 1, exception)
                         if 0 <= value < count)
            for line in sorted(lines):
                for first, end in ((0.0, 1.0), (3.25, 79.5), (95.5, 85.25),
                                   (0.0, float(nominal) + 100.5)):
                    start_clock, end_clock = clocks[line:line + 2]
                    low = max(start_clock, math.ceil(Fraction(start_clock) + Fraction.from_float(first)))
                    high = min(end_clock, math.ceil(Fraction(start_clock) + Fraction.from_float(end)))
                    cases.append((mode, height, frame, field, line, first, end, low, high))
        self.assertTrue(cases)
        words = [word for mode, height, frame, field, line, first, end, _, _ in cases
                 for word in (mode, 0, raster.float_bits(height), frame, raster.float_bits(field),
                              line, raster.float_bits(first), raster.float_bits(end), 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-clamp.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 12)
        for index, case in enumerate(cases):
            low, high = case[-2:]
            result = actual[index * 12 + 8:index * 12 + 11]
            if high - low > 2 or high <= low:
                self.assertEqual(result[2], int(high > low), case)
            if result[2]:
                result_low = raster.float_from_bits(result[0])
                result_high = raster.float_from_bits(result[1])
                self.assertLess(result_low, result_high)
        report(f"\nPixel-domain clamp audit: {len(cases)} preset-field windows")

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
        words = [word for case in cases for word in (*case, 0, 0, 0, raster.float_bits(2048))]
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-clamp.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, _ = raster.dispatch_words(candidate, words, 12)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(actual[index * 12 + 8:index * 12 + 11], [0xffffffff] * 3)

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
            for tracks in (0.0, 1.0):
                for data_length in (16777215.0, float(max(1, case.bounds[0] + 1))):
                    records.append((
                        case, tracks, raster.float_bits(data_length),
                        raster.float_bits(nominal * 0.2), raster.float_bits(5.0),
                        raster.float_bits(220.0), raster.float_bits(nominal * 0.07),
                        raster.float_bits(nominal * 0.45), raster.float_bits(nominal * 0.2),
                        raster.float_bits(nominal * 0.005), 3, int(nominal) % 3,
                    ))
        width_cases = sorted({(case.mode, case.rate) for case, *_ in records})
        width_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        width_words = [word for mode, rate in width_cases for word in (mode, rate, 0, 0)]
        width_results, _ = raster.dispatch_words(width_shader, width_words, 4)
        adjusted_widths = {
            key: width_results[index * 4 + 2] for index, key in enumerate(width_cases)
        }
        words = []
        # Word 17 is reserved and zero: the experiment candidate reads it, this test never sets it.
        for (case, tracks, data_length, active_left, top, active_height, sync,
             porch, maximum, guard, factor, phase) in records:
            words.extend((case.mode, case.rate, raster.float_bits(case.height), case.frame,
                          raster.float_bits(case.field_odd), case.line, data_length, active_left,
                          raster.float_bits(tracks), top, active_height, sync, porch, maximum, guard,
                          factor, phase, 0, adjusted_widths[(case.mode, case.rate)],
                          *([0xdeadbeef] * 8)))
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
            with self.subTest(case=(record[0].label, record[0].rate, record[0].line, record[1:2])):
                adjusted = raster.float_from_bits(adjusted_widths[(record[0].mode, record[0].rate)])
                if _clamp_nonuniform_subminimum(record[0], adjusted):
                    self.assertEqual([got[i] for i in (0, 1, 4, 5)],
                                     [expected[i] for i in (0, 1, 4, 5)])
                    self.assertTrue(math.isnan(raster.float_from_bits(expected[2])))
                    self.assertTrue(math.isnan(raster.float_from_bits(expected[6])))
                    self.assertEqual(expected[-1], 0)
                else:
                    self.assertEqual(got[-1], expected[-1])
                    if expected[-1]:
                        for value in got[:-1]:
                            self.assertFalse(math.isnan(raster.float_from_bits(value)))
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
        # Masks 0 to 2 only. Mask 3 is a forced-invalid state and mask 4 a debug bypass, both
        # in the experiment candidate only; the production renderer has neither, so they are
        # excluded from this comparison. Rejection is tested in test_clamp_render_cases.py.
        for case in range(11):
            words.extend((case * 137, raster.float_bits(float(4 + case % 4)),
                          raster.float_bits(counts[case % len(counts)]), case % 3))
        data = struct.pack("<88I", *words)
        actual, _ = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, buffer_words=88)
        proposed, _ = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, buffer_words=88)
        self.assertEqual(len(actual), 11 * 4 * 4)
        self.assertEqual(proposed, actual)

    def test_send_clamp_physical_porch_and_texture_reads(self):
        """Check shipped PCE clamp windows, taps and actual texture output."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[0] in {"consumer/pce-cv.json", "professional/pce-cv.json"}:
                selected.setdefault(case[8], case)
        self.assertEqual(set(selected), {22, 23})
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_writer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        source_writer = vulkan_compute.compile_shader(Path("integration") / "send-clamp-source.frag", [])
        clamp_setup = presentation_filter.compile_display_clamp_setup()
        shader = vulkan_compute.compile_shader(
            Path("integration") / "send-clamp-safety.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)

        def f32(value):
            """Round one arithmetic operation to binary32."""
            return raster.float_from_bits(raster.float_bits(value))

        def run(setup_payload, records, size):
            """Render the clamp setup payload and source image into separate sampled textures."""
            rows = (len(records) + 10) // 11
            padded = records + [(0, 1, 0, 0)] * (rows * 11 - len(records))
            payload = list(setup_payload)
            payload[40] = raster.float_bits(float(size[0]))
            payload[41] = raster.float_bits(float(size[1]))
            words = payload + [word for record in padded for word in record]
            output, device = vulkan_compute.execute_fragments(
                vertex, source_writer, shader, struct.pack(f"<{len(words)}I", *words),
                rows=rows, buffer_words=len(words), source_size=size, timing_copy=True)
            return list(struct.iter_unpack("<4f", output))[:len(records)], device

        windows_checked = taps_checked = 0
        minimum_margin = math.inf
        control_header = control_size = None
        for mode, case in sorted(selected.items()):
            profile = modes[mode - 1]
            timing = profile["raster"]
            nominal = profile["clocks_per_line"]
            source_width, source_height = case[3]
            size = tuple(case[12])
            horizontal_mode = next(entry for entry in timing["horizontal_modes"]
                                   if entry["width"] == source_width)
            active_left = (nominal - timing["horizontal_front_porch_cycles"]
                           - source_width * horizontal_mode["clock_factor"])
            sync = timing["horizontal_sync_cycles"]
            porch_end = sync + timing["horizontal_clamp_back_porch_cycles"]
            safe_end = min(active_left, porch_end)
            self.assertGreater(safe_end, sync)
            for frame, field in ((0, 0.0), (1, 0.0), (0, 1.0), (257, 1.0)):
                timing_words = [mode, raster.float_bits(float(source_height)), frame, raster.float_bits(field)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(source_width))
                timing_words[17] = raster.float_bits(case[4])
                timing_words[41] = raster.float_bits(64.0)
                timing_words[42] = raster.float_bits(1.0)
                timing_data, device = vulkan_compute.execute_fragments(
                    vertex, timing_writer, copy, struct.pack("<44I", *timing_words))
                header = struct.unpack("<44I", timing_data)
                header_values = struct.unpack("<44f", timing_data)
                self.assertEqual(header_values[:2], (1016.0, float(mode)))
                setup_data, setup_device = vulkan_compute.execute_fragments(
                    vertex, timing_writer, clamp_setup, struct.pack("<44I", *timing_words),
                    buffer_words=44, source_size=(64, 1))
                self.assertEqual(device, setup_device)
                setup_header = list(struct.unpack("<44I", setup_data))
                setup_values = list(struct.unpack("<44f", setup_data))
                setup_header[40] = raster.float_bits(float(size[0]))
                setup_header[41] = raster.float_bits(float(size[1]))
                setup_values[40] = float(size[0])
                setup_values[41] = float(size[1])
                actual_width = header_values[32]
                expected_width = f32(width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0)))
                self.assertEqual(actual_width, expected_width)
                line_count = profile["field_lines"]["progressive"]["even"]
                self.assertEqual(profile["field_lines"]["progressive"]["odd"], line_count)
                data_length = math.ceil(Fraction(line_count * nominal) * Fraction.from_float(actual_width)
                                        / nominal)
                self.assertEqual(header_values[36], float(data_length))
                self.assertEqual(header_values[37], float(size[0]))
                self.assertLessEqual(data_length, size[0] * size[1])

                def source(index):
                    """Return the independently generated source texel at a packed index."""
                    x, y = index % size[0], index // size[0]
                    if y == 0 and x < 11:
                        return tuple(setup_values[x * 4:x * 4 + 4])
                    return (x / 1024.0, x / 1024.0, y / 1024.0, 1.0)

                records = [(line, count, frame, operation)
                           for line in range(line_count) for count in (1, 16, 32)
                           for operation in (0, 4, 1)]
                pixels, other = run(setup_header, records, size)
                self.assertEqual(device, other)
                for position in range(0, len(records), 3):
                    line, count, _, _ = records[position]
                    taps, windows, output = pixels[position:position + 3]
                    label = (mode, frame, field, line, count)
                    for lane, current in enumerate((line, line - 1 if line else 1)):
                        first, end = windows[lane * 2:lane * 2 + 2]
                        start, length = taps[lane * 2:lane * 2 + 2]
                        self.assertTrue(all(math.isfinite(value) and value.is_integer()
                                            for value in (first, end, start, length)), label)
                        first, end, start, length = map(int, (first, end, start, length))
                        self.assertTrue(0 <= first < end <= data_length, label)
                        self.assertTrue(first <= start < start + length <= end, label)
                        self.assertTrue(1 <= length <= count, label)
                        low, high = ((0, sync) if current < timing["vertical_sync_lines"]
                                     else (sync, safe_end))
                        first_clock = Fraction(first * nominal, 1) / Fraction.from_float(actual_width) - current * nominal
                        last_clock = Fraction((end - 1) * nominal, 1) / Fraction.from_float(actual_width) - current * nominal
                        self.assertGreaterEqual(first_clock, low, label)
                        self.assertLess(last_clock, high, label)
                        minimum_margin = min(minimum_margin, float(first_clock - low), float(high - last_clock))
                        windows_checked += 1
                        taps_checked += length

                    input_index = math.ceil(Fraction(line) * Fraction.from_float(actual_width))
                    self.assertLess(input_index, data_length, label)
                    original = source(input_index)
                    reference = []
                    for channel in range(4):
                        averages = []
                        for lane in range(2):
                            start, length = map(int, taps[lane * 2:lane * 2 + 2])
                            total = 0.0
                            for index in range(start, start + length):
                                total = f32(total + source(index)[channel])
                            averages.append(f32(total * f32(1.0 / length)))
                        reference.append(f32(f32(averages[0] + averages[1]) * 0.5))
                    expected = (f32(original[0] - reference[0]), f32(original[1] - reference[1]),
                                f32(original[2] - reference[2]), original[3])
                    for got, want in zip(output, expected):
                        self.assertTrue(math.isclose(got, want, rel_tol=3e-6, abs_tol=2e-6),
                                        (label, output, expected))
                control_header, control_size = setup_header, size

        self.assertGreater(windows_checked, 10000)
        self.assertGreater(taps_checked, windows_checked)
        self.assertIsNotNone(control_header)
        bad_version = list(control_header)
        bad_version[0] = raster.float_bits(1014.0)
        magenta = (1.0, 0.0, 1.0, 1.0)
        rejected, _ = run(bad_version, [(3, 16, 0, 1)], control_size)
        self.assertEqual(rejected[0], magenta)
        too_small, _ = run(control_header, [(3, 16, 0, 3)], control_size)
        self.assertEqual(too_small[0], magenta)
        unsafe = list(control_header)
        unsafe[11] = raster.float_bits(0.0)
        altered, _ = run(unsafe, [(3, 16, 0, 4)], control_size)
        altered_start = Fraction(int(altered[0][0]) * nominal, 1) / Fraction.from_float(actual_width) - 3 * nominal
        self.assertLess(altered_start, sync, "the physical oracle must detect a window entering sync")
        report(f"\nPCE timing-send clamp: {windows_checked} windows, {taps_checked} selected taps; "
               f"minimum observed physical margin {minimum_margin:.6f} clocks")

    def test_working_clamp_reports_unsupported_raster(self):
        """Unsupported raster geometry is diagnostic while padding remains black."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        def run(tail_mask):
            """Render the unsupported-raster records with the given mask for records 2 to 10."""
            words = [raster.float_bits(0.5)] * 44
            words.extend((0, raster.float_bits(4.0), raster.float_bits(1.0), 5))
            words.extend((0, raster.float_bits(8.0), raster.float_bits(1.0), 5))
            words.extend((0, raster.float_bits(4.0), raster.float_bits(1.0), tail_mask) * 9)
            actual, _ = vulkan_compute.execute_fragments(
                vertex, producer, shader, struct.pack("<88I", *words), buffer_words=88)
            return list(struct.iter_unpack("<4I", actual))

        pixels = run(4)
        # Magenta, with the input alpha (0.5) left in place.
        self.assertEqual(pixels[0], (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(0.5)))
        self.assertEqual(pixels[1], (0, 0, 0, 0))
        # Mask 4 is no longer a bypass: it must match the normal path (mask 0), not the source texel.
        self.assertEqual(pixels[2], run(0)[2])

    def test_pixel_clamp_texture_matches_p64(self):
        """Compare pixel-domain clamp rendering against the prior P64 raster."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        shader = vulkan_compute.compile_shader(
            Path("integration") / "pixel-clamp-texture.frag",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        words = [raster.float_bits(value) for index in range(11)
                 for value in (index / 16.0, index * index / 128.0, (10 - index) / 8.0, 1.0)]
        data = struct.pack("<44I", *words)
        actual, _ = vulkan_compute.execute_fragments(vertex, producer, shader, data)
        pixels = list(struct.iter_unpack("<4I", actual))
        self.assertEqual(len(pixels), 11)
        for index in range(0, 10, 2):
            self.assertEqual(pixels[index], pixels[index + 1], index)
        magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
        self.assertTrue(any(pixel != magenta for pixel in pixels))


if __name__ == "__main__":
    unittest.main()
