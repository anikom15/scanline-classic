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
from harness import timing_texture
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanFamicomPrecisionTests(unittest.TestCase):
    """Check Famicom carrier phase and gate decisions."""

    @staticmethod
    def famicom_modes():
        """Return (generated mode index, profile mode) pairs for profile 7."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        first = 1 + sum(len(profile["modes"]) for profile in profiles if profile["id"] < 7)
        modes = next(profile["modes"] for profile in profiles if profile["id"] == 7)
        return list(enumerate(modes, first))

    @staticmethod
    def field_start(mode, frame, field):
        """Return the clocks elapsed before a frame."""
        clocks = mode["field_clocks"]["progressive"]
        elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
        if frame % 2:
            first_odd = (mode["first_field"] == "odd") != bool(field)
            elapsed += clocks["odd" if first_odd else "even"]
        return elapsed

    @staticmethod
    def line_start(mode, frame, field, line):
        """Return the first sample of a line, including any shortened line."""
        parity = "odd" if (frame + (mode["first_field"] == "odd") + field) % 2 else "even"
        start = line * mode["clocks_per_line"]
        for item in mode["line_overrides"]:
            if item["field"] == parity and line >= item["line"]:
                start += item["clocks"] - mode["clocks_per_line"]
        return start

    @staticmethod
    def active_left(mode):
        """Return the first picture clock of a line."""
        return (mode["raster"]["horizontal_sync_cycles"]
                + mode["raster"]["horizontal_back_porch_cycles"])

    def render_famicom(self, records):
        """Return waveform voltages and decoder phases for each record.

        A record is (mode, frame, field, PHASE_ZERO, sample, color, level, emphasis),
        optionally followed by differential gain and phase. The neighboring sample
        has the same color.
        """
        shader = vulkan_compute.compile_shader(
            Path("integration") / "famicom-waveform.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"])
        words = []
        for mode, frame, field, offset, sample, color, level, emphasis, *distortion in records:
            gain, phase = distortion or (0.0, 0.0)
            words.extend((mode, frame, field, raster.float_bits(offset), sample,
                          color, level, emphasis, raster.float_bits(gain),
                          raster.float_bits(phase), 0, 0))
        observed, _ = raster.dispatch_words(shader, words, 12)
        return ([raster.float_from_bits(word) for word in observed[10::12]],
                [raster.float_from_bits(word) for word in observed[11::12]])

    def test_titler_chroma_gain_on_composite_and_svideo(self):
        """Composite applies chroma gain once; S-Video leaves it for its amplifier."""
        source = (raster.ROOT / "shaders" / "sys-ybr-yc.slang").read_text(encoding="utf-8")
        start = "    vec2 yc = modulate_sys_component_yc("
        end = "    FragColor = vec4(mix(cv, yc, SVIDEO), 0.0, 0.0);"
        self.assertEqual(source.count(start), 1)
        self.assertEqual(source.count(end), 1)
        output = start + source.split(start, 1)[1].split(end, 1)[0] + end
        template = (raster.ROOT / "tests" / "shadercases" / "integration" /
                    "sys-ybr-yc-gain.comp.in").read_text(encoding="utf-8")
        generated = template.replace("@OUTPUT@", output)
        digest = hashlib.sha256(generated.encode("utf-8")).hexdigest()
        path = vulkan_compute.CACHE / ("sys-ybr-yc-gain-" + digest) / "gain.comp"
        timing_texture.cache_text(path, generated)
        shader = vulkan_compute.compile_shader(path, [raster.ROOT / "shaders" / "include"])
        cases = ((0.0, 0.0), (0.0, -3.0), (1.0, 0.0), (1.0, -3.0))
        words = [value for svideo, gain in cases
                 for value in (raster.float_bits(svideo), raster.float_bits(gain), 0, 0)]
        observed, _ = raster.dispatch_words(shader, words, 4)
        chroma = -0.125 * 0.877283
        for index, (svideo, gain) in enumerate(cases):
            with self.subTest(svideo=svideo, gain=gain):
                result = [raster.float_from_bits(word) for word in observed[index * 4 + 2:index * 4 + 4]]
                expected = (0.5, chroma) if svideo else (0.5 + chroma * 10 ** (gain / 20), 0.0)
                for actual, value in zip(result, expected):
                    self.assertAlmostEqual(actual, value, places=6)

    def test_famicom_hues_profile7(self):
        """Every hue decodes at its own angle, and PHASE_ZERO moves only the decoder."""
        cases = []
        for mode, timing_mode in self.famicom_modes():
            pal = timing_mode["standard"] != "ntsc"
            for frame in (0, 1, 2):
                for field in (0, 1):
                    for line in (100, 101):
                        for color in range(1, 13):
                            cases.append((mode, timing_mode, pal, frame, field, line, color, 0))
            for offset in (-180, -1, 1, 90, 180):
                for line in (100, 101):
                    for color in (1, 8):
                        cases.append((mode, timing_mode, pal, 1, 0, line, color, offset))
        records = []
        for mode, timing_mode, pal, frame, field, line, color, offset in cases:
            start = self.line_start(timing_mode, frame, field, line)
            left = self.active_left(timing_mode)
            # Two whole subcarrier cycles of one flat color.
            records.extend((mode, frame, field, offset, start + left + column, color, 1, 0)
                           for column in range(24))
        voltages, phases = self.render_famicom(records)
        amplitudes = set()
        for index, (mode, timing_mode, pal, frame, field, line, color, offset) in enumerate(cases):
            alternate = pal and line % 2 == 1
            sine = cosine = 0.0
            for column in range(24):
                sample = records[index * 24 + column][4]
                carrier = 2 * math.pi * (float(Fraction(sample, 12) % 1) + phases[index * 24])
                sine += voltages[index * 24 + column] * math.sin(carrier) / 12
                cosine += voltages[index * 24 + column] * math.cos(carrier) / 12
            if alternate:
                cosine = -cosine
            # The 2C07 leaves alternate lines 30 degrees behind after the V switch.
            # PHASE_ZERO turns the alternate PAL lines the opposite way.
            if alternate:
                expected = 30 * color - 105 + offset
            else:
                expected = 30 * color - (75 if pal else 60) - offset
            observed = math.degrees(math.atan2(cosine, sine))
            with self.subTest(mode=mode, frame=frame, field=field, line=line, color=color,
                              offset=offset):
                self.assertAlmostEqual((observed - expected + 180) % 360 - 180, 0, places=3)
                amplitudes.add((pal, round(math.hypot(sine, cosine), 4)))
        # Saturation must not depend on the hue.
        self.assertEqual(len(amplitudes), 2, amplitudes)

    def test_famicom_differential_gain_and_phase(self):
        """Lag and attenuation grow with luminance and do not disturb each other."""
        low, high = (-12, 0, 34, 80), (43, 74, 110, 110)
        settings = ((0.0, 0.0), (0.2, 0.0), (0.0, 20.0), (0.2, 20.0), (0.0, -20.0), (0.0, 180.0))
        cases = []
        for mode, timing_mode in self.famicom_modes():
            pal = timing_mode["standard"] != "ntsc"
            for line in (100, 101):
                for color in (1, 8):
                    for level in range(4):
                        for gain, phase in settings:
                            cases.append((mode, timing_mode, pal, line, color, level, gain, phase))
        records = []
        for mode, timing_mode, pal, line, color, level, gain, phase in cases:
            # Start inside the picture so that every neighbor has the same color.
            start = self.line_start(timing_mode, 0, 0, line) + self.active_left(timing_mode) + 12
            records.extend((mode, 0, 0, 0.0, start + column, color, level, 0, gain, phase)
                           for column in range(24))
        voltages, phases = self.render_famicom(records)
        measured = {}
        for index, case in enumerate(cases):
            # V on the real axis, U on the imaginary one: a hue lag turns this forward.
            fundamental = 0j
            for column in range(24):
                sample = records[index * 24 + column][4]
                carrier = 2 * math.pi * (float(Fraction(sample, 12) % 1) + phases[index * 24])
                fundamental += voltages[index * 24 + column] * complex(
                    math.cos(carrier), math.sin(carrier)) / 12
            if case[2] and case[3] % 2:
                fundamental = fundamental.conjugate()
            mean = sum(voltages[index * 24:index * 24 + 24]) / 24
            measured[case[0], case[3], case[4], case[5], case[6], case[7]] = (fundamental, mean)
        for mode, _, pal, line, color, level, gain, phase in cases:
            clean, clean_mean = measured[mode, line, color, level, 0.0, 0.0]
            observed, mean = measured[mode, line, color, level, gain, phase]
            drive = (low[level] + high[level]) / 200
            # A negative differential phase lags.
            lag = -math.copysign(min(abs(phase) * drive, 30), phase)
            # The V switch reverses the apparent direction on alternate PAL lines.
            if pal and line % 2:
                lag = -lag
            ratio = observed / clean
            with self.subTest(mode=mode, line=line, color=color, level=level,
                              gain=gain, phase=phase):
                self.assertAlmostEqual(abs(ratio), 1 - gain * drive, places=4)
                self.assertAlmostEqual(math.degrees(math.atan2(ratio.imag, ratio.real)),
                                       lag, places=3)
                self.assertAlmostEqual(mean, clean_mean, places=5)

    def test_famicom_levels_and_emphasis(self):
        """Each sample is one generator step, including emphasis."""
        low, high = (-12, 0, 34, 80), (43, 74, 110, 110)
        low_emph, high_emph = (-17, -8, 19, 56), (26, 51, 82, 82)

        def ire(color, level, emphasis, step):
            """Return the level at one color generator step."""
            if color >= 14:
                return 0
            attenuate = any(emphasis & bit and (step + shift) % 12 < 6
                            for bit, shift in ((1, 0), (2, 4), (4, 8)))
            is_high = color == 0 or (color != 13 and (color + step) % 12 < 6)
            if attenuate:
                return (high_emph if is_high else low_emph)[level]
            return (high if is_high else low)[level]

        records, expected = [], []
        for mode, timing_mode in self.famicom_modes():
            pal = timing_mode["standard"] != "ntsc"
            start = self.line_start(timing_mode, 0, 0, 100) + self.active_left(timing_mode)
            elapsed = self.field_start(timing_mode, 0, 0)
            for color in (0, 1, 6, 12, 13, 14, 15):
                for level in range(4):
                    for emphasis in range(8):
                        for column in range(12):
                            step = (elapsed + start + column) % 12
                            records.append((mode, 0, 0, 0.0, start + column, color, level, emphasis))
                            generator = (step + (9 if pal else 10)) % 12
                            expected.append(ire(color, level, emphasis, generator) / 100)
        for record, observed, value in zip(records, self.render_famicom(records)[0], expected):
            self.assertAlmostEqual(observed, value, places=6, msg=str(record))

    def test_famicom_sync_pulses(self):
        """Blanking carries PPU horizontal sync and serrated vertical sync."""
        records, expected = [], []
        for mode, timing_mode in self.famicom_modes():
            pal = timing_mode["standard"] == "pal"
            # Horizontal sync is 25 dots; the vertical pulse 320 (PAL) or 318 dots.
            hsync, vsync = (250, 3200) if pal else (200, 2544)
            # Lines 0-2 are vertical sync, 3 is blanked and 20 is a picture line.
            for line, width in ((0, vsync), (2, vsync), (3, hsync), (20, hsync)):
                for column, synced in ((0, True), (width - 1, True), (width, False)):
                    sample = line * timing_mode["clocks_per_line"] + column
                    records.append((mode, 0, 0, 0.0, sample, 5, 2, 0))
                    expected.append(synced)
        for record, observed, synced in zip(records, self.render_famicom(records)[0], expected):
            with self.subTest(mode=record[0], sample=record[4]):
                if synced:
                    self.assertAlmostEqual(observed, -0.37, places=6)
                else:
                    # Outside sync, blanking passes the source red channel.
                    self.assertAlmostEqual(observed, 5 / 15, places=6)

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
            (60.09847, 0.0, 0.0, 4.0, modes[3]),
            (60.09847, 0.0, 0.0, 0.0, modes[0]),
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
            self.assertEqual(tuple(observed[base + 3:base + 6]), (0, 12, 1))
            self.assertEqual(observed[base], self.famicom_modes()[modes.index(mode)][0])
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


if __name__ == "__main__":
    unittest.main()
