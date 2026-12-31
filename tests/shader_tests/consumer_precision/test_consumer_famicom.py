"""Check Famicom carrier phase and gate decisions."""

from fractions import Fraction
from dataclasses import replace
import math
import os
from pathlib import Path
import random
import struct
import unittest
import json
import hashlib

from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_field_phase_experiment as field_phase
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import famicom_waveform
from harness import timing_texture
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFamicomPrecisionTests(unittest.TestCase):
    """Check Famicom carrier phase and gate decisions."""

    def test_profile7_selection_and_carrier_properties(self):
        """Check profile-7 selection and carrier values on the Vulkan device."""
        profile = next(
            item for item in json.loads(
                (raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
                    encoding="utf-8"))["profiles"]
            if item["name"] == "famicom")
        modes = profile["modes"]
        shader = vulkan_compute.compile_shader(
            Path("integration") / "profile7-timing-properties.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)

        cases = (
            (60.09847, 0.0, 0.0, 0.0, modes[0]),
            (60.03243, 3.0, 0.0, 2.0, modes[1]),
            (50.00697891, 0.0, 4.0, 3.0, modes[2]),
        )
        words = []
        for fps, region_525, region_625, timing_mode, mode in cases:
            words.extend((
                raster.float_bits(7.0),
                raster.float_bits(fps),
                raster.float_bits(256.0),
                raster.float_bits(240.0),
                raster.float_bits(region_525),
                raster.float_bits(region_625),
                raster.float_bits(timing_mode),
                0,
            ))
        observed, device = raster.dispatch_words(shader, words, 8)

        for index, (fps, region_525, region_625, timing_mode, mode) in enumerate(cases):
            base = index * 8
            subcarrier = raster.float_from_bits(observed[base + 1])
            pixel_clock = raster.float_from_bits(observed[base + 2])
            expected_subcarrier = raster.float_from_bits(raster.float_bits(mode["subcarrier_hz"]))
            self.assertAlmostEqual(subcarrier, expected_subcarrier, delta=0.01)
            pixel_numerator, pixel_denominator = mode["pixel_clock_multiplier"]
            expected_pixel_clock = mode["subcarrier_hz"] * pixel_numerator / pixel_denominator
            expected_pixel_clock = raster.float_from_bits(raster.float_bits(expected_pixel_clock))
            self.assertAlmostEqual(pixel_clock, expected_pixel_clock, delta=0.01)
            self.assertEqual(tuple(observed[base + 3:base + 6]), (0, 6, 1))
            self.assertGreater(observed[base], 0)

    def test_profile_famicom_gate_candidate(self):
        """Compare exact profile-1 NTSC carrier gates with the FP64 reference."""
        cases = []
        for sample_index in tuple(range(0, 256)) + (3412, 3413, 6825):
            for color in range(16):
                for emphasis in range(8):
                    cases.append((sample_index, color, emphasis))
        words = [word for sample_index, color, emphasis in cases
                 for word in (sample_index, color, emphasis, 0, 0)]
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-gate.comp", [])
        candidate = vulkan_compute.compile_shader(
            Path("integration") / "pseudo64-famicom-gate.comp", [])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 5)
        proposed, other = raster.dispatch_words(candidate, words, 5)
        self.assertEqual(device, other)
        mismatches = []
        for index, case in enumerate(cases):
            if actual[index * 5 + 3] != proposed[index * 5 + 3]:
                mismatches.append((case, actual[index * 5 + 3], proposed[index * 5 + 3]))
        self.assertEqual(mismatches, [])
        self.assertGreater(len(cases), 30000)

    def test_famicom_carrier_lookup(self):
        """Check exact SFC carrier bits and the observable FP32 control."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        sfc = next(profile for profile in profiles if profile["name"] == "sfc")
        modes = sfc["modes"]
        self.assertEqual([mode["pixel_clock_multiplier"] for mode in modes],
                         [[6, 1], [24, 5], [6, 1], [6, 1]])
        self.assertTrue(all(mode["subcarrier_hz"] > 0 for mode in modes))
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-carrier.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-carrier.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        words = [value for mode in range(1, 5) for value in (mode, 0, 0, 0)]
        actual, device = raster.dispatch_words(reference, words, 4)
        proposed, other = raster.dispatch_words(candidate, words, 4)
        self.assertEqual(device, other)
        for index, mode in enumerate(modes):
            numerator, denominator = mode["pixel_clock_multiplier"]
            bits = raster.double_bits(float(Fraction(denominator, numerator)))
            expected = [bits & 0xffffffff, bits >> 32]
            self.assertEqual(actual[index * 4 + 1:index * 4 + 3], expected)
            self.assertEqual(proposed[index * 4 + 1:index * 4 + 3], expected)
            narrow = raster.float_from_bits(actual[index * 4 + 3])
            self.assertNotEqual(raster.double_bits(narrow), bits)

        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        phase = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-carrier-control.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        cases = []
        for mode, profile in enumerate(modes, 1):
            raster_data = profile["raster"]
            line = raster_data["vertical_sync_lines"] + raster_data["vertical_back_porch_lines"]
            start = line * profile["clocks_per_line"] + raster_data["horizontal_sync_cycles"] \
                + raster_data["horizontal_back_porch_cycles"]
            for offset in range(-180, 181):
                for column in range(24):
                    cases.append((mode, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                                  raster.float_bits(float(offset)), start + column, line, 0))
        phase_words = [value for case in cases for value in (*case, 0, 0, 0)]
        observed, phase_device = raster.dispatch_words(phase, phase_words, 11)
        self.assertEqual(device, phase_device)
        mismatches = [cases[i] for i in range(len(cases))
                      if observed[i * 11 + 7] != observed[i * 11 + 10]]
        self.assertTrue(mismatches, "single-FP32 carrier did not change any reachable phase gate")
        example = (2, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                   raster.float_bits(-180.0), 24805, 18, 0)
        index = cases.index(example)
        self.assertEqual((observed[index * 11 + 10], observed[index * 11 + 7]), (0, 11))

    def test_famicom_carrier_ratio_phase_and_gates(self):
        """Check the SFC carrier ratios against independent phase and gate values."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        cases = [(mode, sample) for mode in (1, 2, 3, 4) for sample in (24804, 24806)]
        words = [value for mode, sample in cases
                 for value in (mode, raster.float_bits(224.0), 0, raster.float_bits(0.0),
                               raster.float_bits(-180.0), sample, 18, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 11)
        for index, (mode, sample) in enumerate(cases):
            numerator, denominator = modes[mode - 1]["pixel_clock_multiplier"]
            carrier = Fraction(denominator, numerator)
            offset = raster.float_from_bits(raster.float_bits((-60.0 if mode == 1 else -75.0) / 360.0))
            expected = (Fraction(1, 2) + sample * carrier + Fraction.from_float(offset)) % 1
            phase = raster.float_from_bits(actual[index * 11 + 9])
            with self.subTest(mode=mode, sample=sample):
                self.assertAlmostEqual(phase, float(expected), delta=1e-6)
                self.assertEqual(actual[index * 11 + 10], int(expected * 12 + Fraction(1, 10000)) % 12)

    def test_famicom_integer_gate_rational_oracle(self):
        """Check bounded integer Famicom phase and waveform decisions against exact ratios."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        self.assertEqual([mode["initial_phase_degrees"] for mode in modes], [0, 0, 0, 0])
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "famicom-integer-gate.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        raster.require_no_fp64(shader)
        assembly = vulkan_compute.run_checked(
            [str(vulkan_compute.tool("spirv-dis")), str(shader)]).stdout.decode("utf-8")
        self.assertNotRegex(assembly, r"\b(?:OpCapability\s+Int64|OpTypeInt\s+64)\b")
        examined = 0
        phase_values, waveform_states = set(), set()
        for mode, profile in enumerate(modes, 1):
            pixel_numerator, pixel_denominator = profile["pixel_clock_multiplier"]
            carrier = Fraction(pixel_denominator, pixel_numerator)
            for height in (224, 448):
                scan = ("interlaced" if height > profile["raster"]["interlace_height_threshold"]
                        else "progressive")
                clocks = profile["field_clocks"][scan]
                self.assertEqual((clocks["even"] + clocks["odd"]) % pixel_numerator, 0)
                for field in (0, 1):
                    first_odd = (profile["first_field"] == "odd") != bool(field)
                    for frame in (0, 1, 0xfffffffe, 0xffffffff):
                        elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                        if frame % 2:
                            elapsed += clocks["odd" if first_odd else "even"]
                        odd = bool((frame + int(profile["first_field"] == "odd") + field) % 2)
                        raster_data = profile["raster"]
                        top = raster_data["vertical_sync_lines"] + raster_data["vertical_back_porch_lines"]
                        blank = raster_data["horizontal_sync_cycles"] + raster_data["horizontal_back_porch_cycles"]
                        offsets = range(-180, 181) if frame < 2 else (-180, -91, 0, 90, 180)
                        for debug_pal in ((0, 1) if mode == 1 else (0,)):
                            pal = mode != 1 or bool(debug_pal)
                            words, expected, cases = [], [], []
                            for line in (top, top + 1):
                                adjustment = sum(
                                    item["clocks"] - profile["clocks_per_line"]
                                    for item in profile.get("line_overrides", [])
                                    if item["scan"] == scan and item["field"] == ("odd" if odd else "even")
                                    and line >= item["line"])
                                start = line * profile["clocks_per_line"] + adjustment + blank
                                for offset in offsets:
                                    for column in range(24):
                                        sample = start + column
                                        phase = ((elapsed + sample) * carrier
                                                 + Fraction(offset - (75 if pal else 60), 360)) % 1
                                        if pal and line % 2:
                                            phase = (-phase) % 1
                                        degrees = phase * 360
                                        self.assertEqual(degrees.denominator, 1)
                                        gate = int(phase * 12)
                                        color = examined % 16
                                        emphasis = (examined // 16) % 8
                                        high = (color + gate) % 12 < 6
                                        emph = color < 14 and any(
                                            (emphasis & bit) and (gate + shift) % 12 < 6
                                            for bit, shift in ((1, 12), (2, 4), (4, 8)))
                                        words.extend((mode, raster.float_bits(float(height)), frame, field,
                                                      offset & 0xffffffff, sample, line, debug_pal,
                                                      color | (emphasis << 4), 0, 0, 0))
                                        expected.append((int(degrees), gate, int(high) | (int(emph) << 1)))
                                        phase_values.add(int(degrees))
                                        waveform_states.add((color, emphasis, gate))
                                        cases.append((mode, height, frame, field, offset, sample,
                                                      line, debug_pal, color, emphasis))
                                        examined += 1
                            actual, _ = raster.dispatch_words(shader, words, 12)
                            for index, result in enumerate(expected):
                                self.assertEqual(tuple(actual[index * 12 + 9:index * 12 + 12]), result,
                                                 str(cases[index]))
        self.assertGreater(examined, 600000)
        self.assertEqual(len(phase_values), 360)
        self.assertEqual(len(waveform_states), 16 * 8 * 12)

    def test_famicom_profile_phase_and_gates(self):
        """Compare packaged Famicom phase and gates on the documented SFC estimate."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        sfc = next(profile for profile in profiles if profile["name"] == "sfc")
        self.assertEqual([mode["name"] for mode in sfc["modes"]], ["ntsc", "pal", "palm", "paln"])
        self.assertEqual([mode["pixel_clock_multiplier"] for mode in sfc["modes"]],
                         [[6, 1], [24, 5], [6, 1], [6, 1]])
        self.assertEqual([mode["initial_phase_degrees"] for mode in sfc["modes"]], [0, 0, 0, 0])
        cases = []
        for mode, profile in enumerate(sfc["modes"], 1):
            blank = profile["raster"]["horizontal_sync_cycles"] + profile["raster"]["horizontal_back_porch_cycles"]
            top = profile["raster"]["vertical_sync_lines"] + profile["raster"]["vertical_back_porch_lines"]
            for height in (224.0, 448.0):
                active_height = int(height / 2 if height > profile["raster"]["interlace_height_threshold"]
                                    else height)
                for frame in (0, 1, 2, 3, 7, 0xffffffff):
                    for field in (0.0, 1.0):
                        for offset in (-180.0, -90.0, 0.0, 90.0, 180.0):
                            for line in (top, top + 1, top + 80, top + 81,
                                         top + active_height - 2, top + active_height - 1):
                                for column in range(24):
                                    sample = line * profile["clocks_per_line"] + blank + column
                                    for debug_pal in ((0, 1) if mode == 1 else (0,)):
                                        cases.append((mode, raster.float_bits(height), frame,
                                                      raster.float_bits(field), raster.float_bits(offset),
                                                      sample, line, debug_pal))
            for height in (224.0, 448.0):
                for offset in range(-180, 181):
                    for line in (top, top + 1):
                        for column in range(24):
                            sample = line * profile["clocks_per_line"] + blank + column
                            for debug_pal in ((0, 1) if mode == 1 else (0,)):
                                cases.append((mode, raster.float_bits(height), 1,
                                              raster.float_bits(0.0), raster.float_bits(float(offset)),
                                              sample, line, debug_pal))
        words = [value for case in cases for value in (*case, 0, 0, 0)]
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-phase.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        gate_mismatches = []
        phase_mismatches = []
        initial_oracles = {}
        max_reference_error = 0.0
        max_oracle_error = 0.0
        for index, case in enumerate(cases):
            mode, height, frame, field, offset, sample, line, debug_pal = case
            profile = sfc["modes"][mode - 1]
            carrier = Fraction(profile["pixel_clock_multiplier"][1], profile["pixel_clock_multiplier"][0])
            key = (mode, height, frame, field, offset)
            if key not in initial_oracles:
                interlaced = raster.float_from_bits(height) > profile["raster"]["interlace_height_threshold"]
                clocks = profile["field_clocks"]["interlaced" if interlaced else "progressive"]
                first_odd = ((profile["first_field"] == "odd")
                             != (raster.float_from_bits(field) > 0.5))
                elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                if frame % 2:
                    elapsed += clocks["odd" if first_odd else "even"]
                initial_oracles[key] = (elapsed * carrier
                                        + Fraction.from_float(raster.float_from_bits(offset)) / 360) % 1
            initial_oracle = initial_oracles[key]
            for initial_bits in (actual[index * 11 + 8], proposed[index * 11 + 8]):
                initial = raster.float_from_bits(initial_bits)
                if not math.isfinite(initial):
                    phase_mismatches.append((case, "initial", initial))
                    continue
                distance = abs((Fraction.from_float(initial) % 1) - initial_oracle)
                if min(distance, 1 - distance) > Fraction(1, 360):
                    phase_mismatches.append((case, "initial oracle", initial, float(initial_oracle)))
            phase_offset = raster.float_from_bits(raster.float_bits(
                (-75.0 if mode != 1 or debug_pal else -60.0) / 360.0))
            oracle = (initial_oracle + sample * carrier + Fraction.from_float(phase_offset)) % 1
            if (mode != 1 or debug_pal) and line % 2:
                oracle = (-oracle) % 1
            reference_phase = raster.float_from_bits(actual[index * 11 + 9])
            candidate_phase = raster.float_from_bits(proposed[index * 11 + 9])
            delta = abs(reference_phase - candidate_phase)
            if math.isfinite(delta):
                max_reference_error = max(max_reference_error, min(delta, 1.0 - delta))
            if not math.isfinite(delta) or min(delta, 1.0 - delta) > 1.0 / 360.0:
                phase_mismatches.append((case, reference_phase, candidate_phase))
            for result in (reference_phase, candidate_phase):
                if not math.isfinite(result):
                    phase_mismatches.append((case, "nonfinite", result))
                    continue
                distance = abs((Fraction.from_float(result) % 1) - oracle)
                max_oracle_error = max(max_oracle_error, float(min(distance, 1 - distance)))
                if min(distance, 1 - distance) > Fraction(1, 360):
                    phase_mismatches.append((case, "oracle", result, float(oracle)))
            if actual[index * 11 + 10] != proposed[index * 11 + 10]:
                gate_mismatches.append((case, actual[index * 11 + 8:index * 11 + 11],
                                        proposed[index * 11 + 8:index * 11 + 11]))
        self.assertEqual(phase_mismatches, [],
                         f"phase mismatches: {phase_mismatches[:5]}, max reference error "
                         f"{max_reference_error}, max oracle error {max_oracle_error}")
        self.assertEqual(gate_mismatches, [], f"gate mismatches ({len(gate_mismatches)}): {gate_mismatches[:5]}")

    def test_famicom_production_initial_phase_gates(self):
        """Check shipped Famicom gates with the production 32-bit initial phase."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"][0]["modes"]
        cases, _ = field_phase.profile_cases()
        selected = [
            replace(case, height=448 if case.label.endswith("/interlaced") else 224,
                    phase_zero=float(offset))
            for case in cases
            if case.mode in (1, 2, 3, 4) and case.frame in (0, 1, 3, 0xFFFFFFFF)
            for offset in (-180, -91, -1, 0, 1, 90, 179, 180)
        ]
        results, device = field_phase.compare(
            selected, generated_profiles=True, production_api=True)
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "famicom-phase-gate-pair.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        words = []
        for item in results:
            case = item["case"]
            profile = profiles[case.mode - 1]
            top = profile["raster"]["vertical_sync_lines"] + profile["raster"]["vertical_back_porch_lines"]
            blank = profile["raster"]["horizontal_sync_cycles"] + profile["raster"]["horizontal_back_porch_cycles"]
            for line in (top, top + 1):
                for column in range(24):
                    sample = line * profile["clocks_per_line"] + blank + column
                    for pal in ((0, 1) if case.mode == 1 else (1,)):
                        words.extend((case.mode, sample, line, pal, item["fp64"], item["limbs"],
                                      0, 0, 0, 0))
        actual, gate_device = raster.dispatch_words(shader, words, 10)
        self.assertEqual(device, gate_device)
        differences = [
            (words[index:index + 6], actual[index + 8:index + 10])
            for index in range(0, len(words), 10)
            if actual[index + 8] != actual[index + 9]
        ]
        self.assertEqual(differences, [], f"Famicom gate differences: {differences[:5]}")

    def test_famicom_fractional_gate_boundaries(self):
        """Check adjacent binary32 offsets around the production gate thresholds."""
        cases = []
        for mode in range(1, 5):
            for frame in (0, 1):
                for line in (18, 19):
                    for column in range(24):
                        sample = line * 1364 + 252 + column
                        for degrees in range(-150, 151, 30):
                            for adjustment in (-0.003, 0.003):
                                bits = raster.float_bits(degrees + adjustment)
                                for adjacent in (-4, -2, -1, 0, 1, 2, 4):
                                    cases.append((mode, raster.float_bits(224.0), frame, 0,
                                                  bits + adjacent, sample, line, 0))
        rng = random.Random(93814)
        for _ in range(20000):
            mode = rng.randrange(1, 5)
            line = rng.randrange(18, 242)
            cases.append((mode, raster.float_bits(rng.choice((224.0, 448.0))), rng.getrandbits(32),
                          raster.float_bits(float(rng.randrange(2))),
                          raster.float_bits(rng.uniform(-180.0, 180.0)),
                          line * 1364 + 252 + rng.randrange(1024), line,
                          int(mode == 1 and rng.randrange(2) != 0)))
        for mode in range(1, 5):
            for line in (18, 19):
                for column in range(24):
                    for bits in (0, 0x80000000, 1, 0x7fffff, 0x800000, 0x800001,
                                 0x80000001, 0x807fffff, 0x80800000):
                        cases.append((mode, raster.float_bits(224.0), 0, 0, bits,
                                      line * 1364 + 252 + column, line, 0))
        content = timing_texture.famicom_phase_source()
        directory = vulkan_compute.CACHE / ("famicom-phase-" + hashlib.sha256(
            content.encode("utf-8")).hexdigest())
        timing_texture.cache_text(directory / "famicom-phase-test.inc", content)
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-famicom-phase.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include", directory])
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "pseudo64-famicom-phase.comp",
            [field_phase.generated_profile_include(), width.generated_width_include(),
             geometry.generated_geometry_include()])
        raster.require_no_fp64(candidate)
        words = [value for case in cases for value in (*case, 0, 0, 0)]
        actual, device = raster.dispatch_words(reference, words, 11)
        proposed, other = raster.dispatch_words(candidate, words, 11)
        self.assertEqual(device, other)
        mismatches = []
        for index, case in enumerate(cases):
            offset = raster.float_from_bits(case[4])
            if not (-180.0 <= offset <= 180.0 and offset == math.floor(offset)):
                continue
            if actual[index * 11 + 10] != proposed[index * 11 + 10]:
                mismatches.append((case, actual[index * 11 + 10], proposed[index * 11 + 10]))
        self.assertEqual(mismatches, [], f"gate mismatches ({len(mismatches)}): {mismatches[:5]}")

    def test_famicom_fragment_packed_texture(self):
        """Compare the full waveform at real packed coordinates against an independent oracle."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = next(profile for profile in profiles if profile["name"] == "sfc")["modes"]
        records, expected, representatives = [], [], {}
        colors, waveform_states = set(), set()
        reciprocal = raster.float_from_bits(raster.float_bits(0.01))

        def voltage(color, level, emphasis, phase_index):
            """Calculate the expected Famicom waveform voltage bits."""
            emph = color < 14 and any((emphasis & bit) and (gate + phase_index) % 12 < 6
                                      for bit, gate in ((1, 12), (2, 4), (4, 8)))
            high = (color + phase_index) % 12 < 6
            if color >= 14:
                ire = 0
            elif color == 0 or (high and color != 13):
                ire = (26, 51, 82, 82)[level] if emph else (43, 74, 110, 110)[level]
            else:
                ire = (-17, -8, 19, 56)[level] if emph else (-12, 0, 34, 80)[level]
            return raster.float_bits(ire * reciprocal)

        for mode_id, mode in enumerate(modes, 1):
            for line in (17, 18, 19, 100, 101, 102, 103, 241, 242, 259, 260, 261, 262, 311, 312):
                columns = range(512) if 100 <= line <= 103 else (-252, -1, 0, 1, 23, 511, 1022, 1023, 1024, 1100)
                for column in columns:
                    height = 224.0 if column % 2 else 448.0
                    frame = (column // 64) % 4
                    field = float((column // 32) % 2)
                    odd = ((frame + int(mode["first_field"] == "odd") + int(field)) & 1) != 0
                    scan = "interlaced" if height > mode["raster"]["interlace_height_threshold"] else "progressive"
                    adjustment = sum(item["clocks"] - mode["clocks_per_line"]
                                     for item in mode.get("line_overrides", [])
                                     if item["scan"] == scan and item["field"] == ("odd" if odd else "even")
                                     and line >= item["line"])
                    sample = line * mode["clocks_per_line"] + adjustment + 252 + column
                    x, y = sample % 1024, sample // 1024
                    color, level, emphasis = x % 16, y % 4, (x // 16) % 8
                    colors.add((color, level, emphasis))
                    offset = (column % 7 - 3) * 30
                    debug_pal = int(mode_id == 1 and column % 3 == 0)
                    record = (mode_id, raster.float_bits(height), frame, raster.float_bits(field),
                              raster.float_bits(float(offset)), sample, debug_pal, 1)
                    clocks = mode["field_clocks"][scan]
                    first = (mode["first_field"] == "odd") != (field > 0.5)
                    elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                    if frame % 2:
                        elapsed += clocks["odd" if first else "even"]
                    ratio = Fraction(mode["pixel_clock_multiplier"][1], mode["pixel_clock_multiplier"][0])
                    initial = raster.float_from_bits(raster.float_bits(float(
                        (elapsed * ratio + Fraction(offset, 360)) % 1)))
                    pal = mode_id != 1 or debug_pal != 0
                    phase64 = sample * float(ratio) + initial + raster.float_from_bits(
                        raster.float_bits((-75.0 if pal else -60.0) / 360.0))
                    phase = raster.float_from_bits(raster.float_bits(phase64 - math.floor(phase64)))
                    if pal and line % 2:
                        phase = raster.float_from_bits(raster.float_bits((-phase) % 1.0))
                    phase_index = int(math.floor(12.0 * phase + 1e-4)) % 12
                    field_length = clocks["odd" if odd else "even"]
                    if sample >= field_length:
                        pixel = (0, 0, 0, 0)
                    elif not (18 <= line < 242 and 0 <= column < 1024):
                        source_reciprocal = raster.float_from_bits(raster.float_bits(1.0 / 15.0))
                        pixel = (raster.float_bits(color * source_reciprocal), 0, 0, raster.float_bits(1.0))
                    else:
                        waveform_states.add((color, level, emphasis, phase_index))
                        representatives.setdefault((color, level, emphasis),
                                                   (record, phase_index, pal and line % 2, offset))
                        pixel = (voltage(color, level, emphasis, phase_index), 0, 0, raster.float_bits(1.0))
                    for source_width in (256.0, 512.0):
                        records.append((*record, raster.float_bits(source_width)))
                        expected.append(pixel)
        self.assertEqual(len(colors), 512)
        self.assertEqual(len(representatives), 512)
        for (color, level, emphasis), (record, phase_index, inverted, offset) in representatives.items():
            for step in range(12):
                adjusted_offset = (offset + step * 30 + 180) % 360 - 180
                adjusted_phase = (phase_index + (-step if inverted else step)) % 12
                adjusted = (*record[:4], raster.float_bits(float(adjusted_offset)), *record[5:])
                waveform_states.add((color, level, emphasis, adjusted_phase))
                for source_width in (256.0, 512.0):
                    records.append((*adjusted, raster.float_bits(source_width)))
                    expected.append((voltage(color, level, emphasis, adjusted_phase), 0, 0,
                                     raster.float_bits(1.0)))
        self.assertEqual(len(waveform_states), 512 * 12)
        for lane in range(11):
            records.extend(((1, raster.float_bits(224.0), 0, 0, 0, 18 * 1364 + 252, 0, 0, raster.float_bits(256.0)),
                            (1, raster.float_bits(224.0), 0, 0, 0, lane, 0, 1, raster.float_bits(256.0)),
                            (1, raster.float_bits(224.0), 0, 0, 0, 900000, 0, 1, raster.float_bits(256.0))))
            source_reciprocal = raster.float_from_bits(raster.float_bits(1.0 / 15.0))
            expected.extend(((raster.float_bits(1.0), 0, raster.float_bits(1.0), raster.float_bits(1.0)),
                             (raster.float_bits(lane * source_reciprocal), 0, 0, raster.float_bits(1.0)),
                             (0, 0, 0, 0)))
        while len(records) % 11:
            records.append(records[-1])
            expected.append(expected[-1])
        rows = len(records) // 11
        words = [0] * 44 + [value for record in records for value in record]
        data = struct.pack(f"<{len(words)}I", *words)
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", [])
        producer = vulkan_compute.compile_shader(Path("integration") / "famicom-waveform-producer.frag", [])
        reference = famicom_waveform.compile_waveform(False, physical_source=True)
        candidate = famicom_waveform.compile_waveform(True, physical_source=True)
        actual, device = vulkan_compute.execute_fragments(
            vertex, producer, reference, data, rows=rows, buffer_words=len(words), source_size=(1024, 512))
        proposed, other = vulkan_compute.execute_fragments(
            vertex, producer, candidate, data, rows=rows, buffer_words=len(words), source_size=(1024, 512))
        self.assertEqual(device, other)
        actual_pixels = list(struct.iter_unpack("<4I", actual))
        proposed_pixels = list(struct.iter_unpack("<4I", proposed))
        mismatches = [(records[i], actual_pixels[i], proposed_pixels[i])
                      for i in range(len(records)) if actual_pixels[i] != proposed_pixels[i]]
        self.assertEqual(mismatches[:5], [], f"waveform mismatches: {len(mismatches)}")
        mismatches = [(records[i], actual_pixels[i], expected[i])
                      for i in range(len(records)) if actual_pixels[i] != expected[i]]
        self.assertEqual(mismatches[:5], [], f"waveform oracle mismatches: {len(mismatches)}")


if __name__ == "__main__":
    unittest.main()
