"""Check field-rate calculations and their consumers."""

from fractions import Fraction
import math
import os
from pathlib import Path
import random
import struct
import unittest
import json

from experiments.harness import pseudo64_field_rate_experiment as field_rate
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import presentation_filter
from harness import vulkan_compute

from shader_tests.consumer_precision.support import (
    _all_preset_presentation_cases,
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFieldRatePrecisionTests(unittest.TestCase):
    """Check field-rate calculations and their consumers."""

    def test_profile_field_rate_limb_candidate(self):
        """Compare the bounded field-rate limb candidate with the FP64 contract."""
        cases = []
        profile_modes = [
            mode_data for profile in json.loads(
                (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8")
            )["profiles"] for mode_data in profile["modes"]
        ]
        for mode_index, profile in enumerate(profile_modes, 1):
            heights = set()
            for scan in profile["field_lines"].values():
                heights.update((float(scan["even"]), float(scan["odd"])))
            for height in sorted(heights):
                for frame_count in (0, 1, 7):
                    for field_odd in (0.0, 1.0):
                        for subframes in (1, 2, 3, 4):
                            cases.append((mode_index, raster.float_bits(height),
                                          frame_count, raster.float_bits(field_odd),
                                          subframes))
        words = [word for mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertEqual(device, other)
        mismatches = 0
        first = None
        worst = None
        worst_distance = -1
        for index, case in enumerate(cases):
            reference_bits = actual[index * 7 + 5]
            candidate_bits = proposed[index * 7 + 5]
            if reference_bits != candidate_bits:
                mismatches += 1
                distance = abs(reference_bits - candidate_bits)
                if first is None:
                    first = (case, reference_bits, candidate_bits)
                if distance > worst_distance:
                    worst_distance = distance
                    worst = (case, reference_bits, candidate_bits)
                with self.subTest(case=case):
                    self.assertNotEqual(reference_bits, candidate_bits)
        self.assertGreater(len(cases), 100)
        self.assertEqual(mismatches, 0, f"first={first}, worst={worst}")

    def test_profile_field_rate_invalid_domains(self):
        """Reject invalid modes, heights and zero subframes explicitly."""
        cases = (
            (0xffffffff, raster.float_bits(240.0), 0, raster.float_bits(0.0), 1),
            (1, raster.float_bits(0.0), 0, raster.float_bits(0.0), 1),
            (1, raster.float_bits(240.0), 0, raster.float_bits(0.0), 0),
            (1, raster.float_bits(float("inf")), 0, raster.float_bits(0.0), 1),
        )
        words = [word for mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes, 0, 0)]
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        results, _ = raster.dispatch_words(candidate, words, 7)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(results[index * 7 + 5] & 0x7fffffff,
                                 0x7fc00000 & 0x7fffffff)

    def test_field_rate_precomputed_lookup(self):
        """Check all documented field states and supported shader-subframe counts."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        cases = []
        mode_index = 0
        for profile in profiles:
            for mode in profile["modes"]:
                mode_index += 1
                heights = {output["size"][1] for output in profile["output_modes"]
                           if mode["name"] in output["timing_modes"]}
                for height in sorted(heights):
                    for frame in (0, 1):
                        for field in (0.0, 1.0):
                            for subframes in range(1, 17):
                                cases.append((mode_index, raster.float_bits(float(height)), frame,
                                              raster.float_bits(field), subframes))
        words = [word for case in cases for word in (*case, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("unit") / "profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertEqual(device, other)
        modes = [mode for profile in profiles for mode in profile["modes"]]
        covered = set()
        for index, (mode, height, frame, field, subframes) in enumerate(cases):
            profile = modes[mode - 1]
            threshold = profile["raster"].get("interlace_height_threshold")
            scan = ("interlaced" if threshold is not None
                    and raster.float_from_bits(height) > threshold else "progressive")
            odd = (frame + int(profile["first_field"] == "odd")
                   + int(raster.float_from_bits(field) > 0.5)) % 2
            clocks = profile["field_clocks"][scan]["odd" if odd else "even"]
            covered.add((mode, clocks, subframes))
            pixel_clock = float(width.profiles()[mode][0])
            rate = float(Fraction.from_float(pixel_clock) / clocks)
            expected = raster.float_bits(float(Fraction.from_float(rate) * subframes))
            self.assertEqual(actual[index * 7 + 5], expected, f"production case {index}")
            self.assertEqual(proposed[index * 7 + 6], expected, f"production lookup case {index}")
        expected_coverage = {(mode, clocks, subframes)
                             for mode, profile in enumerate(modes, 1)
                             for scan in profile["field_clocks"].values()
                             for clocks in scan.values() for subframes in range(1, 17)}
        self.assertEqual(covered, expected_coverage)
        for subframes, rate in ((1, 50.0), (2, 100.0)):
            case = (8, raster.float_bits(288.0), 0, raster.float_bits(0.0), subframes)
            self.assertEqual(actual[cases.index(case) * 7 + 5], raster.float_bits(rate))

    def test_realized_field_rate_preset_integrations(self):
        """Require exact field rates for shipped profile parameter integrations."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        cases = []
        mode_index = 0
        for profile in profiles:
            for mode in profile["modes"]:
                mode_index += 1
                heights = {output["size"][1] for output in profile["output_modes"]
                           if mode["name"] in output["timing_modes"]}
                for height in sorted(heights):
                    for frame_count in (0, 1):
                        for field_odd in (0.0, 1.0):
                            for subframe_count in (1, 2, 3, 4):
                                cases.append((profile["name"], mode_index,
                                              raster.float_bits(float(height)),
                                              frame_count, raster.float_bits(field_odd),
                                              subframe_count))
        self.assertTrue(cases)
        words = [word for preset, mode, height, frame, field, subframes in cases
                 for word in (mode, height, frame, field, subframes, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-field-rate-float.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(control)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        narrowed, control_device = raster.dispatch_words(control, words, 7)
        self.assertEqual(device, other)
        self.assertEqual(device, control_device)
        mismatches = []
        control_mismatches = []
        reordered_mismatches = []
        modes = [mode for profile in profiles for mode in profile["modes"]]
        for index, case in enumerate(cases):
            _, mode, height, frame, field, subframes = case
            profile = modes[mode - 1]
            source_height = raster.float_from_bits(height)
            threshold = profile["raster"].get("interlace_height_threshold")
            scan = "interlaced" if threshold is not None and source_height > threshold else "progressive"
            odd = (frame + int(profile["first_field"] == "odd")
                   + int(raster.float_from_bits(field) > 0.5)) % 2
            clocks = profile["field_clocks"][scan]["odd" if odd else "even"]
            pixel_clock = float(width.profiles()[mode][0])
            rate = float(Fraction.from_float(pixel_clock) / Fraction(str(clocks)))
            expected = raster.float_bits(float(Fraction.from_float(rate) * subframes))
            reference_bits = actual[index * 7 + 5]
            candidate_bits = proposed[index * 7 + 5]
            if reference_bits != expected or candidate_bits != expected:
                mismatches.append((case, expected, reference_bits, candidate_bits))
            if narrowed[index * 7 + 5] != expected:
                control_mismatches.append((case, expected, narrowed[index * 7 + 5]))
            if narrowed[index * 7 + 6] != expected:
                reordered_mismatches.append((case, expected, narrowed[index * 7 + 6]))
        self.assertEqual(mismatches, [], f"realized-preset mismatches: {mismatches[:5]}")
        self.assertTrue(control_mismatches, "The FP32 field-rate control found no counterexample")
        self.assertTrue(reordered_mismatches, "The reordered field-rate control found no counterexample")

        gate_mismatches = []
        for index, (preset, mode, height, frame, field, subframes) in enumerate(cases):
            reference_rate = raster.float_from_bits(actual[index * 7 + 5])
            candidate_rate = raster.float_from_bits(proposed[index * 7 + 5])
            if reference_rate > 0.0 and candidate_rate > 0.0:
                reference_pal = reference_rate <= 55.0
                candidate_pal = candidate_rate <= 55.0
                if reference_pal != candidate_pal:
                    gate_mismatches.append((cases[index], reference_rate, candidate_rate))
        self.assertEqual(gate_mismatches, [])

    def test_field_rate_framev_and_phosphor_consumers(self):
        """Check field-rate substitutions through the production caller calculations."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        cases = []
        mode_index = 0
        for profile in profiles:
            for mode in profile["modes"]:
                mode_index += 1
                heights = {output["size"][1] for output in profile["output_modes"]
                           if mode["name"] in output["timing_modes"]}
                for height in sorted(heights):
                    for frame in (0, 1):
                        for field in (0.0, 1.0):
                            for total in (1, 2, 3, 4):
                                cases.append((mode_index, mode, height, frame, field, total))
        words = []
        for mode, _, height, frame, field, total in cases:
            for subframes in (1, total):
                words.extend((mode, raster.float_bits(float(height)), frame,
                              raster.float_bits(field), subframes, 0, 0))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-field-rate.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             raster.ROOT / "tests" / "experiments" / "shadercases" / "unit",
             field_rate.generated_profile_include()],
        )
        lookup = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-field-rate-lookup.comp",
            [field_rate.generated_profile_include(), field_rate.generated_lookup_include()])
        raster.require_no_fp64(candidate)
        raster.require_no_fp64(lookup)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        precomputed, lookup_device = raster.dispatch_words(lookup, words, 7)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, other)
        self.assertEqual(device, lookup_device)

        inputs = []
        expected = []
        for index, (mode_index, mode, height, frame, field, total) in enumerate(cases):
            rates = (actual[index * 14 + 5], actual[index * 14 + 12],
                     proposed[index * 14 + 5], proposed[index * 14 + 12])
            self.assertEqual(rates[:2], rates[2:], f"field-rate case {cases[index]}")
            lookup_rates = (precomputed[index * 14 + 5], precomputed[index * 14 + 12])
            self.assertEqual(rates[:2], lookup_rates, f"field-rate lookup case {cases[index]}")
            rates = (*rates[:2], *lookup_rates)
            threshold = mode["raster"].get("interlace_height_threshold")
            interlaced = threshold is not None and height > threshold
            scan = "interlaced" if interlaced else "progressive"
            parity = "odd" if (frame + int(mode["first_field"] == "odd") + int(field > 0.5)) % 2 else "even"
            clocks = mode["field_clocks"][scan][parity]
            pixel_clock = float(width.profiles()[mode_index][0])
            rate = float(Fraction.from_float(pixel_clock) / Fraction(str(clocks)))
            self.assertEqual(rates[:2], (raster.float_bits(rate),
                                        raster.float_bits(float(Fraction.from_float(rate) * total))))
            field_height = float(mode["field_lines"][scan][parity])
            full_height = (sum(mode["field_lines"]["interlaced"].values())
                           if interlaced else field_height)
            for refresh in (0.0, 1.0, 2.0):
                for current in sorted({0, 1, total - 1, total}):
                    inputs.extend((*rates, raster.float_bits(field_height), raster.float_bits(full_height),
                                   raster.float_bits(float(interlaced)), raster.float_bits(float(parity == "odd")),
                                   raster.float_bits(refresh), total, current, *([0] * 18)))
                    effective = refresh > 1.5 or (refresh > 0.5 and raster.float_from_bits(rates[0]) <= 55.0)
                    offset = current if interlaced and total > 1 and effective else 0
                    tau = tuple(raster.float_bits(raster.float_from_bits(rates[1]) * factor)
                                for factor in (0.25, 0.5, 1.0))
                    expected.append((raster.float_bits(float(effective)), raster.float_bits(float(offset)), tau))
        shader = vulkan_compute.compile_shader(
            Path("integration") / "field-rate-callers.comp", [raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        results, caller_device = raster.dispatch_words(shader, inputs, 29)
        self.assertEqual(device, caller_device)
        self.assertGreater(len(expected), len(cases) * 3)
        for index, (effective, offset, tau) in enumerate(expected):
            output = results[index * 29 + 11:index * 29 + 20]
            self.assertEqual(output, results[index * 29 + 20:index * 29 + 29], f"caller case {index}")
            self.assertEqual(output[:2], [effective, offset], f"FrameV case {index}")
            self.assertEqual(output[3:6], list(tau), f"phosphor case {index}")
            self.assertTrue(all(math.isfinite(raster.float_from_bits(value))
                                for value in (output[2], *output[6:])), f"nonfinite output in case {index}")

    def test_noise_iq_half_width(self):
        """Check unclamped IQ width scaling in shipped noise-frame callers."""
        cases = []
        root = raster.ROOT / "presetdata"
        for case in _all_preset_presentation_cases():
            preset = json.loads((root / "input" / case[0]).read_text(encoding="utf-8"))
            pipelines = [json.loads((root / "pipelines" / name).read_text(encoding="utf-8"))
                         for name in preset["pipelines"]]
            if not any("noise-txrx-iq" in pipeline.get("shaders", {}).values()
                       for pipeline in pipelines):
                continue
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            adjusted = raster.float_from_bits(raster.float_bits(input_width))
            expected = raster.double_bits(float(Fraction.from_float(adjusted) / 2))
            cases.append((0, case[8], raster.float_bits(float(case[3][1])), expected, case[0]))
        self.assertTrue(cases)
        realized_count = len(cases)
        low = raster.double_bits(1.0)
        high = raster.double_bits(float(2**31))
        rng = random.Random(42034)
        widths = {bits + offset for value in (1.0, 2.0, float(2**31))
                  for bits in (raster.double_bits(value),) for offset in (-1, 0, 1)
                  if low <= bits + offset <= high}
        widths.update(rng.randrange(low, high + 1) for _ in range(4096))
        for bits in sorted(widths):
            value = struct.unpack("<d", struct.pack("<Q", bits))[0]
            expected = raster.double_bits(float(Fraction.from_float(value) / 2))
            cases.append((1, bits & 0xffffffff, bits >> 32, expected, hex(bits)))
        words = [word for kind, first, second, _, _ in cases
                 for word in (kind, first, second, 0, 0, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-noise-iq-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-noise-iq-width.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration", width.generated_width_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 7)
        proposed, other = raster.dispatch_words(candidate, words, 7)
        self.assertIn("Vulkan GPU", device)
        self.assertEqual(device, other)
        for index, (_, mode, _, expected, label) in enumerate(cases):
            offset = index * 7
            reference_bits = actual[offset + 3] | actual[offset + 4] << 32
            candidate_bits = proposed[offset + 3] | proposed[offset + 4] << 32
            self.assertEqual((reference_bits, candidate_bits), (expected, expected),
                             f"IQ width case {label}")
            narrowed_bits = actual[offset + 5] | actual[offset + 6] << 32
            if index < realized_count:
                self.assertEqual(narrowed_bits, expected, f"adjusted IQ width case {label}, mode {mode}")
        invalid = [raster.double_bits(value) for value in (0.0, -1.0, float("inf"), float("nan"))]
        invalid.extend((low - 1, high + 1))
        invalid_words = [word for bits in invalid
                         for word in (1, bits & 0xffffffff, bits >> 32, 0, 0, 0, 0)]
        invalid_words.extend((0, 0xffffffff, raster.float_bits(240.0), 0, 0, 0, 0))
        rejected, reject_device = raster.dispatch_words(candidate, invalid_words, 7)
        self.assertEqual(device, reject_device)
        for index in range(len(invalid) + 1):
            self.assertEqual(rejected[index * 7 + 3:index * 7 + 5], [0xffffffff, 0xffffffff])

    def test_ycc_frame_delta_for_catalog_and_invalid_modes(self):
        """Fixed SD filters use a half ratio and invalid profiles remain invalid."""
        modes = [-1, *range(len(width.profiles())), len(width.profiles())]
        words = [word for mode in modes for word in (mode & 0xffffffff, 0, 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "display-ycc-frame-delta.comp",
            [vulkan_compute.generate_timing_include(),
             presentation_filter._filter_taps(), raster.ROOT / "shaders" / "include"],
        )
        actual, _ = raster.dispatch_words(shader, words, 4)
        for index, mode in enumerate(modes):
            ydelta, cdelta, input_width = (
                raster.float_from_bits(value) for value in actual[index * 4 + 1:index * 4 + 4])
            if 0 <= mode < len(width.profiles()):
                self.assertEqual((ydelta, cdelta), (0.5, 0.5), f"mode {mode}")
                self.assertTrue(math.isfinite(input_width) and input_width >= 1.0)
            else:
                self.assertTrue(math.isnan(ydelta) and math.isnan(cdelta) and math.isnan(input_width))


if __name__ == "__main__":
    unittest.main()
