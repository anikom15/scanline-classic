"""Check display and bandlimit sampling."""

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
from harness import vulkan_compute

from shader_tests.consumer_precision.support import (
    _all_preset_presentation_cases,
    _field_clock_sum,
    _preset_profile_fields,
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanSamplingPrecisionTests(unittest.TestCase):
    """Check display and bandlimit sampling."""

    def test_sd_display_sample_positions(self):
        """Check production SD sampling against binary64 across real field lines."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, 0.0)
                  for case in _all_preset_presentation_cases()
                  if case[1] != "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1)}
        records = []
        complete_modes = set()
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            records.extend((mode, height, frame, field, line, lane, bypass)
                           for line in range(count) for lane in range(4) for bypass in (0, 1))
            if mode not in complete_modes:
                complete_modes.add(mode)
                output_width = raster.float_from_bits(raster.float_bits(width.oracle(
                    width.Case(mode, raster.float_bits(16.0), 0, False, 0))))
                records.extend((mode, height, frame, field, line, x + 4, bypass)
                               for line in (count // 2, count - 1)
                               for x in range(math.ceil(output_width) + 8) for bypass in (0, 1))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "display-sampling-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        checked = 0
        for start in range(0, len(records), 4096):
            batch = records[start:start + 4096]
            words = [word for mode, height, frame, field, line, lane, bypass in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, lane, bypass, 0, 0, *([0] * 13))]
            actual, _ = raster.dispatch_words(shader, words, 22)
            for index, record in enumerate(batch):
                result = actual[index * 22:index * 22 + 22]
                if result[21] == 2:
                    continue
                self.assertEqual(result[21], 1, record)
                line_start, x, shift, input_width, output_width, length = (
                    raster.float_from_bits(value) for value in result[7:13])
                field_index = (float(line_start) + float(x)) + float(shift)
                in_field = 0.0 <= field_index < length
                self.assertEqual((result[13], result[17]), (int(in_field), int(in_field)), record)
                if not in_field:
                    continue
                position = (field_index * input_width) / output_width
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(result[14:17]), expected, record)
                self.assertEqual(tuple(result[18:21]), expected, record)
                checked += 1
        self.assertGreater(checked, 200000)

    def test_vga_display_sampling_priorities(self):
        """Check real VGA sampling and retain direct-FP32 counterexamples."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame, field)
                  for case in _all_preset_presentation_cases()
                  if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
                  for frame in (0, 1) for field in (0.0, 1.0)}
        records = []
        for mode, height, frame, field in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            count = math.ceil(profile["field_lines"][scan][parity])
            for line in sorted({0, 1, 17, count // 2, count - 2, count - 1}):
                records.extend((mode, height, frame, field, line, lane, bypass, rate)
                               for lane in range(4) for bypass in (0, 1)
                               for rate in (0.0, 1.3, 6.5, 16.0, 32.0, 50.0, 100.0, 250.0))
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "display-sampling-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        mismatches = [0, 0, 0]
        identity_checked = 0
        split_fraction_mismatches = 0
        for start in range(0, len(records), 4096):
            batch = records[start:start + 4096]
            words = [word for mode, height, frame, field, line, lane, bypass, rate in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, lane, bypass, raster.float_bits(rate), 1, *([0] * 13))]
            actual, _ = raster.dispatch_words(shader, words, 22)
            split_words = [word for mode, height, frame, field, line, lane, bypass, rate in batch
                           for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                        line, lane, bypass + 2, raster.float_bits(rate), 1, *([0] * 13))]
            split, _ = raster.dispatch_words(shader, split_words, 22)
            for index, record in enumerate(batch):
                result = actual[index * 22:index * 22 + 22]
                candidate = split[index * 22:index * 22 + 22]
                self.assertEqual(result[21], 1, record)
                self.assertEqual(candidate[21], 1, record)
                line_start, x, shift, input_width, output_width, length = (
                    raster.float_from_bits(value) for value in result[7:13])
                if output_width > 2048.0:
                    continue
                field_index = (float(line_start) + float(x)) + float(shift)
                in_field = 0.0 <= field_index < length
                self.assertEqual(result[13], int(in_field), record)
                self.assertEqual(candidate[17], int(in_field), record)
                if record[-1] == 0.0:
                    self.assertEqual(result[17], int(in_field), record)
                if not in_field:
                    continue
                position = (field_index * input_width) / output_width
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(result[14:17]), expected, record)
                self.assertEqual((candidate[18], candidate[20]), (expected[0], expected[2]), record)
                split_fraction_mismatches += int(candidate[19] != expected[1])
                self.assertLessEqual(abs(raster.float_from_bits(candidate[19])
                                         - raster.float_from_bits(expected[1])), 2**-24, record)
                if record[-1] == 0.0:
                    self.assertEqual(tuple(result[18:21]), expected, record)
                    identity_checked += 1
                for component in range(3):
                    mismatches[component] += int(result[18 + component] != expected[component])
        self.assertGreater(identity_checked, 300)
        self.assertGreater(split_fraction_mismatches, 0)
        self.assertTrue(all(mismatches), f"Missing VGA direct-FP32 counterexamples: {mismatches}")

    def test_vga_display_split_boundaries(self):
        """Check field boundaries and invalid inputs for split VGA sampling."""
        cases = [
            ((0.0, 0.0, 0.0, 100.0, 1364.0, 2032.0), True),
            ((0.0, 0.0, -0.5, 100.0, 1364.0, 2032.0), True),
            ((0.0, 1.0, -1.0, 1.0, 1364.0, 2032.0), True),
            ((99.0, 1.0, -0.5, 100.0, 1364.0, 2032.0), True),
            ((99.0, 1.0, 0.0, 100.0, 1364.0, 2032.0), True),
            ((16777215.0, 1.0, -0.5, 16777216.0, 1.0, 16383.0), True),
            ((16777216.0, 0.0, 0.0, 16777216.0, 1.0, 16383.0), True),
            ((0.5, 0.0, 0.0, 100.0, 1364.0, 2032.0), False),
            ((0.0, 0.0, 0.5, 100.0, 1364.0, 2032.0), False),
            ((0.0, 0.0, 0.0, 100.0, 1364.5, 2032.0), False),
            ((0.0, 0.0, 0.0, 100.0, 1364.0, 0.0), False),
            ((0.0, 0.0, 0.0, 16777218.0, 1364.0, 2032.0), False),
        ]
        words = [word for values, _ in cases
                 for word in (*map(raster.float_bits, values), *([0] * 5))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-vga-position.comp",
            [raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (values, supported) in enumerate(cases):
            result = actual[index * 11:index * 11 + 11]
            self.assertEqual(result[6], int(supported), values)
            if not supported:
                continue
            start, x, shift, length, input_width, output_width = values
            field_index = (float(start) + float(x)) + float(shift)
            in_field = 0.0 <= field_index < length
            self.assertEqual(result[7], int(in_field), values)
            if not in_field:
                continue
            position = field_index * input_width / output_width
            whole = math.floor(position)
            self.assertEqual(result[8], whole, values)
            self.assertLessEqual(abs(raster.float_from_bits(result[9])
                                     - (position - whole)), 2**-24, values)
            self.assertEqual(result[10], raster.float_bits(math.floor(position + 0.5)), values)

    def test_bandlimit_adjusted_width_priorities(self):
        """Check real SD bandlimit positions and separately rounded fraction controls."""
        rng = random.Random(63147)
        cases = set()
        for mode, height, frame, field in _preset_profile_fields():
            clocks, nominal = _field_clock_sum(mode, height, frame, field)
            adjusted_width = raster.float_from_bits(raster.float_bits(width.oracle(
                width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            length = math.ceil(Fraction(clocks) * Fraction.from_float(adjusted_width) / nominal)
            for index in (0, 1, 2, length - 1, length // 2,
                          *(rng.randrange(length) for _ in range(50))):
                cases.add((mode, index))
        cases.add((1, 208463))
        cases.add((1, 75737))
        cases = sorted(cases)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "bandlimit-adjusted-audit.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"])
        production = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-position.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(production)
        fraction_mismatches = 0
        real_counterexample = False
        exceeds_one_ulp = False
        for start in range(0, len(cases), 4096):
            batch = cases[start:start + 4096]
            words = [word for mode, index in batch
                     for word in (mode, raster.float_bits(index), *([0] * 8))]
            actual, _ = raster.dispatch_words(shader, words, 10)
            production_words = [word for index, (mode, sample) in enumerate(batch)
                                for word in (raster.float_bits(sample), width.profiles()[mode][1],
                                             actual[index * 10 + 2], *([0] * 5))]
            mapped, _ = raster.dispatch_words(production, production_words, 8)
            for index, case in enumerate(batch):
                mode, sample = case
                output = actual[index * 10:index * 10 + 10]
                self.assertEqual(output[9], 0, case)
                nominal = raster.float_from_bits(width.profiles()[mode][1])
                adjusted = raster.float_from_bits(output[2])
                position = (float(sample) * nominal) / adjusted
                whole = math.floor(position)
                expected = (whole, raster.float_bits(position - whole),
                            raster.float_bits(math.floor(position + 0.5)))
                self.assertEqual(tuple(output[3:6]), expected, case)
                selected = mapped[index * 8 + 3:index * 8 + 6]
                self.assertEqual((selected[0], selected[2]), (expected[0], expected[2]), case)
                self.assertLessEqual(abs(raster.float_from_bits(selected[1])
                                         - raster.float_from_bits(expected[1])), 2**-24, case)
                if case == (1, 75737):
                    exceeds_one_ulp = abs(selected[1] - expected[1]) > 1
                fraction_mismatches += int(output[7] != expected[1])
                if case == (1, 208463):
                    exact = Fraction(sample * int(nominal), 1) / Fraction.from_float(adjusted)
                    exact_fraction = raster.float_bits(float(exact - math.floor(exact)))
                    real_counterexample = exact_fraction != expected[1]
        self.assertGreater(fraction_mismatches, 0)
        self.assertTrue(real_counterexample)
        self.assertTrue(exceeds_one_ulp)

    def test_bandlimit_sample_positions(self):
        """Check equal-width identity and real unequal-width positions independently."""
        rng = random.Random(63147)
        cases = []
        unprofiled_height = raster.float_from_bits(raster.float_bits(59.94))
        mode_limits = {0: math.ceil(raster.float_from_bits(width.profiles()[0][1]) * unprofiled_height)}
        for mode, height, frame, field in _preset_profile_fields():
            length = math.ceil(_field_clock_sum(mode, height, frame, field)[0])
            mode_limits[mode] = min(mode_limits.get(mode, length), length)
        for mode, (_, nominal_bits) in enumerate(width.profiles()[1:], 1):
            if mode not in mode_limits:
                continue
            nominal = raster.float_from_bits(nominal_bits)
            limit = mode_limits[mode]
            for index in (0, 1, int(nominal) - 1, int(nominal), limit // 2, limit - 1):
                cases.append((float(index), nominal, nominal,
                              (index, raster.float_bits(0.0), raster.float_bits(float(index)))))
            for _ in range(32):
                index = rng.randrange(limit)
                cases.append((float(index), nominal, nominal,
                              (index, raster.float_bits(0.0), raster.float_bits(float(index)))))
        for case in consumer_precision.cases():
            if case.family == 1:
                floor_bits, fraction_bits, nearest_bits, _ = consumer_precision.oracle(case)
                cases.append((case.start + case.x, case.input_width, case.output_width,
                              (int(raster.float_from_bits(floor_bits)), fraction_bits, nearest_bits)))
        words = [word for index, input_width, output_width, _ in cases
                 for word in (raster.float_bits(index), raster.float_bits(input_width),
                              raster.float_bits(output_width), 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-position.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 8)
        direct_mismatches = []
        for index, case in enumerate(cases):
            mapped = actual[index * 8 + 3:index * 8 + 6]
            self.assertEqual((mapped[0], mapped[2]), (case[3][0], case[3][2]), case[:3])
            if case[1] == case[2]:
                self.assertEqual(mapped[1], case[3][1], case[:3])
            else:
                self.assertLessEqual(abs(raster.float_from_bits(mapped[1])
                                         - raster.float_from_bits(case[3][1])), 2**-24, case[:3])
            direct = actual[index * 8 + 6:index * 8 + 8]
            if case[1] == case[2] and direct != [raster.float_bits(case[3][0]), case[3][1]]:
                direct_mismatches.append((case[:3], direct))
        self.assertTrue(direct_mismatches, "Expected a direct-FP32 equal-width rounding difference")
        invalid_words = [word for values in ((2**21, 1364.0, 2032.0),
                                             (0.5, 1364.0, 2032.0),
                                             (1.0, 1364.5, 2032.0))
                         for word in (*map(raster.float_bits, values), *([0] * 5))]
        rejected, _ = raster.dispatch_words(shader, invalid_words, 8)
        for index in range(3):
            self.assertEqual(rejected[index * 8 + 3:index * 8 + 6], [0xffffffff] * 3)

    def test_bandlimit_positions_up_to_two_to_the_twenty_first(self):
        """Unequal-width positions hold for every output index below 2^21, the high-res field limit."""
        rng = random.Random(21002)
        limit = 2**21
        indices = [2**20, 2**20 + 1, limit - 2, limit - 1]
        indices += [rng.randrange(2**20, limit) for _ in range(48)]
        # The input width is a source line width, which is whole. The output is the working width.
        pairs = ((2048.0, 1365.3333333), (2048.0, 1024.0), (1024.0, 2048.0), (2048.0, 1536.0))
        cases = []
        for input_width, output_width in pairs:
            input32 = raster.float_from_bits(raster.float_bits(input_width))
            output32 = raster.float_from_bits(raster.float_bits(output_width))
            for index in indices:
                exact = Fraction(index) * Fraction(input32) / Fraction(output32)
                floor_index = math.floor(exact)
                if exact - floor_index == Fraction(1, 2):
                    continue
                cases.append((float(index), input32, output32, floor_index,
                              math.floor(exact + Fraction(1, 2)),
                              float(exact - floor_index)))
        words = [word for index, input_width, output_width, *_ in cases
                 for word in (raster.float_bits(index), raster.float_bits(input_width),
                              raster.float_bits(output_width), 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-position.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 8)
        for index, case in enumerate(cases):
            mapped = actual[index * 8 + 3:index * 8 + 6]
            self.assertNotEqual(mapped[0], 0xffffffff, case[:3])
            self.assertEqual(mapped[0], case[3], case[:3])
            self.assertEqual(raster.float_from_bits(mapped[2]), float(case[4]), case[:3])
            self.assertLessEqual(abs(raster.float_from_bits(mapped[1]) - case[5]), 2**-24, case[:3])
        boundary = [raster.float_bits(value) for value in (float(limit), 1364.0, 2032.0)]
        rejected, _ = raster.dispatch_words(shader, [*boundary, 0, 0, 0, 0, 0], 8)
        self.assertEqual(rejected[3:6], [0xffffffff] * 3)

    def test_bandlimit_same_width_texture_sampling(self):
        """Check VGA identity and unequal-width sampling through the real filter."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        fragment = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-sampling.frag",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        modes = (2, 1, 3, 5, 6, 11, 13, 19, 20, 22, 23)
        samples = [(float(index + 1) / 16.0, float(index * index) / 64.0,
                    float(10 - index) / 8.0, 1.0) for index in range(11)]
        for different_width in (False, True):
            for filter_type, bypass in ((0, False), (1, False), (0, True)):
                words = [raster.float_bits(value) for sample in samples for value in sample]
                words.extend(word for mode in modes
                             for word in (mode, int(different_width), filter_type, int(bypass)))
                actual, _ = vulkan_compute.execute_fragments(
                    vertex, producer, fragment, struct.pack("<88I", *words), buffer_words=88)
                expected = [samples[min(index * (2 if different_width else 1), 10)]
                            for index in range(11)]
                self.assertEqual(list(struct.iter_unpack("<4f", actual)), expected,
                                 (different_width, filter_type, bypass))

    def test_bandlimit_real_width_full_filter(self):
        """Check multi-tap SD filters and bypass against a binary64 position oracle."""
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "clamp-texture-producer.frag", [])
        fragment = vulkan_compute.compile_shader(
            Path("integration") / "bandlimit-filter-oracle.frag",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             raster.ROOT / "shaders" / "include"],
        )
        samples = [(float(index + 1) / 16.0, float(index * index) / 128.0,
                    float(10 - index) / 16.0, 1.0) for index in range(11)]
        for mode in (1, 11, 23):
            nominal = raster.float_from_bits(width.profiles()[mode][1])
            adjusted = raster.float_from_bits(raster.float_bits(width.oracle(
                width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            for filter_type, bypass in ((0, False), (1, False), (0, True)):
                words = [raster.float_bits(value) for sample in samples for value in sample]
                words.extend(word for _ in samples for word in (mode, filter_type, int(bypass)))
                actual, _ = vulkan_compute.execute_fragments(
                    vertex, producer, fragment, struct.pack(f"<{len(words)}I", *words),
                    buffer_words=len(words))
                for lane, pixel in enumerate(struct.iter_unpack("<4f", actual)):
                    position = float(lane * nominal) / adjusted
                    whole = math.floor(position)
                    fraction = raster.float_from_bits(raster.float_bits(position - whole))
                    if bypass:
                        expected = samples[min(math.floor(position + 0.5), 10)]
                    else:
                        if filter_type == 0:
                            offsets = list(range(-3, 4))
                            weights = [math.exp(-((offset - fraction)**2) / (2 * 1.25**2))
                                       for offset in offsets]
                            gain = sum(math.exp(-(offset**2) / (2 * 1.25**2))
                                       for offset in offsets)
                            indices = [max(0, min(whole + offset, 10)) for offset in offsets]
                        else:
                            offsets = list(range(6, -1, -1))
                            weights = [0.5 * 0.5**(offset + fraction) for offset in offsets]
                            gain = sum(weights)
                            indices = [max(0, min(whole + 2 - offset, 10)) for offset in offsets]
                        expected = tuple(sum(weight * samples[index][channel]
                                             for weight, index in zip(weights, indices)) / gain
                                         for channel in range(4))
                    for channel in range(4):
                        self.assertAlmostEqual(pixel[channel], expected[channel], places=5,
                                               msg=f"mode={mode} filter={filter_type} lane={lane}")

    def test_profile_display_nearest_sampling(self):
        """Compare the historical arbitrary-width reference with real texture reads."""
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
        modes = (2, 1, 5, 6, 11, 19, 22, 23, 3, 13, 20)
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
