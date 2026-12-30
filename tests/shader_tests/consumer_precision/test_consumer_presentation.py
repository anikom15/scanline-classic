"""Check presentation, filtering, and beam setup."""

from fractions import Fraction
import math
import os
from pathlib import Path
import struct
import unittest
import json

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import presentation_filter
from harness.quiet import report
from harness import timing_texture
from harness import vulkan_compute

from shader_tests.consumer_precision.support import (
    _all_preset_presentation_cases,
    _field_clock_sum,
    _preset_presentation_cases,
    _preset_profile_fields,
    _profile_presentation_oracle,
    _vga_boundary_rates,
    _vga_rate_parameters,
)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPresentationPrecisionTests(unittest.TestCase):
    """Check presentation, filtering, and beam setup."""

    def test_display_delta_priority_controls(self):
        """Compare production Delta with direct float and algebraic controls."""
        preset_cases = _all_preset_presentation_cases()
        minimum, maximum, step = _vga_rate_parameters()
        ticks = (maximum - minimum) / step
        if ticks.denominator != 1:
            raise ValueError("Unsupported VGA sample-rate range")
        selected = {}
        for case in preset_cases:
            vga = case[1] == "disp/crt-rgb-vga.json"
            selected.setdefault((case[8], vga), case[3][1])
        selected[(0, False)] = 240
        selected[(0, True)] = 240
        cases = []
        for (mode, vga), height in sorted(selected.items()):
            rates = (float(minimum + tick * step) for tick in range(ticks.numerator + 1)) if vga else (16.0,)
            cases.extend((mode, float(height), rate, vga) for rate in rates)
        self.assertTrue(any(vga for _, _, _, vga in cases))
        words = [word for mode, height, rate, vga in cases
                 for word in (mode, raster.float_bits(height), raster.float_bits(rate), int(vga),
                              *([0] * 12))]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-display-delta.comp",
            [vulkan_compute.generate_timing_include(),
             presentation_filter._filter_taps(), raster.ROOT / "shaders" / "include"],
        )
        results, device = raster.dispatch_words(shader, words, 16)
        self.assertIn("Vulkan GPU", device)
        sd_cases = [(index, case) for index, case in enumerate(cases) if not case[3]]
        delta_shader = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-sd-delta.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(delta_shader)
        delta_words = [word for _, (mode, _, _, _) in sd_cases for word in (mode, 0)]
        delta_results, delta_device = raster.dispatch_words(delta_shader, delta_words, 2)
        self.assertEqual(device, delta_device)
        vga_cases = [(index, case) for index, case in enumerate(cases) if case[3]]
        vga_words = []
        for case_index, case in vga_cases:
            reference = results[case_index * 16:case_index * 16 + 16]
            nominal = width.decode_double(reference, 7)
            self.assertEqual(nominal, int(nominal), f"nonintegral VGA nominal width: {case}")
            self.assertGreaterEqual(nominal, 1)
            self.assertLess(nominal, 1 << 24)
            vga_words.extend((*reference[9:11], int(nominal), 0))
        vga_shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-vga-delta.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(vga_shader)
        vga_results, vga_device = raster.dispatch_words(vga_shader, vga_words, 4)
        self.assertEqual(device, vga_device)
        for candidate_index, (case_index, case) in enumerate(vga_cases):
            self.assertEqual(vga_results[candidate_index * 4 + 3], results[case_index * 16 + 4],
                             f"VGA Delta mismatch: {case}")
        nominals = sorted({vga_words[index + 2] for index in range(0, len(vga_words), 4)})
        boundary_cases = set()
        for nominal in nominals:
            for value in (1.0, math.nextafter(1.0, math.inf), 2.0, float(nominal),
                          19285.0, math.nextafter(19285.0, 0.0)):
                boundary_cases.add((value, nominal))
            for ratio in (1.0 / nominal, 0.5, 1.0, 2.0, 8.0, 19285.0 / nominal):
                bits = raster.float_bits(ratio)
                midpoint = (raster.float_from_bits(bits) + raster.float_from_bits(bits + 1)) / 2
                width_at_midpoint = midpoint * nominal
                for value in (math.nextafter(width_at_midpoint, 0.0), width_at_midpoint,
                              math.nextafter(width_at_midpoint, math.inf)):
                    if 1.0 <= value <= 19285.0:
                        boundary_cases.add((value, nominal))
        boundary_cases = sorted(boundary_cases)
        boundary_words = [word for value, nominal in boundary_cases
                          for bits in (raster.double_bits(value),)
                          for word in (bits & 0xffffffff, bits >> 32, nominal, 0)]
        boundary_results, boundary_device = raster.dispatch_words(vga_shader, boundary_words, 4)
        self.assertEqual(device, boundary_device)
        for index, (value, nominal) in enumerate(boundary_cases):
            ratio = float(Fraction.from_float(value) / nominal)
            self.assertEqual(boundary_results[index * 4 + 3], raster.float_bits(ratio),
                             f"VGA midpoint Delta mismatch: {(value, nominal)}")
        for half_index, (case_index, case) in enumerate(sd_cases):
            reference = results[case_index * 16:case_index * 16 + 16]
            self.assertEqual(delta_results[half_index * 2 + 1], reference[4], f"SD Delta mismatch: {case}")
        geometry_shader = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        geometry_cases = sorted({(mode, raster.float_bits(rate if vga else 16.0))
                                 for mode, _, rate, vga in cases})
        geometry_words = [word for mode, rate in geometry_cases for word in (mode, rate, 0, 0)]
        geometry_results, geometry_device = raster.dispatch_words(geometry_shader, geometry_words, 4)
        self.assertEqual(device, geometry_device)
        adjusted = {case: raster.float_from_bits(geometry_results[index * 4 + 2])
                    for index, case in enumerate(geometry_cases)}
        narrowed_mismatches = {False: [], True: []}
        fitting_vga_mismatches = []
        simplified_mismatches = []
        for index, (mode, height, rate, vga) in enumerate(cases):
            output = results[index * 16:index * 16 + 16]
            input_width = width.decode_double(output, 7)
            output_width = width.decode_double(output, 9)
            expected_input = (raster.float_from_bits(width.profiles()[mode][1]) if vga
                              else raster.float_from_bits(raster.float_bits(width.oracle(
                                  width.Case(mode, raster.float_bits(32.0), 0, False, 0)))))
            expected_output = adjusted[(mode, raster.float_bits(rate if vga else 16.0))]
            self.assertEqual((input_width, output_width), (expected_input, expected_output))
            expected = raster.float_bits(float(Fraction.from_float(output_width)
                                               / Fraction.from_float(max(input_width, 1.0))))
            self.assertEqual(output[4], expected, f"Delta mismatch: {cases[index]}")
            self.assertEqual(output[6], expected, f"corrected Delta mismatch: {cases[index]}")
            if not vga:
                self.assertEqual(output[4], raster.float_bits(0.5), f"SD half mismatch: {cases[index]}")
            if output[4] != output[5]:
                narrowed_mismatches[vga].append((cases[index], output[4], output[5]))
                if vga and mode != 0 and output_width <= 2048.0:
                    fitting_vga_mismatches.append(cases[index])
            if vga and output[4] != output[15]:
                simplified_mismatches.append((cases[index], output[4], output[15]))
        self.assertTrue(narrowed_mismatches[False], "Expected SD direct-division rounding controls")
        self.assertTrue(narrowed_mismatches[True], "The VGA direct-float control found no counterexample")
        self.assertTrue(fitting_vga_mismatches, "No fitted VGA direct-division counterexample")
        self.assertTrue(simplified_mismatches, "The VGA algebraic float control found no counterexample")

    def test_profile_presentation_dispatch_and_fallback(self):
        """Check generated fast and fallback decisions against profile clock data."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        records = []
        expected = []
        for mode_index, mode in enumerate(modes, 1):
            nominal = mode["clocks_per_line"]
            threshold = mode["raster"].get("interlace_height_threshold")
            scans = [("progressive", threshold or 240)]
            if threshold is not None:
                scans.append(("interlaced", threshold + 1))
            for scan, height in scans:
                for frame in (0, 1):
                    odd = (frame + int(mode["first_field"] == "odd")) % 2
                    parity = "odd" if odd else "even"
                    fields = mode["field_lines"].get(scan, mode["field_lines"]["progressive"])
                    count = math.ceil(fields[parity])
                    pair = mode.get("line_clocks", {"odd": nominal, "even": nominal})
                    clocks = [pair["odd" if line % 2 == 0 else "even"] for line in range(count)]
                    lines = {0, count - 1}
                    for override in mode.get("line_overrides", []):
                        if override["scan"] == scan and override["field"] == parity:
                            clocks[override["line"] - 1] = override["clocks"]
                            lines.update((override["line"] - 1, override["line"]))
                    cumulative = [0]
                    for clock in clocks:
                        cumulative.append(cumulative[-1] + clock)
                    output_width = nominal * 0.75 + 0.125
                    for base_width in (nominal, nominal + 1):
                        boundaries = [math.ceil(Fraction(clock * base_width, nominal))
                                      for clock in cumulative]
                        for field_height in (count, count - 1):
                            required = max(math.ceil(Fraction(boundaries[line + 1] - boundaries[line])
                                                     * Fraction.from_float(output_width) / base_width)
                                           for line in range(field_height))
                            for texture_width in (required - 1, required):
                                for line in sorted(lines):
                                    records.append((mode_index, raster.float_bits(float(height)), frame,
                                                    raster.float_bits(0.0), raster.float_bits(float(line)),
                                                    raster.float_bits(output_width), raster.float_bits(float(base_width)),
                                                    raster.float_bits(float(field_height)),
                                                    raster.float_bits(float(texture_width)),
                                                    raster.float_bits(float(count)), 0, 0, 0))
                                    expected.append((raster.float_bits(float(boundaries[line])),
                                                     raster.float_bits(float(boundaries[line + 1] - boundaries[line])),
                                                     int(texture_width >= required)))
        self.assertTrue(records)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "profile-presentation-contract.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        actual, _ = raster.dispatch_words(shader, [word for record in records for word in record], 13)
        for index, record in enumerate(records):
            self.assertEqual(tuple(actual[index * 13 + 10:index * 13 + 13]), expected[index], record)

        invalid = (
            (-1, 240.0, 512.0, 1364.0, 1.0, 2.0, True),
            (1, float("nan"), 512.0, 1364.0, 1.0, 2.0, True),
            (1, 240.0, 0.0, 1364.0, 1.0, 2.0, False),
            (1, 240.0, 512.0, 1364.25, 1.0, 2.0, False),
            (1, 240.0, 512.0, 1364.0, 1.0, 0.0, False),
        )
        words = [word for mode, height, output_width, base_width, field_height, texture_height, _ in invalid
                 for word in (mode & 0xffffffff, raster.float_bits(height), 0, raster.float_bits(0.0),
                              raster.float_bits(0.0), raster.float_bits(output_width),
                              raster.float_bits(base_width), raster.float_bits(field_height),
                              raster.float_bits(2048.0), raster.float_bits(texture_height), 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 13)
        for index, case in enumerate(invalid):
            self.assertEqual(actual[index * 13 + 12], 0, case)
            if case[-1]:
                self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 13 + 10])), case)
                self.assertTrue(math.isnan(raster.float_from_bits(actual[index * 13 + 11])), case)

    def test_realized_presentation_fitting(self):
        """Compare fitting at the actual SD and VGA preset filter dimensions."""
        cases = []
        for preset, mode, source_width, height, output_rate, texture_width, texture_height in _preset_presentation_cases():
            for frame_count in (0, 1):
                for field_odd in (0.0, 1.0):
                    cases.append((preset, mode, source_width, raster.float_bits(float(height)),
                                  frame_count, raster.float_bits(field_odd),
                                  raster.float_bits(texture_width), raster.float_bits(texture_height),
                                  raster.float_bits(output_rate)))
        self.assertTrue(cases)
        words = [word for preset, mode, _, height, frame, field, texture_width, texture_height, output_rate
                 in cases for word in (mode, height, frame, field, texture_width,
                                      texture_height, output_rate,
                                      int(preset in ("teradrive", "pckd863g")), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 9)
        proposed, other = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, other)
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        mismatches = []
        for index, case in enumerate(cases):
            preset, mode, _, height, frame, field, texture_width, texture_height, rate = case
            expected = _profile_presentation_oracle(
                mode, raster.float_from_bits(height), frame, raster.float_from_bits(field),
                (raster.float_from_bits(texture_width), raster.float_from_bits(texture_height)),
                raster.float_from_bits(rate), modes, preset in ("teradrive", "pckd863g"))
            if actual[index * 9 + 8] != expected or proposed[index * 9 + 8] != expected:
                mismatches.append((case, expected, actual[index * 9 + 8], proposed[index * 9 + 8]))
        self.assertEqual(mismatches, [], f"presentation mismatches: {mismatches[:5]}")

    def test_all_preset_automatic_presentation_fitting(self):
        """Exercise automatic, regional and documented manual mode selection for shipped presets."""
        cases = _all_preset_presentation_cases()
        self.assertEqual(len({case[0] for case in cases}),
                         len(list((raster.ROOT / "presetdata" / "input").rglob("*.json"))))
        select_words = [word for _, _, profile, (source_width, height), fps, region_525,
                        region_625, timing_mode, _, _, _, _, _ in cases
                        for word in (raster.float_bits(float(profile)), raster.float_bits(float(source_width)),
                                     raster.float_bits(float(height)), raster.float_bits(fps),
                                     raster.float_bits(region_525), raster.float_bits(region_625),
                                     raster.float_bits(timing_mode), 0)]
        selector = vulkan_compute.compile_shader(
            Path("integration") / "reference-preset-mode.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        selected, device = raster.dispatch_words(selector, select_words, 8)
        mismatches = [(case, selected[index * 8 + 7]) for index, case in enumerate(cases)
                      if selected[index * 8 + 7] != case[8]]
        self.assertEqual(mismatches[:5], [], f"automatic mode mismatches: {len(mismatches)}")

        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        variants = list(cases)
        for case in cases:
            if case[1] == "disp/crt-rgb-vga.json":
                rates = {0.0, 50.0, 100.0, 200.0, 250.0, *_vga_boundary_rates(case, modes)}
                variants.extend(case[:9] + (rate,) + case[10:] for rate in sorted(rates))
        matrix = [(case, frame, field) for case in variants for frame in (0, 1) for field in (0.0, 1.0)]
        words = [word for case, frame, field in matrix
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(case[10][0]),
                              raster.float_bits(case[10][1]), raster.float_bits(case[9]),
                              int(case[1] == "disp/crt-rgb-vga.json"), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, reference_device = raster.dispatch_words(reference, words, 9)
        proposed, candidate_device = raster.dispatch_words(candidate, words, 9)
        self.assertEqual(device, reference_device)
        self.assertEqual(device, candidate_device)
        mismatches = []
        for index, (case, frame, field) in enumerate(matrix):
            expected = _profile_presentation_oracle(
                case[8], case[3][1], frame, field, case[10], case[9], modes,
                case[1] == "disp/crt-rgb-vga.json")
            if actual[index * 9 + 8] != expected or proposed[index * 9 + 8] != expected:
                mismatches.append((case[0], frame, field, expected,
                                   actual[index * 9 + 8], proposed[index * 9 + 8]))
        self.assertEqual(mismatches[:5], [], f"preset fit mismatches: {len(mismatches)}")
        self.assertEqual({actual[index * 9 + 8] for index in range(len(matrix))}, {0, 1})

    def test_vga_presentation_float_fit_boundaries(self):
        """Check direct FP32 fitting at actual preset transitions and adjacent rates."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        fields = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-rgb-vga.json":
                for frame in (0, 1):
                    for field in (0.0, 1.0):
                        fields.setdefault((case[0], case[8], case[3][1], case[10], frame, field), case)
        self.assertTrue(fields)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-presentation.comp",
            [vulkan_compute.generate_timing_include(),
             raster.ROOT / "shaders" / "include"])
        bounds = {key: [raster.float_bits(0.001), raster.float_bits(250.0)] for key in fields}
        while any(low < high for low, high in bounds.values()):
            pending = [(key, (low + high) // 2) for key, (low, high) in bounds.items() if low < high]
            search_words = [word for (_, mode, height, texture, frame, field), rate in pending
                            for word in (mode, raster.float_bits(float(height)), frame,
                                         raster.float_bits(field), raster.float_bits(float(texture[0])),
                                         raster.float_bits(float(texture[1])), rate, 1, 0)]
            decisions, _ = raster.dispatch_words(reference, search_words, 9)
            for index, (key, rate) in enumerate(pending):
                if decisions[index * 9 + 8]:
                    bounds[key][0] = rate + 1
                else:
                    bounds[key][1] = rate
        cases = {}
        for (preset, mode, height, texture, frame, field), case in fields.items():
            low = bounds[(preset, mode, height, texture, frame, field)][0]
            for rate_bits in range(low - 4, low + 5):
                record = (mode, raster.float_bits(float(height)), frame, raster.float_bits(field),
                          raster.float_bits(float(texture[0])), raster.float_bits(float(texture[1])),
                          rate_bits, 1)
                cases.setdefault(record, (preset, case[3], raster.float_from_bits(rate_bits)))
        words = [value for record in cases for value in (*record, 0)]
        control = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-profile-presentation-float.comp",
            [width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(control)
        actual, device = raster.dispatch_words(reference, words, 9)
        self.assertTrue(all(actual[index * 9 + 8] in (0, 1) for index in range(len(cases))))
        control_words = list(words)
        for index in range(len(cases)):
            control_words[index * 9 + 8] = actual[index * 9 + 7]
        narrowed, other = raster.dispatch_words(control, control_words, 9)
        self.assertEqual(device, other)
        mismatches, rearranged_mismatches = [], []
        for index, (record, label) in enumerate(cases.items()):
            mode, height, frame, field, tw, th, rate, _ = record
            expected = _profile_presentation_oracle(
                mode, raster.float_from_bits(height), frame, raster.float_from_bits(field),
                (raster.float_from_bits(tw), raster.float_from_bits(th)),
                raster.float_from_bits(rate), modes, True,
                raster.float_from_bits(actual[index * 9 + 7]))
            self.assertEqual(actual[index * 9 + 8], expected, f"production fit differs: {label}, {record}")
            if narrowed[index * 9 + 8] != expected:
                mismatches.append((label, record, expected, narrowed[index * 9 + 8]))
            if narrowed[index * 9 + 7] != expected:
                rearranged_mismatches.append((label, record, expected, narrowed[index * 9 + 7]))
        report(f"\nAdjusted VGA fit audit: {len(cases)} cases, {len(mismatches)} direct and "
               f"{len(rearranged_mismatches)} rearranged FP32 mismatches")

    def test_preset_presentation_full_filter(self):
        """Integrate the fit candidate into shipped RGB and legacy YBR filter procedures."""
        grouped = {}
        for case in _all_preset_presentation_cases():
            if case[1] != "disp/crt-cv-sd-send.json":
                grouped.setdefault(case[0], []).append(case)
        samples = ((0, 0), (1, 1), (100, 18), (500, 100), (1000, 261), (2047, 480))
        shaders = {}
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        families = sorted({("crt-rgb-" not in case[1], case[12])
                           for choices in grouped.values() for case in choices})
        for ycc, source_size in families:
            records = []
            for name, choices in grouped.items():
                modes_for_preset = {}
                for case in choices:
                    modes_for_preset.setdefault(case[8], []).append(case)
                selected = [case for same_mode in modes_for_preset.values()
                            for case in (same_mode[0], same_mode[-1])]
                if choices[0][1] == "disp/crt-rgb-vga.json":
                    selected.extend(case[:9] + (rate,) + case[10:]
                                    for case in list(selected)
                                    for rate in (0.0, 250.0, *_vga_boundary_rates(case, modes)))
                for case in selected:
                    if ("crt-rgb-" not in case[1]) != ycc or case[12] != source_size:
                        continue
                    parameters = case[11]
                    if ycc:
                        filters = [parameters[key] for key in
                                   ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                    "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR")]
                    else:
                        filters = [parameters["DISPLAY_CUTOFF"], parameters["DISPLAY_STOPBAND"], 0.0, 0.0]
                    for index, (x, y) in enumerate(samples):
                        values = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                                  case[5], case[6], case[7], 0, float(index % 2), case[9],
                                  *case[10], float(x), float(y), *filters,
                                  parameters.get("USER_MONOCHROME", 0.0)]
                        words = [value if index == 7 else raster.float_bits(value)
                                 for index, value in enumerate(values)]
                        expected_fit = _profile_presentation_oracle(
                            case[8], case[3][1], 0, float(index % 2), case[10], case[9], modes,
                            case[1] == "disp/crt-rgb-vga.json")
                        records.append((name, tuple(words + [int(case[1] == "disp/crt-rgb-vga.json")]),
                                        expected_fit))
            self.assertTrue(records)
            while len(records) % 11:
                records.append(records[-1])
            words = [0] * 44 + [word for _, record, _ in records for word in record]
            data = struct.pack(f"<{len(words)}I", *words)
            for candidate in (False, True):
                shaders[candidate] = presentation_filter.compile_filter(ycc, candidate)
            actual, device = vulkan_compute.execute_fragments(
                vertex, producer, shaders[False], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            proposed, other = vulkan_compute.execute_fragments(
                vertex, producer, shaders[True], data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            sampling_reference = presentation_filter.compile_filter(ycc, False, reference_sampling=True)
            previous, sampling_device = vulkan_compute.execute_fragments(
                vertex, producer, sampling_reference, data, rows=len(records) // 11,
                buffer_words=len(words), source_size=source_size)
            self.assertEqual(device, other)
            self.assertEqual(device, sampling_device)
            self.assertEqual(actual, previous, "display sampling changed full-filter pixels")
            actual_pixels = list(struct.iter_unpack("<4I", actual))
            proposed_pixels = list(struct.iter_unpack("<4I", proposed))
            mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                          for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
            self.assertEqual(mismatches[:5], [], f"full-filter mismatches: {len(mismatches)}")
            if not ycc and all(not record[-1] for _, record, _ in records):
                delta_shader = presentation_filter.compile_filter(ycc, False, fixed_delta=True)
                delta_output, delta_device = vulkan_compute.execute_fragments(
                    vertex, producer, delta_shader, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=source_size)
                self.assertEqual(device, delta_device)
                delta_pixels = list(struct.iter_unpack("<4I", delta_output))
                delta_mismatches = [(records[i][0], actual_pixels[i], delta_pixels[i])
                                    for i in range(len(records)) if actual_pixels[i] != delta_pixels[i]]
                self.assertEqual(delta_mismatches[:5], [],
                                 f"fixed-Delta filter mismatches: {len(delta_mismatches)}")
            magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
            invalid = [(records[i][0], records[i][2], pixel) for i, pixel in enumerate(actual_pixels)
                       if (pixel != magenta) != bool(records[i][2])]
            self.assertEqual(invalid[:5], [], f"unexpected texture-fit outputs: {len(invalid)}")
            self.assertGreater(len(set(actual_pixels)), 2)
            for name in {record[0] for record in records}:
                self.assertTrue(any(pixel not in ((0, 0, 0, 0), magenta)
                                    for record, pixel in zip(records, actual_pixels)
                                    if record[0] == name), name)

    def test_preset_filter_texture_states(self):
        """Exercise fit replacement across real display families and varied sampled states."""
        displays = {}
        for case in _all_preset_presentation_cases():
            if case[1] != "disp/crt-cv-sd-send.json":
                displays.setdefault(case[1], case)
        self.assertEqual(set(displays), {
            "disp/crt-cv-sd.json", "disp/crt-yc-sd.json",
            "disp/crt-rgb-sd.json", "disp/crt-rgb-vga.json",
        })
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-pattern-producer.frag", [])
        shaders = {}
        for ycc in (False, True):
            for candidate in (False, True):
                shaders[ycc, candidate] = presentation_filter.compile_filter(ycc, candidate)
        samples = ((0, 0), (1, 1), (100, 18), (500, 100), (1000, 261), (2047, 480))
        for display, case in displays.items():
            ycc = "crt-rgb-" not in display
            vga = display == "disp/crt-rgb-vga.json"
            params = case[11]
            if ycc:
                default = tuple(params[key] for key in
                                ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                 "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR"))
                filters = (default, (1.0, 2.0, 0.6, 1.2), (7.0, 8.0, 7.0, 8.0))
            else:
                default = (params["DISPLAY_CUTOFF"], params["DISPLAY_STOPBAND"], 0.0, 0.0)
                filters = (default, (1.0, 2.0, 0.0, 0.0), (7.0, 8.0, 0.0, 0.0))
            records = []
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    self.assertTrue(_profile_presentation_oracle(
                        case[8], case[3][1], frame, field, case[10], case[9], modes, vga))
                    for filter_index, values in enumerate(filters):
                        for x, y in samples:
                            inputs = [float(case[2]), float(case[3][0]), float(case[3][1]), case[4],
                                      case[5], case[6], case[7], frame, field, case[9],
                                      *case[10], float(x), float(y), *values,
                                      params.get("USER_MONOCHROME", 0.0)]
                            words = [value if index == 7 else raster.float_bits(value)
                                     for index, value in enumerate(inputs)]
                            records.append((filter_index, tuple(words + [int(vga)])))
            count = len(records)
            while len(records) % 11:
                records.append(records[-1])
            patterns = []
            filter_signatures = []
            for pattern in range(3):
                words = [pattern] + [0] * 43 + [word for _, record in records for word in record]
                data = struct.pack(f"<{len(words)}I", *words)
                actual, device = vulkan_compute.execute_fragments(
                    vertex, producer, shaders[ycc, False], data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=case[12])
                proposed, other = vulkan_compute.execute_fragments(
                    vertex, producer, shaders[ycc, True], data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=case[12])
                self.assertEqual(device, other)
                pixels = list(struct.iter_unpack("<4I", actual))[:count]
                self.assertEqual(actual, proposed, f"fit replacement mismatch: {display}, pattern={pattern}")
                magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                self.assertNotIn(magenta, pixels, f"unexpected texture-fit failure: {display}")
                self.assertGreater(len(set(pixels)), 2, display)
                patterns.append(tuple(pixels))
                filter_signatures.append(tuple(tuple(pixel for (index, _), pixel in zip(records, pixels)
                                                     if index == setting)
                                               for setting in range(len(filters))))
            self.assertEqual(len(set(patterns)), 3, f"texture patterns produced the same output: {display}")
            self.assertTrue(any(len(set(signatures)) > 1 for signatures in filter_signatures),
                            f"filter settings produced the same output: {display}")

    def test_profile_beam_output_width(self):
        """Check profile beam output widths against the adjusted scalar contract."""
        cases = []
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-cv-sd-send.json":
                continue
            vga = case[1] == "disp/crt-rgb-vga.json"
            for rate in sorted({case[9], 0.0, 250.0} if vga else {case[9]}):
                cases.append((case, 0.0 if vga else 32.0, rate))
        self.assertTrue(cases)
        legacy = list(cases[0][0])
        legacy[0], legacy[8] = "packaged-legacy-mode-0", 0
        cases.extend((tuple(legacy), working, rate)
                     for working, rate in ((32.0, 16.0), (0.0, 0.0), (0.0, 25.0)))
        words = [word for case, working, rate in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])),
                              raster.float_bits(working), raster.float_bits(rate), 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-beam-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "adjusted-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        candidate_words = [word for case, working, rate in cases
                           for word in (case[8], raster.float_bits(rate if rate > 0 else working), 0, 0)]
        proposed, other = raster.dispatch_words(candidate, candidate_words, 4)
        self.assertEqual(device, other)
        for index, (case, working, rate) in enumerate(cases):
            selected = rate if rate > 0.0 else working
            clock, nominal_bits = width.profiles()[case[8]]
            nominal = raster.float_from_bits(nominal_bits)
            f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
            if selected <= 0.0:
                output_width = nominal
            elif selected in (16.0, 32.0):
                output_width = f32(width.oracle(
                    width.Case(case[8], raster.float_bits(selected), 0, False, 0)))
            else:
                output_width = max(1.0, f32(f32(nominal * f32(selected * 1.0e6)) / f32(float(clock))))
            expected = raster.float_bits(output_width)
            with self.subTest(preset=case[0], mode=case[8], size=case[3], rate=rate):
                self.assertEqual(actual[index * 5 + 4], proposed[index * 4 + 2])
                if selected <= 0.0 or selected in (16.0, 32.0):
                    self.assertEqual(actual[index * 5 + 4], expected)
                else:
                    self.assertLessEqual(abs(actual[index * 5 + 4] - expected), 1)

    def test_send_beam_output_width(self):
        """Compare the compact beam setup output width with the profile oracle on GPU."""
        cases = [case for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"]
        self.assertTrue(cases)
        selected = {case[8]: case for case in cases}
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = timing_texture.compile_producer()
        setup = presentation_filter.compile_display_beam_setup()
        for mode, case in sorted(selected.items()):
            words = [0] * 44
            words[0] = mode
            words[1] = raster.float_bits(float(case[3][1]))
            words[16] = raster.float_bits(float(case[3][0]))
            words[41] = raster.float_bits(64.0)
            words[42] = raster.float_bits(1.0)
            output, _ = vulkan_compute.execute_fragments(
                vertex, producer, setup, struct.pack("<44I", *words),
                buffer_words=44, source_size=(64, 1))
            actual = struct.unpack_from("<f", output, 24)[0]
            expected = raster.float_from_bits(raster.float_bits(width.oracle(width.Case(
                mode, raster.float_bits(16.0), 0, False, 0))))
            with self.subTest(preset=case[0], mode=mode, size=case[3]):
                self.assertEqual(actual, expected)

    def test_send_output_length_descriptors(self):
        """Check FP32 lengths and fitting for uniform, alternating and exceptional lines."""
        cases = (
            (262.0, 1365.0, 1.0, 1365.0, 1365.0, -1, 0, 1.0, 1, 262.0),
            (2.0, 1.0, 1.25, 1.0, 2.0, 0, 0, 2.0, 0, 4.0),
            (2.0, 1.0, 1.25, 1.0, 2.0, 0, 1, 4.0, 1, 5.0),
        )
        words = [word for height, nominal, value, odd, even, start, count, texture, _, _ in cases
                 for word in (raster.float_bits(height), raster.float_bits(nominal),
                              raster.float_bits(value), raster.float_bits(odd),
                              raster.float_bits(even), start & 0xffffffff, count,
                              raster.float_bits(texture), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "send-output-length.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 10)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 10 + 8], case[-2])
            self.assertEqual(actual[index * 10 + 9], raster.float_bits(case[-1]))

    def test_send_output_length_profile_controls(self):
        """Compare fixed-rate FP32 lengths with the profile-based storage oracle."""
        cases = _preset_profile_fields()
        self.assertTrue(cases)
        words = [word for mode, height, frame, field in cases
                 for word in (mode, raster.float_bits(float(height)), frame,
                              raster.float_bits(field), raster.float_bits(2048.0),
                              raster.float_bits(512.0), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 8)
        for index, ((mode, height, frame, field), preset) in enumerate(cases.items()):
            clocks, nominal = _field_clock_sum(mode, height, frame, field)
            input_width = width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0))
            output_width = max(input_width * 0.5, 1.0)
            product = float(Fraction(clocks) * Fraction.from_float(output_width))
            expected = max(math.ceil(float(Fraction.from_float(product) / nominal)), 1)
            self.assertEqual(actual[index * 8 + 5], raster.float_bits(expected),
                             f"profile control: {preset}, mode={mode}, height={height}")

    def test_send_fit_profile_controls(self):
        """Compare direct FP32 and P64 fit decisions at profile boundaries."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        cases = []
        for mode, height, frame, field in _preset_profile_fields():
            low, high = 0, 4096
            while low < high:
                middle = (low + high) // 2
                if _profile_presentation_oracle(mode, height, frame, field, (middle, 1024), 16.0, modes):
                    high = middle
                else:
                    low = middle + 1
            self.assertLess(low, 4096)
            for texture_width in (low - 1, low):
                cases.append((mode, height, frame, field, texture_width, int(texture_width == low)))
        words = [word for mode, height, frame, field, texture_width, _ in cases
                 for word in (mode, raster.float_bits(float(height)), frame, raster.float_bits(field),
                              raster.float_bits(float(texture_width)), raster.float_bits(1024.0), 0, 0)]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        actual, _ = raster.dispatch_words(shader, words, 8)
        for index, case in enumerate(cases):
            self.assertEqual(actual[index * 8 + 6], case[-1], f"production fit: {case}")
            self.assertEqual(actual[index * 8 + 7], case[-1], f"P64 fit: {case}")

    def test_send_preset_presentation_fitting(self):
        """Check the timing-send fitting decision for the shipped PCE presets."""
        cases = [(case, frame, field) for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"
                 for frame in (0, 1) for field in (0.0, 1.0)]
        self.assertTrue(cases)
        words = [word for case, frame, field in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(case[10][0]),
                              raster.float_bits(case[10][1]), 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-send-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 8)
        proposed, other = raster.dispatch_words(candidate, words, 8)
        self.assertEqual(device, other)
        modes = [mode for profile in json.loads(
            (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
                encoding="utf-8"))["profiles"] for mode in profile["modes"]]
        mismatches = []
        for index, (case, frame, field) in enumerate(cases):
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(nominal) * Fraction.from_float(output_width))
            required = math.ceil(float(Fraction.from_float(product) / nominal))
            expected = int(case[10][0] >= required and case[10][1] >= lines)
            if actual[index * 8 + 6] != expected or proposed[index * 8 + 6] != expected:
                mismatches.append((case[0], frame, field, expected,
                                   actual[index * 8 + 6], proposed[index * 8 + 6]))
        self.assertEqual(mismatches[:5], [], f"timing-send fit mismatches: {len(mismatches)}")

    def test_send_uniform_presentation_fp32(self):
        """Compare direct FP32 fitting and length for intended PCE send profiles."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[1] == "disp/crt-cv-sd-send.json" and case[7] == 0.0:
                selected.setdefault((case[0], case[8], case[3][1]), case)
        self.assertEqual({case[8] for case in selected.values()}, {22, 23})
        self.assertEqual({case[0] for case in selected.values()},
                         {"consumer/pce-cv-send.json", "professional/pce-cv-send.json",
                          "consumer/pce-rf-send.json", "professional/pce-rf-send.json"})
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        cases = []
        for case in selected.values():
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            self.assertEqual(mode["field_lines"]["progressive"]["odd"], lines)
            self.assertNotIn("line_clocks", mode)
            self.assertFalse(mode.get("line_overrides"))
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(nominal) * Fraction.from_float(output_width))
            required = math.ceil(float(Fraction.from_float(product) / nominal))
            self.assertEqual(required, 1017)
            sizes = (case[10], (required - 1, case[10][1]), (required, case[10][1]),
                     (case[10][0], lines - 1), (case[10][0], lines))
            for frame in (0, 1):
                for field in (0.0, 1.0):
                    for size in sizes:
                        cases.append((case, frame, field, size, int(size[0] >= required and size[1] >= lines)))
        words = [word for case, frame, field, size, _ in cases
                 for word in (case[8], raster.float_bits(float(case[3][1])), frame,
                              raster.float_bits(field), raster.float_bits(size[0]),
                              raster.float_bits(size[1]), 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-send-presentation.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-send-presentation.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 8)
        proposed, other = raster.dispatch_words(candidate, words, 8)
        self.assertEqual(device, other)
        self.assertEqual({expected for _, _, _, _, expected in cases}, {0, 1})
        for index, (case, _, _, _, expected) in enumerate(cases):
            self.assertEqual(actual[index * 8 + 6], expected, f"production case {index}")
            self.assertEqual(proposed[index * 8 + 7], expected, f"FP32 case {index}")
            mode = modes[case[8] - 1]
            nominal = mode["clocks_per_line"]
            lines = mode["field_lines"]["progressive"]["even"]
            input_width = width.oracle(width.Case(case[8], raster.float_bits(32.0), 0, False, 0))
            output_width = max(1.0, input_width * 0.5)
            product = float(Fraction(lines * nominal) * Fraction.from_float(output_width))
            expected_length = math.ceil(float(Fraction.from_float(product) / nominal))
            self.assertEqual(expected_length, {262: 266425, 263: 267442}[lines])
            self.assertEqual(actual[index * 8 + 5], raster.float_bits(expected_length),
                             f"production length case {index}")
            self.assertEqual(proposed[index * 8 + 5], raster.float_bits(expected_length),
                             f"FP32 length case {index}")

    def test_send_preset_presentation_full_filter(self):
        """Run the shipped send-based YBR fragment on production timing texels."""
        cases = [case for case in _all_preset_presentation_cases()
                 if case[1] == "disp/crt-cv-sd-send.json"]
        grouped = {}
        for case in cases:
            grouped.setdefault((case[3], case[8], case[4]), []).append(case)
        self.assertTrue(grouped)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_producer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        reference = presentation_filter.compile_send_filter(False)
        old_sampling = presentation_filter.compile_send_filter(False, reference_sampling=True)
        candidate = presentation_filter.compile_send_filter(True)
        uniform_candidate = presentation_filter.compile_send_filter(False, uniform_fp32=True)
        length_candidate = presentation_filter.compile_send_filter(False, uniform_length_fp32=True)
        pixel_count = 0
        for (size, mode, fps), presets in grouped.items():
            for frame in (0, 1):
                timing_words = [mode, raster.float_bits(float(size[1])), frame, raster.float_bits(0.0)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(size[0]))
                timing_words[17] = raster.float_bits(fps)
                timing_data = struct.pack("<44I", *timing_words)
                timing, device = vulkan_compute.execute_fragments(
                    vertex, timing_producer, copy, timing_data)
                header = struct.unpack("<44I", timing)
                self.assertEqual(raster.float_from_bits(header[0]), 1016.0)
                self.assertEqual(raster.float_from_bits(header[1]), float(mode))
                records = []
                for case in presets:
                    params = case[11]
                    filters = [params[key] for key in ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                                       "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR")]
                    for lane in range(11):
                        records.append((case[0], tuple(raster.float_bits(value)
                                                       for value in (200.0 + lane * 40, 18.0 + lane * 15,
                                                                     *filters))))
                self.assertEqual(len(records) % 11, 0)
                words = list(header) + [word for _, record in records for word in record]
                data = struct.pack(f"<{len(words)}I", *words)
                actual, first_device = vulkan_compute.execute_fragments(
                    vertex, producer, reference, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                proposed, second_device = vulkan_compute.execute_fragments(
                    vertex, producer, candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                uniform_pixels, uniform_device = vulkan_compute.execute_fragments(
                    vertex, producer, uniform_candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                length_pixels, length_device = vulkan_compute.execute_fragments(
                    vertex, producer, length_candidate, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                previous, sampling_device = vulkan_compute.execute_fragments(
                    vertex, producer, old_sampling, data, rows=len(records) // 11,
                    buffer_words=len(words), source_size=(1024, 1024))
                self.assertEqual(device, first_device)
                self.assertEqual(device, second_device)
                self.assertEqual(device, uniform_device)
                self.assertEqual(device, length_device)
                self.assertEqual(device, sampling_device)
                self.assertEqual(actual, previous, "send display sampling changed full-filter pixels")
                actual_pixels = list(struct.iter_unpack("<4I", actual))
                proposed_pixels = list(struct.iter_unpack("<4I", proposed))
                uniform_pixels = list(struct.iter_unpack("<4I", uniform_pixels))
                length_pixels = list(struct.iter_unpack("<4I", length_pixels))
                mismatches = [(records[i][0], actual_pixels[i], proposed_pixels[i])
                              for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
                self.assertEqual(mismatches[:5], [], f"send full-filter mismatches: {len(mismatches)}")
                uniform_mismatches = [(records[i][0], actual_pixels[i], uniform_pixels[i])
                                      for i in range(len(records)) if actual_pixels[i] != uniform_pixels[i]]
                self.assertEqual(uniform_mismatches[:5], [],
                                 f"send FP32 fit full-filter mismatches: {len(uniform_mismatches)}")
                length_mismatches = [(records[i][0], actual_pixels[i], length_pixels[i])
                                     for i in range(len(records)) if actual_pixels[i] != length_pixels[i]]
                self.assertEqual(length_mismatches[:5], [],
                                 f"send FP32 length full-filter mismatches: {len(length_mismatches)}")
                magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                invalid = [records[i][0] for i, pixel in enumerate(actual_pixels) if pixel == magenta]
                self.assertEqual(invalid[:5], [], f"unexpected send failures: {len(invalid)}")
                self.assertGreater(len(set(actual_pixels)), 2)
                malformed = words.copy()
                malformed[33] += 1
                rejected, _ = vulkan_compute.execute_fragments(
                    vertex, producer, reference, struct.pack(f"<{len(malformed)}I", *malformed),
                    rows=len(records) // 11, buffer_words=len(malformed), source_size=(1024, 1024))
                self.assertTrue(all(pixel == magenta for pixel in struct.iter_unpack("<4I", rejected)))
                pixel_count += len(records)
        self.assertGreater(pixel_count, 0)

    def test_send_preset_filter_texture_states(self):
        """Exercise timing-send fitting across representative filters and sampled images."""
        selected = {}
        for case in _all_preset_presentation_cases():
            if case[0] == "consumer/pce-cv-send.json":
                selected.setdefault(case[8], case)
        self.assertEqual(set(selected), {22, 23})
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        timing_producer = timing_texture.compile_producer()
        copy = vulkan_compute.compile_shader(Path("integration") / "presentation-texture-copy.frag", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-pattern-producer.frag", [])
        reference = presentation_filter.compile_send_filter(False)
        candidate = presentation_filter.compile_send_filter(True)
        for mode, case in selected.items():
            params = case[11]
            default = tuple(params[key] for key in ("DISPLAY_CUTOFF_Y", "DISPLAY_STOPBAND_Y",
                                                    "DISPLAY_CUTOFF_BR", "DISPLAY_STOPBAND_BR"))
            filters = (default, (1.0, 2.0, 0.6, 1.2), (7.0, 8.0, 7.0, 8.0))
            for frame, field in ((0, 0.0), (1, 0.0), (0, 1.0)):
                timing_words = [mode, raster.float_bits(float(case[3][1])), frame, raster.float_bits(field)]
                timing_words.extend([0] * (44 - len(timing_words)))
                timing_words[16] = raster.float_bits(float(case[3][0]))
                timing_words[17] = raster.float_bits(case[4])
                timing, device = vulkan_compute.execute_fragments(
                    vertex, timing_producer, copy, struct.pack("<44I", *timing_words))
                header = struct.unpack("<44I", timing)
                self.assertEqual(raster.float_from_bits(header[0]), 1016.0)
                self.assertEqual(raster.float_from_bits(header[1]), float(mode))
                records = [tuple(raster.float_bits(value)
                                 for value in (200.0 + lane * 40, 18.0 + lane * 15, *values))
                           for values in filters for lane in range(11)]
                patterns = []
                filter_signatures = []
                for pattern in range(3):
                    words = list(header) + [word for record in records for word in record] + [pattern]
                    data = struct.pack(f"<{len(words)}I", *words)
                    actual, first_device = vulkan_compute.execute_fragments(
                        vertex, producer, reference, data, rows=len(records) // 11,
                        buffer_words=len(words), source_size=case[12])
                    proposed, second_device = vulkan_compute.execute_fragments(
                        vertex, producer, candidate, data, rows=len(records) // 11,
                        buffer_words=len(words), source_size=case[12])
                    self.assertEqual(device, first_device)
                    self.assertEqual(device, second_device)
                    self.assertEqual(actual, proposed, f"send fit mismatch: {mode}, {frame}, {field}, {pattern}")
                    pixels = tuple(struct.iter_unpack("<4I", actual))
                    magenta = (raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0))
                    self.assertNotIn(magenta, pixels)
                    self.assertGreater(len(set(pixels)), 2)
                    patterns.append(pixels)
                    filter_signatures.append(tuple(pixels[index:index + 11]
                                                   for index in range(0, len(pixels), 11)))
                self.assertEqual(len(set(patterns)), 3, f"send textures produced the same output: {mode}")
                self.assertTrue(any(len(set(signatures)) > 1 for signatures in filter_signatures),
                                f"send filters produced the same output: {mode}")

    def test_realized_vga_zero_working_rate_storage_lengths(self):
        """Compare VGA preset zero-working and positive-output frame widths."""
        cases = []
        for preset, mode, source_width, height, output_rate, _, _ in _preset_presentation_cases(vga_only=True):
            for frame_count in (0, 1):
                for field_odd in (0.0, 1.0):
                    field_clocks, nominal = _field_clock_sum(
                        mode, height, frame_count, field_odd)
                    cases.append((preset, mode, raster.float_bits(output_rate),
                                  raster.float_bits(float(height)), frame_count,
                                  raster.float_bits(field_odd), nominal, field_clocks))
        self.assertTrue(cases)
        words = []
        for preset, mode, output_rate, height, frame_count, field_odd, nominal, field_clocks in cases:
            words.extend((mode, 0, output_rate, height, frame_count, field_odd,
                          raster.float_bits(858.0), nominal, field_clocks, 0, 0))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-vga-storage.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-profile-vga-storage.comp",
            [raster.EXPERIMENT_SHADERCASES / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        for index, case in enumerate(cases):
            preset, mode, output_rate, height, frame_count, field_odd, nominal, field_clocks = case
            with self.subTest(preset=preset, mode=mode, height=raster.float_from_bits(height),
                              frame=frame_count, field=raster.float_from_bits(field_odd)):
                expected = []
                for output_path in (False, True):
                    frame_width = width.oracle(width.Case(mode, 0, output_rate, output_path, 0))
                    product = float(Fraction.from_float(frame_width) * field_clocks)
                    length = math.ceil(float(Fraction.from_float(product) / nominal))
                    expected.append(raster.float_bits(float(max(length, 1))))
                self.assertEqual(actual[index * 11 + 9:index * 11 + 11], expected)
                self.assertEqual(proposed[index * 11 + 9:index * 11 + 11], expected)


if __name__ == "__main__":
    unittest.main()
