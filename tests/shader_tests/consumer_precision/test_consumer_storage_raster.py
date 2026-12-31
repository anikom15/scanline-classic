"""Compare production expressions and functions with independent rounding."""

from fractions import Fraction
from bisect import bisect_right
import math
import os
from pathlib import Path
import random
import struct
import unittest
import json

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_field_phase_experiment as field_phase
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from experiments.harness import pseudo64_consumer_compilation
from harness import consumer_precision
from harness import presentation_filter
from harness.quiet import report
from harness import timing_texture
from harness import vulkan_compute

from shader_tests.consumer_precision.support import (
    _all_preset_presentation_cases,
    _field_clock_sum,
    _preset_frame_caller_cases,
    _preset_profile_fields,
    _profile_presentation_oracle,
    _vga_rate_parameters,
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanConsumerPrecisionTests(unittest.TestCase):
    """Compare production expressions and functions with independent rounding."""

    def test_beam_full_mip_count(self):
        """Count complete mip chains for square and non-square texture sizes."""
        sizes = [(1, 1), (1, 2), (3, 5), (1024, 626), (2048, 512),
                 (4095, 4096), (4097, 7), (16384, 1)]
        words = [word for x, y in sizes for word in (x, y, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "beam-mip-count.comp", [raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 3)
        for index, size in enumerate(sizes):
            self.assertEqual(actual[index * 3 + 2], max(size).bit_length(), size)

    def test_profile_integer_lookups(self):
        """Compare generated carrier ticks and tagged ratios with FP64 and JSON."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        expected = [(357954500000, 2, -1, 1)]
        for mode in modes:
            ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            self.assertEqual(ticks.denominator, 1)
            self.assertLess(ticks.numerator, 2**53)
            if "pixel_clock_hz" in mode:
                ratio = (0, 0, mode["pixel_clock_hz"])
            else:
                value = Fraction(*mode["pixel_clock_multiplier"])
                ratio = (1, value.numerator, value.denominator)
            self.assertTrue(all(0 <= value < 2**32 for value in ratio[1:]))
            expected.append((ticks.numerator, *ratio))
        invalid_modes = (len(modes) + 1, 0x7fffffff, 0x80000000, 0xffffffff)
        words = [word for mode in (*range(len(expected)), *invalid_modes)
                 for word in (mode, *([0] * 9))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-integers.comp",
            [vulkan_compute.generate_timing_include()])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-integers.comp",
            [field_phase.generated_profile_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 10)
        proposed, other = raster.dispatch_words(candidate, words, 10)
        self.assertEqual(device, other)
        for index in range(len(expected) + len(invalid_modes)):
            base = index * 10
            reference_values = [struct.unpack("<d", struct.pack(
                "<Q", actual[base + offset] | (actual[base + offset + 1] << 32)))[0]
                for offset in (1, 3, 5)]
            with self.subTest(mode=words[base]):
                if index >= len(expected):
                    self.assertTrue(all(math.isnan(value) for value in reference_values))
                    self.assertEqual(proposed[base + 1], 0)
                    continue
                ticks, tag, first, second = expected[index]
                self.assertEqual(reference_values, [float(ticks), float(first), float(second)])
                self.assertEqual(proposed[base + 1], 1)
                self.assertEqual(proposed[base + 2] | (proposed[base + 3] << 32), ticks)
                self.assertEqual(proposed[base + 4], tag)
                self.assertEqual(proposed[base + 5], 0 if tag == 2 else first)
                self.assertEqual(proposed[base + 6], second)

    def test_field_clock_lookup_fp32(self):
        """Check direct FP32 demotion of all generated field-clock components."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        expected = [[-1] * 8]
        for mode in modes:
            fractions = []
            for scan in ("progressive", "interlaced"):
                fields = mode["field_clocks"].get(scan, mode["field_clocks"]["progressive"])
                for parity in ("even", "odd"):
                    value = fields[parity]
                    fractions.append(Fraction(*value) if isinstance(value, list) else Fraction(value))
            values = [value.numerator for value in fractions] + [
                value.denominator for value in fractions]
            self.assertTrue(all(0 < value <= 2**24 for value in values),
                            f"field clocks outside FP32 exact-integer domain: {mode['name']}")
            expected.append(values)
        invalid_modes = (len(modes) + 1, 0x7fffffff, 0x80000000, 0xffffffff)
        words = [word for mode in (*range(len(expected)), *invalid_modes)
                 for word in (mode, *([0] * 16))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-field-clock-values.comp",
            [vulkan_compute.generate_timing_include()])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-clock-values.comp",
            [pseudo64_consumer_compilation.generated_field_clock_fp32_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 17)
        proposed, other = raster.dispatch_words(candidate, words, 17)
        self.assertEqual(device, other)
        for index in range(len(expected) + len(invalid_modes)):
            for component in range(8):
                offset = index * 17
                reference_bits = actual[offset + 1 + 2 * component] | (
                    actual[offset + 2 + 2 * component] << 32)
                result = struct.unpack("<d", struct.pack("<Q", reference_bits))[0]
                candidate_bits = proposed[offset + 1 + component]
                with self.subTest(mode=words[offset], component=component):
                    if words[offset] in (0, 24) or index >= len(expected):
                        continue
                    if index < len(expected):
                        value = expected[index][component]
                        self.assertEqual(reference_bits, raster.double_bits(float(value)))
                        self.assertEqual(candidate_bits, raster.float_bits(float(value)))
                    else:
                        self.assertTrue(math.isnan(result))
                        self.assertTrue(math.isnan(raster.float_from_bits(candidate_bits)))

    def test_profile_sampling_and_precomputation(self):
        """Check floor, fraction, nearest sample and sync offset."""
        cases = consumer_precision.cases()
        results, device = consumer_precision.compare(cases)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(len(results), len(cases))
        for case, actual, _, expected in results:
            with self.subTest(case=case):
                self.assertEqual(actual, expected)

    def test_profile_exceptional_field_storage_length(self):
        """Compare generated exceptional-field storage lengths with the limb candidate."""
        cases = []
        for mode in range(1, len(width.profiles())):
            profile_modes = [
                mode_data for profile in json.loads(
                    (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8")
                )["profiles"] for mode_data in profile["modes"]
            ]
            profile = profile_modes[mode - 1]
            realized_heights = set()
            progressive = profile["field_lines"].get("progressive")
            if progressive:
                realized_heights.add(float(progressive["even"]))
                realized_heights.add(float(progressive["odd"]))
            interlaced = profile["field_lines"].get("interlaced")
            if interlaced:
                realized_heights.add(float(interlaced["even"] + interlaced["odd"]))
            for height in sorted(realized_heights):
                for frame_count in (0, 1, 7):
                    for field_odd in (0.0, 1.0):
                        field_clocks, nominal = _field_clock_sum(mode, height, frame_count, field_odd)
                        cases.append((mode, raster.float_bits(32.0), raster.float_bits(height),
                                      frame_count, raster.float_bits(field_odd),
                                      raster.float_bits(858.0), nominal, field_clocks))
        words = [word for case in cases for word in (*case, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-storage.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        contract_candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        contract_values, contract_device = raster.dispatch_words(contract_candidate, words, 9)
        self.assertEqual(device, other)
        self.assertEqual(device, contract_device)
        for index, case in enumerate(cases):
            mode, rate, height, frame_count, field_odd, unprofiled_value, nominal, field_clocks = case
            with self.subTest(mode=mode, height=raster.float_from_bits(height),
                              frame=frame_count, field=raster.float_from_bits(field_odd), rate=hex(rate)):
                candidate_value = raster.float_from_bits(proposed[index * 9 + 8])
                reference_value = raster.float_from_bits(actual[index * 9 + 8])
                contract_value = raster.float_from_bits(contract_values[index * 9 + 8])
                self.assertEqual(
                    proposed[index * 9 + 8], actual[index * 9 + 8],
                    f"mode={mode} field_clocks={field_clocks} nominal={nominal} "
                    f"candidate={candidate_value} reference={reference_value}")
                self.assertEqual(
                    contract_values[index * 9 + 8], actual[index * 9 + 8],
                    f"mode={mode} field_clocks={field_clocks} nominal={nominal} "
                    f"contract={contract_value} reference={reference_value}")

    def test_real_preset_profile_storage_length(self):
        """Audit profile allocation using the authoritative adjusted width."""
        cases = {}
        for case in _all_preset_presentation_cases():
            rates = (0.0, case[9], 50.0, 100.0, 200.0, 250.0) \
                if case[1] == "disp/crt-rgb-vga.json" else (0.0, 16.0, 32.0)
            for rate in rates:
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        record = (case[8], raster.float_bits(rate), raster.float_bits(float(case[3][1])),
                                  frame, raster.float_bits(field))
                        cases.setdefault(record, case[0])
        self.assertTrue(cases)
        reference_words = [word for record in cases for word in (*record, 0, 0, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        production = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        width_cases = sorted({(record[0], record[1]) for record in cases})
        width_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        width_words = [word for mode, rate in width_cases for word in (mode, rate, 0, 0)]
        width_results, _ = raster.dispatch_words(width_shader, width_words, 4)
        adjusted = {case: raster.float_from_bits(width_results[index * 4 + 2])
                    for index, case in enumerate(width_cases)}
        actual, device = raster.dispatch_words(reference, reference_words, 9)
        proposed, other = raster.dispatch_words(production, reference_words, 9)
        self.assertEqual(device, other)
        clock_sums = {}
        audit_words = []
        expected_values = []
        for index, (record, preset) in enumerate(cases.items()):
            mode, rate, height_bits, frame, field_bits = record
            height = raster.float_from_bits(height_bits)
            field = raster.float_from_bits(field_bits)
            key = (mode, height, frame, field)
            if key not in clock_sums:
                clock_sums[key] = _field_clock_sum(*key)
            clocks, nominal = clock_sums[key]
            actual_width = adjusted[(mode, rate)]
            product = float(Fraction(clocks) * Fraction.from_float(actual_width))
            length = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)
            expected = raster.float_bits(length)
            reference_result = actual[index * 9 + 8]
            self.assertEqual(reference_result, expected,
                             f"reference mismatch: {preset}, {record}")
            self.assertEqual(proposed[index * 9 + 8], expected, f"production mismatch: {preset}, {record}")
            audit_words.extend((raster.float_bits(actual_width), raster.float_bits(clocks),
                                raster.float_bits(nominal), 0, 0, 0))
            expected_values.append(expected)
        audit = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-storage-audit.comp", [])
        raster.require_no_fp64(audit)
        controls, other = raster.dispatch_words(audit, audit_words, 6)
        self.assertEqual(device, other)
        mismatches = []
        split_count = 0
        for index, (record, expected) in enumerate(zip(cases, expected_values)):
            direct = controls[index * 6 + 3]
            split = controls[index * 6 + 4]
            if direct != expected:
                mismatches.append(record)
            if split != 0xffffffff:
                split_count += 1
                self.assertEqual(split, expected, f"split storage: {record}")
        self.assertGreater(split_count, 0)
        self.assertFalse([record for record in mismatches
                          if raster.float_from_bits(record[1]) in (16.0, 32.0)])
        selected_vga_fields = {
            (case[8], raster.float_bits(float(case[3][1])))
            for case in _all_preset_presentation_cases()
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
        }
        self.assertTrue(any(raster.float_from_bits(record[1]) == 200.0
                            and (record[0], record[2]) in selected_vga_fields
                            for record in mismatches))

    def test_vga_storage_ui_domain_and_bounds(self):
        """Check all shipped VGA UI rates and allocation boundaries on the GPU."""
        fields = {
            (case[8], case[3][1], frame, field)
            for case in _all_preset_presentation_cases()
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]
            for frame in (0, 1) for field in (0.0, 1.0)
        }
        self.assertTrue(fields)
        clocks = {field: _field_clock_sum(*field) for field in fields}
        records = [
            (mode, raster.float_bits(step / 10.0), raster.float_bits(float(height)),
             frame, raster.float_bits(field), 0)
            for mode, height, frame, field in sorted(fields)
            for step in range(2501)
        ]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "storage-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(shader)
        self.assertTrue(any(Fraction(*clocks[field]).denominator == 2 for field in fields))
        fits = set()
        counterexample = None
        for start in range(0, len(records), 16384):
            batch = records[start:start + 16384]
            words = [value for record in batch for value in (*record, 0, 0, 0, 0, 0)]
            actual, device = raster.dispatch_words(shader, words, 11)
            self.assertIn("Vulkan GPU", device)
            for index, record in enumerate(batch):
                mode, rate, height_bits, frame, field_bits, _ = record
                key = (mode, raster.float_from_bits(height_bits), frame, raster.float_from_bits(field_bits))
                field_clocks, nominal = clocks[key]
                base = index * 11
                actual_width = raster.float_from_bits(actual[base + 6])
                if (mode, raster.float_from_bits(rate), key[1], frame, key[3]) == (11, 6.5, 192, 0, 0.0):
                    counterexample = (raster.float_bits(414.01910400390625), raster.float_bits(field_clocks),
                                      raster.float_bits(nominal), 0, 0, 0)
                product = float(Fraction(field_clocks) * Fraction.from_float(actual_width))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                self.assertEqual(actual[base + 7], raster.float_bits(expected), f"storage: {record}")
                packed = 2 ** math.ceil(math.log2(math.sqrt(max(expected, 1))))
                self.assertEqual(actual[base + 8], raster.float_bits(packed), f"packed: {record}")
                expected_fits = tuple(int(packed <= side and math.ceil(expected / packed) <= side)
                                      for side in (2048, 4096))
                self.assertEqual(tuple(actual[base + 9:base + 11]), expected_fits, f"fit: {record}")
                fits.add(expected_fits)
        self.assertIn((0, 1), fits)
        self.assertIn((1, 1), fits)
        self.assertIsNotNone(counterexample)
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-storage-audit.comp", [])
        direct, _ = raster.dispatch_words(control, counterexample, 6)
        self.assertEqual(raster.float_from_bits(direct[3]), 108473.0)
        self.assertEqual(raster.float_from_bits(direct[4]), 108474.0)

        invalid = [
            (-1, 1000.0, 240.0), (0, 1000.0, 240.0),
            (5, 1000.0, math.nan), (5, 1000.0, 240.0),
            (23, float(2**24), 240.0), (23, math.inf, 240.0),
        ]
        words = [word for mode, value, height in invalid
                 for word in (mode & 0xffffffff, raster.float_bits(value), raster.float_bits(height),
                              0, 0, 1, 0, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, record in enumerate(invalid):
            self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 11 + 7])), str(record))

    def test_timing_cfetch_storage(self):
        """Check the real timing producer's storage record through cfetch."""
        include = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include)
        producer = timing_texture.compile_producer()
        reader = timing_texture.compile_reader()
        for mode, height in ((1, 240), (2, 448), (5, 240), (5, 480), (7, 480), (14, 448)):
            for frame in (0, 1):
                words = [mode, raster.float_bits(float(height)), frame, 0, 0, 0, 0, 0, 0, 0, 0, 0, 6]
                words.extend([0] * (44 - len(words)))
                output, _ = vulkan_compute.execute_fragments(
                    vertex, producer, reader, struct.pack("<44I", *words))
                texels = tuple(struct.iter_unpack("<4f", output))
                field_clocks, nominal = _field_clock_sum(mode, height, frame, 0.0)
                working_width = texels[8][0]
                product = float(Fraction(field_clocks) * Fraction.from_float(working_width))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                packed = 2 ** math.ceil(math.log2(math.sqrt(max(expected, 1))))
                self.assertEqual(texels[9][:2], (float(expected), float(packed),),
                                 f"cfetch storage: {mode}, {height}, {frame}")

    def test_preset_noise_rf_yc_frame_states(self):
        """Compare shipped noise, RF and Sys-YC state against bounded methods and JSON."""
        cases = _preset_frame_caller_cases()
        self.assertEqual({record[0] for record in cases}, set(range(8)))
        words = [value for record in cases for value in (*record, *([0] * 10))]
        includes = [
            raster.EXPERIMENT_SHADERCASES / "integration",
            raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
            width.generated_width_include(), geometry.generated_geometry_include(),
            field_phase.generated_profile_include(), pseudo64_consumer_compilation.generated_frame_caller_fp32_include(),
            vulkan_compute.generate_timing_include(),
            raster.ROOT / "shaders" / "include",
        ]
        reference = vulkan_compute.compile_shader(Path("integration") / "reference-frame-callers.comp", includes)
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-frame-callers.comp", includes)
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 22)
        proposed, other = raster.dispatch_words(candidate, words, 22)
        self.assertEqual(device, other)
        modes = [mode for profile in json.loads(
            (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
                encoding="utf-8"))["profiles"] for mode in profile["modes"]]
        clock_sums = {}
        failures = []
        maximum_phase_error = 0.0
        for index, (record, label) in enumerate(cases.items()):
            kind, mode, _, height_bits, frame, field_bits, *rest = record
            height, field = raster.float_from_bits(height_bits), raster.float_from_bits(field_bits)
            source = tuple(raster.float_from_bits(value) for value in rest[:2])
            output = tuple(raster.float_from_bits(value) for value in rest[2:4])
            count, offset_bits = rest[4:]
            expected_width = width.oracle(width.Case(mode, raster.float_bits(0.0 if kind in (0, 6) else 32.0),
                                                     0, False, 0))
            if kind not in (0, 6):
                expected_width = raster.float_from_bits(raster.float_bits(expected_width))
            key = (mode, height, frame, field)
            if key not in clock_sums:
                clock_sums[key] = _field_clock_sum(*key)
            clocks, nominal = clock_sums[key]
            product = float(Fraction(clocks) * Fraction.from_float(expected_width))
            length = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)

            def packed(value):
                """Return the independently calculated power-of-two packed width."""
                return 1 << ((int(value - 1).bit_length() + 1) // 2)

            def fits(size, value):
                """Check texture dimensions against the independently packed field."""
                return size[0] >= packed(value) and size[1] >= math.ceil(value / packed(value))

            reference_values = actual[index * 22 + 12:index * 22 + 22]
            candidate_values = proposed[index * 22 + 12:index * 22 + 22]
            if kind <= 2:
                if kind == 2:
                    expected_width *= 0.5
                    length = math.ceil(length * 0.5)
                low, high = struct.unpack("<2I", struct.pack("<d", expected_width))
                lod = min((length - 1).bit_length(), 20, count - 1)
                expected = [low, high, raster.float_bits(length), raster.float_bits(packed(length)),
                            raster.float_bits(float(fits(source, length) and fits(output, length))),
                            raster.float_bits(lod), *(reference_values[6:9] if kind == 0 else (0, 0, 0)), 0]
            elif kind <= 5:
                iq_length = math.ceil(length * 0.5)
                source_length = length if kind == 3 else iq_length
                output_length = length if kind == 5 else iq_length
                expected = [raster.float_bits(value) for value in (
                    length, iq_length, packed(length), packed(iq_length),
                    float(fits(source, source_length) and fits(output, output_length)), 0, 0, 0, 0, 0)]
            else:
                low, high = struct.unpack("<2I", struct.pack("<d", expected_width))
                expected = [low, high, raster.float_bits(length), reference_values[3],
                            *reference_values[4:]]
            if kind == 0 or kind >= 6:
                phase_index = 6 if kind == 0 else 3
                profile = modes[mode - 1] if mode else {}
                threshold = profile.get("raster", {}).get("interlace_height_threshold")
                scan = "interlaced" if threshold is not None and height > threshold else "progressive"
                fields = profile.get("field_clocks", {}).get(scan, {"even": 0, "odd": 0})
                ratio = (Fraction(1, 1) / Fraction(*profile["pixel_clock_multiplier"])
                         if profile.get("subcarrier_hz", 0) and "pixel_clock_multiplier" in profile
                         else Fraction(str(profile.get("subcarrier_hz", 0))) /
                         Fraction(profile.get("pixel_clock_hz", 1)))
                offset = raster.float_from_bits(offset_bits) + float(profile.get("initial_phase_degrees", 0))
                phase_case = field_phase.Case(label[0], mode, int(height), frame, int(field),
                                              int(fields["even"]), int(fields["odd"]),
                                              ratio.numerator, ratio.denominator,
                                              (profile.get("first_field") == "odd") != bool(field),
                                              phase_zero=offset)
                oracle = field_phase.oracle(phase_case)
                phases = [raster.float_from_bits(values[phase_index])
                          for values in (reference_values, candidate_values)]
                for phase in phases:
                    if not math.isfinite(phase):
                        failures.append((label, record, "nonfinite phase", phase))
                        continue
                    distance = abs((Fraction.from_float(phase) % 1) - oracle)
                    error = float(min(distance, 1 - distance))
                    maximum_phase_error = max(maximum_phase_error, error)
                    if error > 1 / 360:
                        failures.append((label, record, "phase oracle", phase, float(oracle)))
                delta = abs(phases[0] - phases[1])
                if math.isfinite(delta) and min(delta, 1 - delta) > 1 / 360:
                    failures.append((label, record, "phase difference", phases))
                candidate_values[phase_index] = reference_values[phase_index]
            if reference_values != expected or candidate_values != expected:
                failures.append((label, record, expected, reference_values, candidate_values))
        self.assertEqual(failures[:5], [], f"{len(failures)} frame-state failures; max phase error {maximum_phase_error}")

    def test_preset_frameh_storage(self):
        """Check real frameh allocation against profile field clocks on the GPU."""
        cases = {}
        for case in _all_preset_presentation_cases():
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    record = (case[8], raster.float_bits(float(case[3][0])),
                              raster.float_bits(float(case[3][1])), frame, raster.float_bits(field))
                    cases.setdefault(record, case[0])
        self.assertTrue(cases)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-frameh-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        words = [word for record in cases for word in (*record, 0, 0)]
        actual, device = raster.dispatch_words(shader, words, 7)
        self.assertIn("Vulkan GPU", device)
        for index, (record, preset) in enumerate(cases.items()):
            mode, _, height, frame, field = record
            clocks, _ = _field_clock_sum(mode, raster.float_from_bits(height), frame,
                                         raster.float_from_bits(field))
            packed = 2 ** math.ceil(math.log2(math.sqrt(max(clocks, 1))))
            self.assertEqual(actual[index * 7 + 5:index * 7 + 7],
                             [raster.float_bits(clocks), raster.float_bits(packed)],
                             f"frameh allocation mismatch: {preset}, {record}")

    def test_profile_nominal_width_fallback(self):
        """Check exact binary32 fallback for both production width producers."""
        fallback_rates = (0, 0x80000000, raster.float_bits(-1.0), 0xff800000, 0x7fc00000)
        positive = raster.float_bits(16.0)
        cases = []
        for mode in (-1, *range(len(width.profiles())), len(width.profiles())):
            for working in fallback_rates:
                for output in (*fallback_rates, positive):
                    for output_path in (0, 1):
                        cases.append((mode, working, output, output_path))
            cases.extend(((mode, positive, 0, 0), (mode, positive, 0, 1)))
        words = [word for mode, working, output, output_path in cases
                 for word in (mode & 0xffffffff, working, output, output_path,
                              raster.float_bits(0.0), *([0] * 9))]
        contract_words = [word for mode, working, output, output_path in cases
                          for word in (mode & 0xffffffff, working, output, output_path, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-contract-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-width-fallback.comp",
            [width.generated_width_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, contract_words, 6)
        proposed, other = raster.dispatch_words(candidate, words, 14)
        self.assertEqual(device, other)
        for index, (mode, working, output, output_path) in enumerate(cases):
            reference_width = width.decode_double(actual, index * 6 + 4)
            candidate_bits = proposed[index * 14 + 5]
            if not 0 <= mode < len(width.profiles()):
                self.assertTrue(math.isnan(reference_width))
                self.assertTrue(math.isnan(raster.float_from_bits(candidate_bits)))
                continue
            selected = raster.float_from_bits(output) if output_path and raster.float_from_bits(output) > 0.0 \
                else raster.float_from_bits(working)
            if selected > 0.0:
                self.assertEqual(candidate_bits, 0xffffffff)
                continue
            expected = raster.float_from_bits(width.profiles()[mode][1])
            self.assertEqual(reference_width, expected, f"production fallback mismatch: {cases[index]}")
            self.assertEqual(raster.float_from_bits(candidate_bits), expected,
                             f"binary32 fallback mismatch: {cases[index]}")

    def test_pseudo64_raster_line_range_matches_binary64(self):
        """Preserve binary64 raster boundaries and float outputs with P64 widths."""
        cases = []
        patterns = (
            ((3413.0, 3413.0, 3413.0, 263.0), (-1, 0), (0, 0),
             (0.0, 1.0, 18.0, 258.0, 259.0, 260.0)),
            ((3413.0, 3413.0, 3413.0, 263.0), (0, 1), (259, -4),
             (257.0, 258.0, 259.0, 260.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (0, 1), (18, 4),
             (16.0, 17.0, 18.0, 19.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (0, 0), (0, 0),
             (0.0, 1.0, 100.0, 262.0)),
            ((1364.0, 1365.0, 1364.0, 263.0), (-2, 1), (18, 4),
             (17.0,)),
        )
        for width_value in (1.0, 1.5, 3413.125, float(2**31)):
            for pattern, span, exception, lines in patterns:
                cases.extend((width_value, pattern, span, line, exception) for line in lines)

        words = []
        for width_value, pattern, span, line, exception in cases:
            width_bits = raster.double_bits(width_value)
            pair = exception if span[1] == 1 else span
            words.extend((
                width_bits & 0xFFFFFFFF, width_bits >> 32,
                *(raster.float_bits(value) for value in pattern),
                pair[0] & 0xFFFFFFFF, pair[1] & 0xFFFFFFFF,
                raster.float_bits(line),
                0, 0,
                0, 0,
            ))

        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-raster-line-range.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pseudo64-raster-line-range.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(candidate)
        expected, device = raster.dispatch_words(reference, words, 13)
        actual, other = raster.dispatch_words(candidate, words, 13)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            reference_range = expected[index * 13 + 11:index * 13 + 13]
            candidate_range = actual[index * 13 + 11:index * 13 + 13]
            self.assertEqual(candidate_range, reference_range, f"raster range mismatch: {case}")

    def test_preset_pixel_raster_boundaries(self):
        """Compare every realized pixel-domain line boundary to generated clocks."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        for (mode, height, frame, field), preset in _preset_profile_fields().items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            lines = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = 0
            for line in range(lines):
                line_clocks = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                cases.append((preset, mode, height, frame, field, line, clocks, clocks + line_clocks))
                clocks += line_clocks
        unprofiled_width = int(raster.float_from_bits(width.profiles()[0][1]))
        for height in (224, 448):
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for line in range(60):
                        cases.append(("packaged mode zero", 0, height, frame, field, line,
                                      line * unprofiled_width, (line + 1) * unprofiled_width))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, line, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(line), *([0] * 6))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-raster.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        float_mismatches = []
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            production = actual[index * 11 + 5:index * 11 + 7]
            control = actual[index * 11 + 7:index * 11 + 9]
            pixel_range = actual[index * 11 + 9:index * 11 + 11]
            simplified = proposed[index * 11 + 5:index * 11 + 7]
            direct = proposed[index * 11 + 7:index * 11 + 9]
            self.assertEqual(pixel_range, expected, f"production pixel raster mismatch: {case}")
            self.assertEqual(production, expected, f"FP64 reference mismatch: {case}")
            self.assertEqual(simplified, expected, f"pixel raster mismatch: {case}")
            self.assertEqual(direct, control, f"direct-float candidate mismatch: {case}")
            if control != expected:
                float_mismatches.append((case, control))
        self.assertTrue(any(case[0] == "hdtv/psx-rgb-ws.json" and case[1:6] == (5, 240, 0, 0.0, 4)
                            and control == [raster.float_bits(13650), raster.float_bits(17063)]
                            for case, control in float_mismatches),
                        "Expected real-preset FP32 raster counterexample was not observed")

    def test_preset_pixel_positions(self):
        """Check pixel-domain positions at real profile field line boundaries."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        for (mode, height, frame, field), preset in _preset_profile_fields().items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            field_length, _ = _field_clock_sum(mode, height, frame, field)
            start = 0
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                length = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                for sample in sorted({start, start + 1, start + length // 2, start + length - 1}):
                    if sample < field_length:
                        cases.append((preset, mode, height, frame, field, sample, sample - start, line))
                start += length
        unprofiled_width = int(raster.float_from_bits(width.profiles()[0][1]))
        unprofiled_height = raster.float_from_bits(raster.float_bits(59.94))
        unprofiled_length = math.ceil(unprofiled_width * unprofiled_height)
        for height in (224, 448):
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for line in range(math.ceil(unprofiled_height)):
                        start = line * unprofiled_width
                        for sample in (start, start + 1, start + unprofiled_width // 2, start + unprofiled_width - 1):
                            if sample < unprofiled_length:
                                cases.append(("packaged mode zero", 0, height, frame, field,
                                              sample, sample - start, line))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, sample, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(sample), *([0] * 4))]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-position.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-position.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        p64_candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-pixel-position.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(p64_candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        p64_proposed, p64_device = raster.dispatch_words(p64_candidate, words, 9)
        self.assertEqual(device, other)
        self.assertEqual(device, p64_device)
        mismatches = []
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            production = actual[index * 9 + 5:index * 9 + 7]
            control = actual[index * 9 + 7:index * 9 + 9]
            simplified = proposed[index * 9 + 5:index * 9 + 7]
            direct = proposed[index * 9 + 7:index * 9 + 9]
            self.assertEqual(production, expected, f"production pixel position mismatch: {case}")
            self.assertEqual(p64_proposed[index * 9 + 5:index * 9 + 7], production,
                             f"P64 pixel position mismatch: {case}")
            self.assertEqual(p64_proposed[index * 9 + 7:index * 9 + 9],
                             [case[5] - case[-2]] * 2, f"noise line start mismatch: {case}")
            self.assertEqual(simplified, expected, f"pixel position mismatch: {case}")
            self.assertEqual(direct, control, f"direct-float position mismatch: {case}")
            if control != [0xffffffff, 0xffffffff] and control != expected:
                mismatches.append((case, control))
        self.assertTrue(any(case[0] == "consumer/generic-composite.json"
                            and case[1:6] == (7, 224, 0, 0.0, 81510)
                            and control == [raster.float_bits(-1), raster.float_bits(95)]
                            for case, control in mismatches),
                        "Expected real-preset FP32 position counterexample was not observed")

        descriptor_words = [word for _, mode, height, frame, field, sample, _, _ in cases
                            for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                         raster.float_bits(sample), *([0] * 13))]
        descriptor_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-descriptor.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        descriptor_candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-descriptor.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(descriptor_candidate)
        described, reference_device = raster.dispatch_words(descriptor_reference, descriptor_words, 18)
        selected, candidate_device = raster.dispatch_words(descriptor_candidate, described, 18)
        self.assertEqual(device, reference_device)
        self.assertEqual(device, candidate_device)
        for index, case in enumerate(cases):
            _, mode, height, frame, field, sample, offset, line = case
            if mode == 0:
                line_width = unprofiled_width
            else:
                profile = modes[mode - 1]
                threshold = profile["raster"].get("interlace_height_threshold", math.inf)
                scan = "interlaced" if height > threshold else "progressive"
                odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
                parity = "odd" if odd else "even"
                pair = profile.get("line_clocks", {"odd": profile["clocks_per_line"],
                                                   "even": profile["clocks_per_line"]})
                line_width = pair["odd" if line % 2 == 0 else "even"]
                for override in profile.get("line_overrides", []):
                    if override["scan"] == scan and override["field"] == parity and override["line"] == line + 1:
                        line_width = override["clocks"]
            expected = [raster.float_bits(value) for value in (offset, line, sample - offset, line_width)]
            actual_result = described[index * 18 + 14:index * 18 + 18]
            candidate_result = selected[index * 18 + 14:index * 18 + 18]
            self.assertEqual(actual_result, expected, f"production descriptor raster mismatch: {case}")
            self.assertEqual(candidate_result, expected, f"pixel descriptor raster mismatch: {case}")
        invalid = []
        for slot, value in ((4, raster.float_bits(-1.0)), (4, raster.float_bits(2**24)),
                            (5, raster.float_bits(0.0)), (5, raster.float_bits(float("nan"))),
                            (8, raster.float_bits(1.0)), (10, 0xfffffffe), (11, 2)):
            record = described[:18]
            record[slot] = value
            invalid.extend(record)
        rejected, _ = raster.dispatch_words(descriptor_candidate, invalid, 18)
        for index in range(len(invalid) // 18):
            self.assertEqual(rejected[index * 18 + 14:index * 18 + 18], [0xffffffff] * 4)

    def test_pixel_descriptor_clock_lines(self):
        """Check pixel-clock line ranges inside and beyond generated fields."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = list(_preset_profile_fields())
        fields.extend((0, height, frame, field) for height in (224, 448)
                      for frame in (0, 1) for field in (0.0, 1.0))
        cases = []
        unprofiled_width = int(raster.float_from_bits(width.profiles()[0][1]))
        for mode, height, frame, field in fields:
            if mode == 0:
                count, pair, overrides = 60, {"odd": unprofiled_width, "even": unprofiled_width}, {}
            else:
                profile = modes[mode - 1]
                threshold = profile["raster"].get("interlace_height_threshold", math.inf)
                scan = "interlaced" if height > threshold else "progressive"
                odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
                parity = "odd" if odd else "even"
                count = math.ceil(profile["field_lines"][scan][parity])
                nominal = profile["clocks_per_line"]
                pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
                overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                             if entry["scan"] == scan and entry["field"] == parity}
            for line in sorted({0, 1, count - 1, count, 511, 1023, 2047}):
                start = (line // 2) * (pair["odd"] + pair["even"]) + (line % 2) * pair["odd"]
                for override_line, clocks in overrides.items():
                    if override_line <= line:
                        start += clocks - pair["odd" if override_line % 2 else "even"]
                length = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                cases.append((mode, height, frame, field, line, start, length))
        descriptor_input = [word for mode, height, frame, field, _, _, _ in cases
                            for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                         raster.float_bits(0.0), *([0] * 13))]
        range_input = [word for mode, height, frame, field, line, _, _ in cases
                       for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                    raster.float_bits(line), *([0] * 6))]
        descriptor_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-descriptor.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        range_reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-pixel-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-pixel-descriptor-line.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        described, device = raster.dispatch_words(descriptor_reference, descriptor_input, 18)
        actual, other = raster.dispatch_words(range_reference, range_input, 11)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            described[index * 18 + 4] = raster.float_bits(case[4])
        selected, other = raster.dispatch_words(candidate, described, 18)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(case[-2]), raster.float_bits(case[-1])]
            expected_end = [expected[0], raster.float_bits(case[-2] + case[-1])]
            self.assertEqual(actual[index * 11 + 5:index * 11 + 7], expected_end, f"reference range: {case}")
            self.assertEqual(actual[index * 11 + 9:index * 11 + 11], expected_end, f"production range: {case}")
            self.assertEqual(selected[index * 18 + 16:index * 18 + 18], expected, f"descriptor range: {case}")
        invalid = []
        for slot, value in ((4, raster.float_bits(-1.0)), (4, raster.float_bits(2**24)),
                            (4, raster.float_bits(10000000.0)), (5, raster.float_bits(0.0))):
            record = described[:18]
            record[slot] = value
            invalid.extend(record)
        rejected, _ = raster.dispatch_words(candidate, invalid, 18)
        for index in range(len(invalid) // 18):
            self.assertEqual(rejected[index * 18 + 16:index * 18 + 18], [0xffffffff] * 2)

    def test_uniform_adjusted_raster_boundaries_and_positions(self):
        """Check split-width boundaries and inverse positions against exact binary32 inputs."""
        rates = (0.0, 16.0, 32.0, 25.0, 100.0)
        geometry_input = [word for mode in range(len(width.profiles())) for rate in rates
                          for word in (mode, raster.float_bits(rate), 0, 0)]
        vga_modes = {case[8] for case in _all_preset_presentation_cases()
                     if case[1] == "disp/crt-rgb-vga.json"
                     and case[7] == case[11]["TIMING_MODE"]}
        geometry_input.extend(word for mode in sorted(vga_modes) for step in range(1, 81)
                              for word in (mode, raster.float_bits(step / 10), 0, 0))
        includes = [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"]
        geometry_shader = vulkan_compute.compile_shader(Path("integration") / "adjusted-width.comp", includes)
        geometry_values, device = raster.dispatch_words(geometry_shader, geometry_input, 4)
        widths = {geometry_values[index + 2] for index in range(0, len(geometry_values), 4)}
        widths.update((raster.float_bits(1.0), 0x3ff386f4,
                       raster.float_bits(512.0), raster.float_bits(512.0) + 1,
                       raster.float_bits(16384.0) - 1))
        rng = random.Random(39271)
        widths.update(rng.randrange(raster.float_bits(1.0), raster.float_bits(512.0))
                      for _ in range(500))
        widths.update(rng.randrange(raster.float_bits(512.0), raster.float_bits(16384.0))
                      for _ in range(500))
        cases = []
        for width_bits in sorted(widths):
            value = raster.float_from_bits(width_bits)
            if not 1.0 <= value < 16384.0:
                continue
            exact = Fraction.from_float(value)
            lines = {0, 1, 2, 59, 190, 261, 313, 626, 1022, rng.randrange(1023)}
            for line in lines:
                boundary = math.ceil(line * exact)
                for sample in sorted({max(boundary - 1, 0), boundary, boundary + 1}):
                    if sample >= 16777216 or sample // exact > 1023:
                        continue
                    expected_line = sample // exact
                    start = math.ceil(expected_line * exact)
                    cases.append((width_bits, line, sample, boundary, sample - start, expected_line))
        words = [word for bits, line, sample, _, _, _ in cases
                 for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "uniform-split-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        production = vulkan_compute.compile_shader(Path("integration") / "uniform-production-raster.comp", includes)
        raster.require_no_fp64(candidate)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        production_words = [word for bits, line, sample, _, _, _ in cases
                            for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0, 0)]
        actual, production_device = raster.dispatch_words(production, production_words, 8)
        self.assertEqual((other, production_device), (device, device))
        corrections = 0
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[3:]]
            self.assertEqual(proposed[index * 7 + 3:index * 7 + 6], expected, case)
            self.assertEqual(actual[index * 8 + 3:index * 8 + 6], expected, case)
            self.assertEqual(actual[index * 8 + 6], 1, case)
            exact_width = Fraction.from_float(raster.float_from_bits(case[0]))
            self.assertEqual(actual[index * 8 + 7],
                             raster.float_bits(math.ceil((case[1] + 1) * exact_width) - case[3]), case)
            if proposed[index * 7 + 6] != expected[2]:
                corrections += 1
        self.assertGreater(len(cases), 10000)
        self.assertGreater(corrections, 0)

        controls = [
            (raster.float_bits(1.0) - 1, 1.0, 1.0, False, False),
            (raster.float_bits(1.0), 1.0, 1000.0, True, True),
            (raster.float_bits(16384.0), 1.0, 1000.0, True, True),
            (raster.float_bits(float("inf")), 0.0, 0.0, False, False),
            (raster.float_bits(512.0), 1024.0, 0.0, True, True),
            (raster.float_bits(512.0), 1025.0, 524288.0, True, True),
            (raster.float_bits(512.0), 0.5, 0.5, False, False),
            (raster.float_bits(512.0), 0.0, -1.0, True, False),
            (raster.float_bits(512.0), 0.0, 16777216.0, True, False),
        ]
        controls_input = [word for bits, line, sample, _, _ in controls
                          for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        results, _ = raster.dispatch_words(candidate, controls_input, 7)
        for index, case in enumerate(controls):
            self.assertEqual(results[index * 7 + 3] != 0xffffffff, case[3], case)
            self.assertEqual(results[index * 7 + 4] != 0xffffffff, case[4], case)

    def test_uniform_raster_representable_boundaries(self):
        """Check dynamic line bounds and inverse positions up to the binary32 integer limit."""
        limit = 2**24
        rng = random.Random(94811)
        widths = {raster.float_bits(value) for value in
                  (1.0, 1.5, 512.0, 2352.941162109375, 16384.0, float(limit), 1e20)}
        widths.update((raster.float_bits(1.0) + 1, raster.float_bits(16384.0) - 1, 1069684848))
        widths.update(rng.randrange(raster.float_bits(1.0), raster.float_bits(16384.0))
                      for _ in range(100))
        cases = []
        for bits in sorted(widths):
            exact = Fraction.from_float(raster.float_from_bits(bits))
            last_boundary = int(Fraction(limit) // exact)
            lines = {0, 1, 1024, 1250, max(0, last_boundary - 1), last_boundary, last_boundary + 1}
            for line in sorted(value for value in lines if value <= limit):
                boundary = math.ceil(line * exact)
                for sample in sorted({max(0, min(limit - 1, boundary + offset))
                                      for offset in (-1, 0, 1)}):
                    position_line = sample // exact
                    position_start = math.ceil(position_line * exact)
                    cases.append((bits, line, sample, boundary, sample - position_start, position_line))
            for _ in range(32):
                sample = rng.randrange(limit)
                position_line = sample // exact
                position_start = math.ceil(position_line * exact)
                cases.append((bits, position_line, sample, position_start,
                              sample - position_start, position_line))
        for bits, line in ((0x478c20ea, 155), (0x483851cb, 29),
                           (raster.float_bits(1.0) + 1, 2**23)):
            exact = Fraction.from_float(raster.float_from_bits(bits))
            boundary = math.ceil(line * exact)
            for sample in (boundary - 1, boundary, boundary + 1):
                position_line = sample // exact
                position_start = math.ceil(position_line * exact)
                cases.append((bits, line, sample, boundary, sample - position_start, position_line))
        words = [word for bits, line, sample, *_ in cases
                 for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "uniform-split-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual = []
        chunk_size = 64
        for start in range(0, len(words) // 7, chunk_size):
            chunk_cases = words[start * 7:(start + chunk_size) * 7]
            chunk, _ = raster.dispatch_words(shader, chunk_cases, 7)
            actual.extend(chunk)
        for index, case in enumerate(cases):
            boundary, offset, line = case[3:]
            expected_boundary = raster.float_bits(boundary) if boundary <= limit else 0xffffffff
            self.assertEqual(actual[index * 7 + 3], expected_boundary, case)
            self.assertEqual(actual[index * 7 + 4:index * 7 + 6],
                             [raster.float_bits(offset), raster.float_bits(line)], case)

    def test_vga_selectable_raster_domain(self):
        """Check UI rates and production fit gates for shipped VGA preset modes."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {(case[8], case[3][1], frame)
                  for case in _all_preset_presentation_cases()
                  if case[1] == "disp/crt-rgb-vga.json"
                  and case[7] == case[11]["TIMING_MODE"] for frame in (0, 1)}
        limits = {}
        for mode, height, frame in fields:
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            line_count = profile["field_lines"][scan][parity]
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            max_clocks = max(overrides.get(line, pair["odd" if line % 2 else "even"])
                             for line in range(1, math.ceil(line_count) + 1))
            limits[(mode, height, frame)] = (line_count, nominal, max_clocks)
        minimum, maximum, step = _vga_rate_parameters()
        self.assertEqual((minimum, maximum, step), (Fraction(0), Fraction(250), Fraction(1, 10)))
        ticks = int((maximum - minimum) / step)
        cases = [(mode, height, frame, tick)
                 for mode, height, frame in sorted(fields) for tick in range(ticks + 1)]
        words = [word for mode, height, frame, tick in cases
                 for word in (mode, raster.float_bits(height), frame,
                              raster.float_bits(float(minimum + tick * step)), 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "vga-selectable-raster-domain.comp",
            [vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 9)
        reached_low = []
        rejected_fit = []
        wider_fit = 0
        max_rates = {}
        raster_cases = []
        for index, (mode, height, frame, tick) in enumerate(cases):
            line_count, nominal, max_clocks = limits[(mode, height, frame)]
            value = raster.float_from_bits(actual[index * 9 + 4])
            input_fits, output_fits, raster_supported, output_fits_4096 = actual[index * 9 + 5:index * 9 + 9]
            self.assertEqual(output_fits, int(math.ceil(max_clocks * value / nominal) <= 2048
                                              and math.ceil(line_count) <= 512),
                             (mode, height, frame, tick, value))
            self.assertEqual(output_fits_4096, int(math.ceil(max_clocks * value / nominal) <= 4096
                                                   and math.ceil(line_count) <= 4096),
                             (mode, height, frame, tick, value))
            self.assertEqual(raster_supported, 1, (mode, height, frame, tick, value))
            if input_fits and output_fits and value < 512:
                reached_low.append((mode, tick, value))
            if not output_fits:
                rejected_fit.append((mode, tick, value))
            if output_fits_4096:
                max_rates[mode] = max(max_rates.get(mode, 0), tick)
                if not output_fits:
                    wider_fit += 1
                exact = Fraction.from_float(value)
                line = math.ceil(line_count) - 1
                boundary = math.ceil(line * exact)
                for sample in sorted({max(0, boundary - 1), boundary, boundary + 1}):
                    sample_line = sample // exact
                    start = math.ceil(sample_line * exact)
                    raster_cases.append((actual[index * 9 + 4], line, sample, boundary,
                                         sample - start, sample_line))
        self.assertTrue(reached_low)
        self.assertTrue(rejected_fit)
        self.assertGreater(wider_fit, 0)
        raster_input = [word for bits, line, sample, _, _, _ in raster_cases
                        for word in (bits, raster.float_bits(line), raster.float_bits(sample), 0, 0, 0, 0, 0)]
        production = vulkan_compute.compile_shader(
            Path("integration") / "uniform-production-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster_results, _ = raster.dispatch_words(production, raster_input, 8)
        for index, case in enumerate(raster_cases):
            expected = [raster.float_bits(value) for value in case[3:]]
            self.assertEqual(raster_results[index * 8 + 3:index * 8 + 6], expected, case)
            self.assertEqual(raster_results[index * 8 + 6], 1, case)
            exact_width = Fraction.from_float(raster.float_from_bits(case[0]))
            self.assertEqual(raster_results[index * 8 + 7],
                             raster.float_bits(math.ceil((case[1] + 1) * exact_width) - case[3]), case)
        report(f"\n4096x4096 presentation audit: {wider_fit} additional fitting field/rate cases; "
               f"{len(raster_cases)} raster positions; "
               f"maximum 0.1 MHz ticks by mode: {sorted(max_rates.items())}")

    def test_vga_4096_texture_filter(self):
        """Exercise the VGA filter with an actual larger input texture."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json" and case[7] == case[11]["TIMING_MODE"]:
                selected.setdefault((case[0], case[8], case[3]), case)
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        for case in selected.values():
            parameters = case[11]
            for rate in sorted({0.0, case[9], 40.0, 63.0, 64.0, 65.0, 250.0}):
                for x, y in ((0, 0), (2048, 100), (4095, 200), (100, 511), (100, 4095)):
                    values = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                              case[5], case[6], case[7], 0, 0.0, rate, 4096.0, 4096.0,
                              float(x), float(y), parameters["DISPLAY_CUTOFF"],
                              parameters["DISPLAY_STOPBAND"], 0.0, 0.0,
                              parameters.get("USER_MONOCHROME", 0.0)]
                    words = [value if index == 7 else raster.float_bits(value)
                             for index, value in enumerate(values)]
                    fits = _profile_presentation_oracle(case[8], case[3][1], 0, 0.0,
                                                        (4096, 4096), rate, modes, True)
                    records.append((case[0], case[8], rate, x, y, fits, words + [1]))
        self.assertTrue(records)
        while len(records) % 11:
            records.append(records[-1])
        words = [0] * 44 + [word for *_, record in records for word in record]
        data = struct.pack(f"<{len(words)}I", *words)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        shader = presentation_filter.compile_filter(False, False)
        reference = presentation_filter.compile_filter(
            False, False, reference_vga_raster=True)
        old_sampling = presentation_filter.compile_filter(
            False, False, reference_sampling=True)
        actual, device = vulkan_compute.execute_fragments(
            vertex, producer, shader, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        expected, other = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        previous, sampling_device = vulkan_compute.execute_fragments(
            vertex, producer, old_sampling, data, rows=len(records) // 11,
            buffer_words=len(words), source_size=(4096, 4096))
        self.assertEqual(device, other)
        self.assertEqual(device, sampling_device)
        self.assertEqual(actual, expected)
        pixels = list(struct.iter_unpack("<4I", actual))
        old_pixels = list(struct.iter_unpack("<4I", previous))
        self.assertEqual(len(pixels), len(records))
        magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
        for record, pixel in zip(records, pixels):
            self.assertEqual(pixel != magenta, bool(record[5]), record[:-1])
            self.assertTrue(all(math.isfinite(raster.float_from_bits(channel)) for channel in pixel),
                            record[:-1])
        for record, pixel, old_pixel in zip(records, pixels, old_pixels):
            self.assertEqual(pixel == magenta, old_pixel == magenta, record[:-1])
            for value, old_value in zip(pixel, old_pixel):
                self.assertLessEqual(abs(raster.float_from_bits(value)
                                         - raster.float_from_bits(old_value)), 1e-5, record[:-1])
        self.assertTrue(any(record[2] == 250.0 and not record[5] for record in records))
        self.assertTrue(any(record[2] == 40.0 and record[5] for record in records))
        self.assertTrue(any(record[2] == 40.0 and pixel not in ((0, 0, 0, 0), magenta)
                            for record, pixel in zip(records, pixels)))
        report(f"\n4096x4096 sampled texture: {len(records)} filter records")

    def test_uxga_85_raster_on_4096_domain(self):
        """Probe a hypothetical 1600x1200/85 Hz uniform raster at its last lines."""
        f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
        widths = []
        for rate in (229.5, 250.0):
            requested = f32(rate * 1e6)
            product = f32(2160.0 * requested)
            widths.append((rate, f32(product / 229500000.0)))
        cases = []
        for rate, value in widths:
            exact = Fraction.from_float(value)
            self.assertLessEqual(math.ceil(exact), 4096)
            self.assertLessEqual(math.ceil(1250 * exact), 4096 * 4096)
            for line in (0, 1, 1022, 1023, 1024, 1025, 1199, 1248, 1249):
                start = math.ceil(line * exact)
                end = math.ceil((line + 1) * exact)
                for sample in sorted({max(0, start - 1), start, start + 1}):
                    sample_line = sample // exact
                    sample_start = math.ceil(sample_line * exact)
                    cases.append((rate, value, line, sample, start, end - start,
                                  sample - sample_start, sample_line))
        words = [word for _, value, line, sample, *_ in cases
                 for word in (raster.float_bits(value), raster.float_bits(line),
                              raster.float_bits(sample), 0, 0, 0, 0, 0, 0, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "uxga-85-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 12)
        fast_ranges = 0
        fast_positions = 0
        for index, case in enumerate(cases):
            values = actual[index * 12 + 3:index * 12 + 12]
            self.assertEqual(values[:4], [raster.float_bits(value) for value in case[4:]], case)
            self.assertEqual(values[4:7], [1, 1, 1], case)
            direct_matches = values[7:9] == [raster.float_bits(value) for value in case[4:6]]
            self.assertTrue(direct_matches, case)
            fast_ranges += values[4]
            fast_positions += values[5]
        self.assertEqual(fast_ranges, len(cases))
        self.assertEqual(fast_positions, len(cases))
        report(f"\nUXGA/85 synthetic widths: {widths}; {len(cases)} raster cases; "
               f"{fast_ranges} fast ranges, {fast_positions} fast positions")

    def test_display_line_width_domains(self):
        """Check line clipping against JSON clocks and binary64 arithmetic."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[7] == case[11]["TIMING_MODE"]:
                for frame in (0, 1):
                    vga = case[1] == "disp/crt-rgb-vga.json"
                    fields[(case[8], case[3][1], frame, 0.0, vga)] = True
        records = []
        vga_modes = set()
        for mode, height, frame, field, vga in sorted(fields):
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd")) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            line_count = math.ceil(profile["field_lines"][scan][parity])
            if vga:
                vga_modes.add((mode, height, frame, field, nominal))
                lines = (0, 1, line_count - 1)
            else:
                lines = range(line_count)
            for line in lines:
                clocks = overrides.get(line + 1, pair["odd" if line % 2 == 0 else "even"])
                records.append((mode, height, frame, field, line, 16.0, nominal, clocks))
        for mode, height, frame, field, nominal in sorted(vga_modes):
            records.extend((mode, height, frame, field, 0, step / 10.0, nominal, nominal)
                           for step in range(2501))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-line-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        for start in range(0, len(records), 16384):
            batch = records[start:start + 16384]
            words = [word for mode, height, frame, field, line, rate, _, _ in batch
                     for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                                  line, raster.float_bits(rate), 0, 0, 0, 0)]
            actual, _ = raster.dispatch_words(shader, words, 10)
            for index, record in enumerate(batch):
                _, _, _, _, _, _, nominal, clocks = record
                base = index * 10
                self.assertEqual(actual[base + 7], raster.float_bits(clocks), record)
                width_value = raster.float_from_bits(actual[base + 6])
                product = float(Fraction(clocks) * Fraction.from_float(width_value))
                expected = math.ceil(float(Fraction.from_float(product) / nominal))
                self.assertEqual((actual[base + 8], actual[base + 9]),
                                 (raster.float_bits(expected), 1), record)

    def test_preset_nonuniform_adjusted_raster(self):
        """Check nonuniform SD boundaries and positions against JSON and rational widths."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        cases = []
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[7] == case[11]["TIMING_MODE"]:
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        fields.setdefault((case[8], case[3][1], frame, field), case[0])
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            if not overrides and pair["odd"] == pair["even"] == nominal:
                continue
            clocks = [0]
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            for rate in (16.0, 32.0):
                bits = raster.float_bits(rate)
                expected_width = raster.float_from_bits(raster.float_bits(
                    width.oracle(width.Case(mode, bits, 0, False, 0))))
                exact_width = Fraction.from_float(expected_width)
                boundaries = [math.ceil(Fraction(clock) * exact_width / nominal) for clock in clocks]
                for line, (start, end) in enumerate(zip(boundaries, boundaries[1:])):
                    for sample in sorted({start, (start + end) // 2, end - 1}):
                        cases.append((preset, mode, height, frame, field, bits, line, sample,
                                      expected_width, start, end - start, sample - start, line))
                for line in sorted({len(clocks) - 1, 511, 1023}):
                    starts = []
                    for boundary in (line, line + 1):
                        clock = (boundary // 2 * (pair["odd"] + pair["even"])
                                 + boundary % 2 * pair["odd"])
                        clock += sum(value - pair["odd" if number % 2 else "even"]
                                     for number, value in overrides.items() if number <= boundary)
                        starts.append(math.ceil(Fraction(clock) * exact_width / nominal))
                    cases.append((preset, mode, height, frame, field, bits, line, 0,
                                  expected_width, starts[0], starts[1] - starts[0], 0, 0))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, bits, line, sample, _, _, _, _, _ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field), bits,
                              raster.float_bits(line), raster.float_bits(sample), *([0] * 7))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "nonuniform-production-raster.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 14)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[8:13]]
            self.assertEqual(actual[index * 14 + 7:index * 14 + 12], expected, case)
            self.assertEqual(actual[index * 14 + 12:index * 14 + 14], [1, 1], case)

    def test_working_raster_rejects_unsupported_geometry(self):
        """Reject invalid or out-of-field working raster inputs explicitly."""
        end = math.ceil(Fraction(131 * (1364 + 1368) * 512, 1364))
        cases = [
            (512.0, 0, 0, 0.0, end - 1, True, True),
            (512.0, 0, 0, 261.0, end, True, False),
            (511.0, 0, 0, 0.0, 0.0, False, False),
            (512.0, 0, 0, 1024.0, 0.0, False, True),
            (512.0, 0, 0, 0.5, 0.5, False, False),
            (512.0, -2, 0, 0.0, 0.0, False, False),
            (float("inf"), -1, 0, 0.0, 0.0, False, False),
            (float("nan"), -1, 0, 0.0, 0.0, False, False),
            (512.0, -1, 0, 0.0, float("nan"), True, False),
            (512.0, -1, 0, 0.0, float("inf"), True, False),
            (512.0, -1, 0, 0.0, 2**24, True, False),
            (1e20, -1, 0, 0.0, 1.0, False, True),
            (1.0, -1, 0, 1025.0, 1025.0, True, True),
        ]
        words = [word for value, span, count, line, sample, _, _ in cases
                 for word in (raster.float_bits(value), span & 0xffffffff, count,
                              raster.float_bits(line), raster.float_bits(float(sample)), *([0] * 6))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 11 + 5:index * 11 + 7],
                             [int(case[5]), int(case[6])], case)

    def test_uniform_working_line_range_boundaries(self):
        """Check supported uniform working ranges against exact binary32 products."""
        limit = 2**24
        rng = random.Random(16817)
        pairs = [(raster.float_bits(width), line) for width, line in (
            (1.0, 0.0), (1.0, float(limit)), (1.5, 2.0),
            (float(limit), 0.0), (1e20, 0.0), (float("inf"), 0.0),
            (float("nan"), 0.0), (512.0, -1.0), (512.0, 0.5),
            (512.0, float("nan")), (512.0, float("inf")))]
        pairs.extend(((0x478c20ea, 155.0), (0x483851cb, 29.0),
                      (raster.float_bits(1.0) + 1, float(2**23))))
        for _ in range(1500):
            bits = rng.randrange(raster.float_bits(1.0), raster.float_bits(float(limit)) + 1)
            exact = Fraction.from_float(raster.float_from_bits(bits))
            last = int(Fraction(limit) // exact)
            pairs.append((bits, float(rng.choice((0, max(0, last - 1), last, rng.randrange(last + 1))))))
        words = [word for bits, line in pairs
                 for word in (bits, 0xffffffff, 0, raster.float_bits(line), 0, *([0] * 6))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-domain.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (bits, line) in enumerate(pairs):
            value = raster.float_from_bits(bits)
            next_line = raster.float_from_bits(raster.float_bits(line + 1.0))
            supported = (math.isfinite(value) and value >= 1.0 and math.isfinite(line)
                         and 0.0 <= line <= limit and line.is_integer()
                         and next_line <= limit)
            if supported:
                exact = Fraction.from_float(value)
                start = math.ceil(Fraction.from_float(line) * exact)
                end = math.ceil(Fraction.from_float(next_line) * exact)
                supported = end <= limit
            expected = ([raster.float_bits(start), raster.float_bits(end - start)]
                        if supported else [0xffffffff, 0xffffffff])
            self.assertEqual(actual[index * 11 + 5], int(supported), (bits, line))
            self.assertEqual([actual[index * 11 + 7], actual[index * 11 + 10]], expected, (bits, line))

    def test_preset_working_raster_field_ends(self):
        """Check DSP/IQ field endpoints and clamp previous-line bounds from JSON clocks."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                continue
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    fields.setdefault((case[8], case[3][1], frame, field), case[0])
        cases = []
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            scan = ("interlaced" if height > profile["raster"].get("interlace_height_threshold", math.inf)
                    else "progressive")
            parity = "odd" if (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(math.ceil(profile["field_lines"][scan][parity])):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            full = raster.float_from_bits(raster.float_bits(
                width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0))))
            storage_clocks, _ = _field_clock_sum(mode, height, frame, field)
            full_length = math.ceil(Fraction(storage_clocks) * Fraction.from_float(full) / nominal)
            for iq in (False, True):
                adjusted = full * (0.5 if iq else 1.0)
                length = math.ceil(full_length / 2) if iq else full_length
                boundaries = [math.ceil(Fraction(clock) * Fraction.from_float(adjusted) / nominal)
                              for clock in clocks]
                for last in (False, True):
                    sample = length - 1 if last else 0
                    line = bisect_right(boundaries, sample) - 1
                    self.assertLess(line, len(clocks) - 1, (preset, mode, height, iq, sample))
                    previous = line - 1 if line > 0 else 1
                    cases.append((preset, mode, height, frame, field, iq, last, adjusted, length,
                                  sample - boundaries[line], line, boundaries[previous],
                                  boundaries[previous + 1] - boundaries[previous], boundaries[line]))
        self.assertTrue(cases)
        words = [word for _, mode, height, frame, field, iq, last, *_ in cases
                 for word in (mode, raster.float_bits(height), frame, raster.float_bits(field),
                              int(iq), int(last), *([0] * 8))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "working-raster-field-end.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 14)
        for index, case in enumerate(cases):
            expected = [raster.float_bits(value) for value in case[7:13]] + [case[13], 1]
            self.assertEqual(actual[index * 14 + 6:index * 14 + 14], expected, case)

    def test_preset_working_raster_boundaries(self):
        """Audit fixed-rate raster boundaries using the adjusted width."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                continue
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    fields.setdefault((case[8], case[3][1], frame, field), case[0])
        selected = []
        for (mode, height, frame, field), preset in fields.items():
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold", math.inf)
            scan = "interlaced" if height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd") + int(field > 0.5)) % 2
            parity = "odd" if odd else "even"
            lines = math.ceil(profile["field_lines"][scan][parity])
            nominal = profile["clocks_per_line"]
            pair = profile.get("line_clocks", {"odd": nominal, "even": nominal})
            overrides = {entry["line"]: entry["clocks"] for entry in profile.get("line_overrides", [])
                         if entry["scan"] == scan and entry["field"] == parity}
            clocks = [0]
            for line in range(lines):
                clocks.append(clocks[-1] + overrides.get(
                    line + 1, pair["odd" if line % 2 == 0 else "even"]))
            for mhz in (16.0, 32.0):
                rate = raster.float_bits(mhz)
                exact_width = width.oracle(width.Case(mode, rate, 0, False, 0))
                adjusted = raster.float_from_bits(raster.float_bits(exact_width))
                for line in range(lines):
                    boundaries = []
                    for clock in (clocks[line], clocks[line + 1]):
                        product = float(Fraction(clock) * Fraction.from_float(adjusted))
                        boundaries.append(math.ceil(float(Fraction.from_float(product) / nominal)))
                    selected.append((preset, mode, rate, height, frame, field, line,
                                     adjusted, tuple(boundaries)))
        self.assertTrue(selected)
        words = [word for _, mode, rate, height, frame, field, line, _, _ in selected
                 for word in (mode, rate, raster.float_bits(height), frame,
                              raster.float_bits(field), raster.float_bits(line), *([0] * 6))]
        audit = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "adjusted-raster-audit.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        values, _ = raster.dispatch_words(audit, words, 12)
        direct_mismatches = []
        split_count = 0
        for index, case in enumerate(selected):
            preset, mode, rate, height, frame, field, line, adjusted, bounds = case
            width_bits, start, end, direct, split = values[index * 12 + 6:index * 12 + 11]
            self.assertEqual(width_bits, raster.float_bits(adjusted), case)
            self.assertEqual((start, end), tuple(raster.float_bits(value) for value in bounds), case)
            self.assertEqual(values[index * 12 + 11], bounds[0], f"noise line start: {case}")
            if direct != raster.float_bits(bounds[1]):
                direct_mismatches.append(case)
            if split != 0xffffffff:
                split_count += 1
                self.assertEqual(split, raster.float_bits(bounds[1]), case)
        self.assertGreater(split_count, 0)
        self.assertTrue(any(case[0] == "arcade/m6.json" and case[1] == 13
                            and case[2] == raster.float_bits(32.0) and case[6] == 190
                            and case[8][1] == 392890 for case in direct_mismatches))


if __name__ == "__main__":
    unittest.main()
