"""Check timing texture transport and consumers."""

from dataclasses import replace
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import struct
import unittest

from experiments.harness import pseudo64_field_phase_experiment as phase
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import presentation_filter
from harness import vulkan_compute

from shader_tests.timing_texture.support import _TimingTextureSupport


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingTextureTests(_TimingTextureSupport, unittest.TestCase):
    """Check timing texture transport and consumers."""

    def test_profile_send_matches_legacy_and_phase_reference(self):
        """Compare descriptor and signal transport with legacy and JSON phase oracle."""
        profiles, _ = phase.profile_cases()
        selected = [
            replace(next(case for case in profiles if case.label == label
                         and case.frame == frame and case.field_odd == field), height=height)
            for label, height, frame, field in (
                ("sfc/ntsc/progressive", 240, 1, 0),
                ("sfc/pal/interlaced", 480, 2, 1),
                ("psx/ntsc/progressive", 240, 3, 0),
            )
        ]
        results, _ = phase.compare([replace(case, phase_zero=0.1) for case in selected], generated_profiles=True)
        for case, reference in zip(selected, results):
            with self.subTest(case=case.label):
                texels = self.render(case.mode, case.height, case.frame, case.field_odd, offset=0.1)
                self.assertEqual(texels[10], (1.0, 0.0, 0.0, 1.0))
                expected_phase = raster.float_from_bits(reference["expected"])
                error = abs(texels[7][0] - expected_phase) % 1.0
                self.assertLessEqual(min(error, 1.0 - error) * 360.0, 1.0)
                expected_width = width.oracle(width.Case(case.mode, raster.float_bits(32), 0, False, 0))
                expected_output = width.oracle(width.Case(case.mode, raster.float_bits(16), 0, False, 0))
                self.assertEqual(texels[8][0], raster.float_from_bits(raster.float_bits(expected_width)))
                self.assertEqual(texels[8][1], raster.float_from_bits(raster.float_bits(expected_output)))
                clock, nominal_bits = width.profiles()[case.mode]
                nominal = raster.float_from_bits(nominal_bits)
                expected_rate = raster.float_from_bits(raster.float_bits(
                    texels[8][1] * float(clock) / nominal))
                self.assertEqual(texels[8][2], expected_rate)
                self.assertEqual(texels[8][3], texels[8][0])
                candidate = self.render(case.mode, case.height, case.frame, case.field_odd,
                                        offset=0.1, candidate=True)
                self.assertEqual(candidate[10], texels[10])
                self.assertEqual(candidate[8], texels[8])
                delta = abs(candidate[7][0] - texels[7][0]) % 1.0
                self.assertLessEqual(min(delta, 1.0 - delta) * 360.0, 1.0)
                for actual, expected in zip(candidate[9][:2], texels[9][:2]):
                    self.assertAlmostEqual(actual, expected, places=5)

    def test_valid_catalog_mode_scan_payloads(self):
        """Check every catalog-valid profile/mode/scan descriptor through the texture."""
        document = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        cases = []
        mode_id = 0
        for profile in document["profiles"]:
            for mode in profile["modes"]:
                mode_id += 1
                for interlaced in (False, True):
                    scan = "interlaced" if interlaced else "progressive"
                    if scan not in mode.get("field_lines", {}):
                        continue
                    threshold = mode.get("raster", {}).get("interlace_height_threshold")
                    output = next((
                        candidate for candidate in profile["output_modes"]
                        if mode["name"] in candidate["timing_modes"]
                        and candidate.get(
                            "interlaced",
                            threshold is not None and candidate["size"][1] > threshold,
                        ) == interlaced
                    ), None)
                    if output is None:
                        continue
                    cases.append((mode_id, mode, scan, interlaced, output["size"]))

        self.assertEqual(len(cases), 41)
        for mode_id, mode, scan, interlaced, size in cases:
            first_odd = mode["first_field"] == "odd"
            overrides = [
                override for override in mode.get("line_overrides", [])
                if override["scan"] == scan
            ]
            parity = overrides[0]["field"] if overrides else ("odd" if first_odd else "even")
            field = float((parity == "odd") != first_odd)
            texels = self.render(mode_id, height=size[1], frame=0, field=field, index=0, gate=6)
            line_clocks = mode.get("line_clocks", {})
            expected_pattern = (
                line_clocks.get("odd", mode["clocks_per_line"]),
                line_clocks.get("even", mode["clocks_per_line"]),
                mode["clocks_per_line"],
                mode["field_lines"][scan][parity],
            )
            exceptions = [override for override in overrides if override["field"] == parity]
            expected_exception = (
                exceptions[0]["line"],
                exceptions[0]["clocks"] - (
                    line_clocks.get("odd" if exceptions[0]["line"] % 2 else "even",
                                    mode["clocks_per_line"])
                ),
            ) if exceptions else (0, 0)

            with self.subTest(mode=mode_id, scan=scan, size=size):
                self.assertEqual(texels[0][0], float(mode_id))
                self.assertEqual(texels[1][0], float(interlaced))
                self.assertEqual(texels[1][1], float(parity == "odd"))
                self.assertEqual(texels[4], tuple(map(float, expected_pattern)))
                self.assertEqual(texels[5][:2], (float(bool(exceptions)), 11.0))
                self.assertEqual(texels[6][:2], tuple(map(float, expected_exception)))

    def test_header_and_size_validation(self):
        """Reject an invalid version and invalid supplied texture dimensions."""
        for version in (1013.0, 1014.0, 1017.0):
            with self.subTest(version=version):
                texels = self.render(header=raster.float_bits(version))
                self.assertEqual(texels[10], (0.0, 0.0, 0.0, 1.0))
                self.assertEqual(texels[0][3], 0.0)
                rejected = self.render(header=raster.float_bits(version), candidate_consumer=True)
                self.assertTrue(all(math.isnan(value) for value in rejected[0]))
        canonical = self.render(header=raster.float_bits(1016.0))
        self.assertEqual(canonical[10], (1.0, 0.0, 0.0, 1.0))
        self.assertEqual(canonical[0][3], 1.0)
        short_1016 = self.render(header=raster.float_bits(1016.0), source_size=(10, 1))
        self.assertEqual(short_1016[10][0], 0.0)

    def test_invalid_profile_invalidates_scalar_send(self):
        """An invalid profile must not produce an accepted timing texture."""
        texels = self.render(mode=0xffffffff)
        self.assertEqual(texels[10][0], 0.0)
        self.assertEqual(texels[0][3], 0.0)
        self.assertTrue(math.isnan(texels[8][0]))

    def test_field_and_subframe_rates_through_texture(self):
        """Check parity and subframe rate transport against catalog clocks."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        modes = [mode for profile in profiles for mode in profile["modes"]]
        for mode, height, frame, field in (
                (1, 240, 0, 0), (1, 480, 1, 0), (2, 480, 0, 1),
                (3, 240, 1, 0), (4, 480, 0, 1), (6, 480, 1, 1),
                (11, 240, 1, 0), (19, 240, 0, 1), (22, 242, 0, 0),
                (23, 242, 1, 1)):
            data = modes[mode - 1]
            threshold = data["raster"].get("interlace_height_threshold")
            scan = "interlaced" if threshold is not None and height > threshold else "progressive"
            odd = (frame + int(data["first_field"] == "odd") + field) % 2
            clocks = data["field_clocks"][scan]["odd" if odd else "even"]
            pixel_clock = float(width.profiles()[mode][0])
            rate = Fraction.from_float(pixel_clock) / clocks
            for subframes in (1, 2, 16, 0, 17):
                with self.subTest(mode=mode, height=height, frame=frame, field=field, subframes=subframes):
                    words = [mode, raster.float_bits(height), frame, raster.float_bits(field)]
                    words.extend([0] * (44 - len(words)))
                    words[12] = 7
                    words[24] = subframes + 1
                    output, _ = vulkan_compute.execute_fragments(
                        *self.shaders, struct.pack("<44I", *words))
                    actual = struct.unpack_from("<4I", output)
                    expected_field = raster.float_bits(float(rate))
                    expected_subframe = raster.float_bits(float(rate * subframes)) if 1 <= subframes <= 16 else 0
                    self.assertEqual(actual, (expected_field, expected_subframe,
                                              raster.float_bits(1.0),
                                              raster.float_bits(float(1 <= subframes <= 16))))

    def test_selected_mode_changes_through_texture(self):
        """Check profile selection changes are reflected in produced timing."""
        for profile, override, height, expected_mode in (
                (1, 1, 240, 1), (1, 2, 240, 2), (1, 3, 240, 3),
                (1, 4, 240, 4), (6, 1, 242, 22), (6, 2, 242, 23),
                (1, 1, 240, 1)):
            with self.subTest(profile=profile, override=override):
                words = [0, raster.float_bits(height), 0, raster.float_bits(0.0)]
                words.extend([0] * (44 - len(words)))
                words[25] = 1
                words[26] = raster.float_bits(profile)
                words[27] = raster.float_bits(override)
                output, _ = vulkan_compute.execute_fragments(
                    *self.shaders, struct.pack("<44I", *words))
                actual = struct.unpack_from("<4f", output)
                self.assertEqual(actual[0], float(expected_mode))
                self.assertEqual(actual[3], 1.0)

    def test_profile_zero_does_not_crash_producer(self):
        """Unused profile zero must remain safe for automatic and explicit modes."""
        for override in (0, 1):
            with self.subTest(override=override):
                words = [0, raster.float_bits(240.0), 0, raster.float_bits(0.0)]
                words.extend([0] * (44 - len(words)))
                words[25] = 1
                words[27] = raster.float_bits(override)
                vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], self.validation_reader,
                    struct.pack("<44I", *words))

    def test_vga_geometry_from_transported_clock(self):
        """Use the uniform VGA rate with transported native and SD geometry."""
        for mode, height in ((1, 240), (2, 480), (11, 240), (19, 240), (22, 242)):
            clock, nominal_bits = width.profiles()[mode]
            nominal = raster.float_from_bits(nominal_bits)
            clock = raster.float_from_bits(raster.float_bits(float(clock)))
            for requested in (0.0, 0.1, 16.0, 25.0, 30.0, 32.0, 100.0, 250.0):
                with self.subTest(mode=mode, requested=requested):
                    texels = self.render(mode=mode, height=height, gate=8, index=requested)
                    actual = texels[0]
                    self.assertEqual(actual[:2], actual[2:])
                    if requested == 0.0:
                        self.assertEqual(actual[:2], (nominal, clock))
                    elif requested not in (16.0, 32.0):
                        f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
                        hz = f32(f32(requested) * 1.0e6)
                        expected_width = f32(f32(nominal * hz) / clock)
                        expected_rate = (hz if expected_width < 1.0
                                         else f32(f32(expected_width / nominal) * clock))
                        self.assertLessEqual(abs(raster.float_bits(actual[0])
                                                 - raster.float_bits(max(1.0, expected_width))), 2)
                        self.assertLessEqual(abs(raster.float_bits(actual[1])
                                                 - raster.float_bits(expected_rate)), 2)

    def test_cfetch_raster_exception_tail(self):
        """Expose only catalog-backed exception tails through the public fetch API."""
        cases = (
            (1, 240, 1, 0, 259, -4),
            (2, 480, 3, 1, 18, 4),
            (3, 240, 1, 0, 259, -4),
            (4, 480, 3, 1, 18, 4),
            (23, 242, 0, 0, 0, 0),
        )
        for mode, height, frame, field, line, delta in cases:
            with self.subTest(mode=mode, height=height):
                texels = self.render(mode=mode, height=height, frame=frame,
                                     field=field, gate=6, index=0)
                count = 1 if line else 0
                self.assertEqual(texels[5][:2], (float(count), 11.0))
                self.assertEqual(texels[6][:2], (float(line), float(delta)))

    def test_cfetch_multi_exception_tail(self):
        """Verify production constructs multiple exception records."""
        tail = ((18, 4), (259, -4))
        texels = self.render(mode=23, height=242, gate=6, index=0, tail=tail)
        self.assertEqual(texels[5][:2], (2.0, 11.0))
        for index, pair in enumerate(tail):
            actual = self.render(mode=23, height=242, gate=6, index=index, tail=tail)
            self.assertEqual(actual[6][:2], (float(pair[0]), float(pair[1])))
        expected = self.render(mode=1, height=240, gate=9)[0]
        self.assertEqual(self.render(mode=1, height=240, gate=9, tail=tail)[0], expected)

    def test_famicom_gate_state_through_texture(self):
        """Transport exact carrier ratios and selected field clocks after the tail."""
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        for mode, profile in enumerate(profiles[0]["modes"], 1):
            for height, scan in ((224, "progressive"), (448, "interlaced")):
                ratio_numerator, ratio_denominator = profile["pixel_clock_multiplier"]
                clocks = profile["field_clocks"][scan]
                expected = (float(ratio_denominator), float(ratio_numerator),
                            float(clocks["even"]), float(clocks["odd"]))
                for frame in (0, 1):
                    with self.subTest(mode=mode, height=height, frame=frame):
                        actual = self.render(mode=mode, height=height, frame=frame, gate=9)
                        self.assertEqual(actual[0], expected)
        self.assertEqual(self.render(mode=23, height=242, gate=9)[0], (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(self.render(mode=1, height=240, frame=1, gate=9,
                                     source_size=(12, 1))[0], (0.0, 0.0, 0.0, 0.0))
        self.assertNotEqual(self.render(mode=1, height=240, frame=1, gate=9,
                                        source_size=(13, 1))[0], (0.0, 0.0, 0.0, 0.0))

    def test_famicom_gate_decisions_from_transported_state(self):
        """Check exact phase and gate decisions using the transported operands."""
        include = [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(Path("integration") / "famicom-fetch-gate-reader.frag", include)
        profiles = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))["profiles"]
        for mode, profile in enumerate(profiles[0]["modes"], 1):
            ratio_num, ratio_den = profile["pixel_clock_multiplier"]
            carrier = Fraction(ratio_den, ratio_num)
            for height, scan in ((224, "progressive"), (448, "interlaced")):
                clocks = profile["field_clocks"][scan]
                for frame in (0, 1, 0xffffffff):
                    for field in (0, 1):
                        first_odd = (profile["first_field"] == "odd") != bool(field)
                        elapsed = (frame // 2) * (clocks["even"] + clocks["odd"])
                        if frame % 2:
                            elapsed += clocks["odd" if first_odd else "even"]
                        for offset in (-180, 0, 180):
                            with self.subTest(mode=mode, height=height, frame=frame, field=field, offset=offset):
                                words = [mode, raster.float_bits(height), frame, raster.float_bits(field)]
                                words.extend([0] * (44 - len(words)))
                                words[30:34] = [24800, offset & 0xffffffff, 19, int(mode != 1)]
                                output, _ = vulkan_compute.execute_fragments(
                                    self.shaders[0], self.shaders[1], reader, struct.pack("<44I", *words))
                                for index, actual in enumerate(struct.iter_unpack("<4f", output)):
                                    phase = ((elapsed + 24800 + index) * carrier
                                             + Fraction(offset - (75 if mode != 1 else 60), 360)) % 1
                                    if mode != 1:
                                        phase = (-phase) % 1
                                    degrees = phase * 360
                                    self.assertEqual(degrees.denominator, 1)
                                    self.assertEqual(actual, (float(degrees), float(int(phase * 12)), 0.0, 1.0))

    def test_iq_geometry_from_timing_texture(self):
        """Derive RF geometry and fit from transported CV state."""
        for mode, height, frame, field in ((1, 240, 1, 0), (2, 480, 1, 1), (23, 242, 0, 0)):
            for source_iq, output_iq in ((False, False), (False, True), (True, False), (True, True)):
                for source_size, output_size in ((1, 1024), (1024, 1), (1024, 1024)):
                    with self.subTest(mode=mode, source_iq=source_iq, output_iq=output_iq,
                                      source_size=source_size, output_size=output_size):
                        words = [mode, raster.float_bits(height), frame, raster.float_bits(field)]
                        words.extend([0] * (44 - len(words)))
                        words[12] = 10
                        words[34:38] = [source_size, source_size, output_size, output_size]
                        words[38:40] = [int(source_iq), int(output_iq)]
                        output, _ = vulkan_compute.execute_fragments(
                            *self.shaders, struct.pack("<44I", *words))
                        values = list(struct.iter_unpack("<4f", output))
                        self.assertEqual(values[0], values[1])
                        cv_length, iq_length, cv_width, iq_width = values[0]
                        self.assertEqual(iq_length, math.ceil(cv_length * 0.5))
                        expected_width = 1 << ((int(iq_length - 1).bit_length() + 1) // 2)
                        self.assertEqual(iq_width, expected_width)
                        self.assertEqual(values[2][0], values[2][1])
                        source_length, source_width = (iq_length, iq_width) if source_iq else (cv_length, cv_width)
                        output_length, output_width = (iq_length, iq_width) if output_iq else (cv_length, cv_width)
                        self.assertEqual(values[2][0], float(
                            source_size >= source_width and source_size >= math.ceil(source_length / source_width)
                            and output_size >= output_width and output_size >= math.ceil(output_length / output_width)))
                        self.assertEqual(values[2][2:], values[3][:2])

    def test_timing_validation_at_consumer_boundaries(self):
        """Reject short and malformed textures before any setup is published."""
        writer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        system = presentation_filter.compile_system_setup()
        display = presentation_filter.compile_display_setup()
        cases = (
            (1, 1016, 0, 11, False),
            (5, 1016, 0, 11, False),
            (10, 1016, 0, 11, False),
            (11, 1016, 0, 11, True),
            (11, 1016, 1, 11, False),
            (64, 1016, 54, 11, False),
            (64, 1016, 1, 10, False),
            (64, 1016, 0.5, 11, False),
            (11, 1015, 0, 0, True),
        )
        for width, version, count, offset, valid in cases:
            with self.subTest(width=width, version=version, count=count, offset=offset):
                values = [0.0] * 44
                values[0] = version
                values[1] = 23.0
                values[2] = 1365.0
                values[10] = 1.0
                values[20:22] = (count, offset)
                values[24:26] = (99.0, -4.0)
                values[29] = 1.0
                values[30] = 1.0
                values[36:39] = (1.0, 1.0, 32000000.0)
                values[41:43] = (float(width), 1.0)
                data = struct.pack("<44f", *values)
                for reader in (self.validation_reader, system, display, self.frameh_reader):
                    output, _ = vulkan_compute.execute_fragments(
                        self.shaders[0], writer, reader, data, buffer_words=44, source_size=(width, 1))
                    actual = struct.unpack_from("<4f", output)
                    if reader == self.validation_reader:
                        self.assertEqual(actual, (float(valid), 0.0, 0.0, 0.0))
                    elif not valid:
                        self.assertEqual(actual, (0.0, 0.0, 0.0, 0.0))
                    elif reader == system:
                        self.assertEqual(actual[0], 3.0)
                    elif reader == display:
                        self.assertEqual(actual[0], 4.0)

    def test_production_exception_tail_boundaries(self):
        """Exercise actual first-exception reads and retained FrameH rejection."""
        for version in (1015, 1016):
            words = [1, raster.float_bits(240.0), 1, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[9] = raster.float_bits(version)
            size = (11, 1) if version == 1015 else (64, 1)
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], self.validation_reader,
                struct.pack("<44I", *words), buffer_words=44, source_size=size)
            self.assertEqual(struct.unpack_from("<4f", output), (1.0, 259.0, -4.0, 0.0))

        words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
        words.extend([0] * (44 - len(words)))
        words[20:24] = [18, raster.float_bits(4), 259, raster.float_bits(-4)]
        words[43] = 2
        data = struct.pack("<44I", *words)
        for size, reader in (((12, 1), self.validation_reader), ((64, 1), self.frameh_reader)):
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], reader, data, buffer_words=44, source_size=size)
            self.assertEqual(struct.unpack_from("<4f", output), (0.0, 0.0, 0.0, 0.0))

    def test_frameh_reads_timing_exceptions(self):
        """Run production FrameH state loading against both timing formats."""
        for mode, height, frame, field, line, delta in (
                (1, 240, 1, 0, 259, -4),
                (2, 480, 3, 1, 18, 4),
                (3, 240, 1, 0, 259, -4),
                (4, 480, 3, 1, 18, 4),
                (23, 242, 0, 0, 0, 0)):
            for version in (1015, 1016):
                for probe in ((line - 1, line) if line else (10,)):
                    with self.subTest(mode=mode, version=version, line=probe):
                        words = [mode, raster.float_bits(height), frame, raster.float_bits(field)]
                        words.extend([0] * (44 - len(words)))
                        words[9] = raster.float_bits(version)
                        words[13] = probe
                        size = (11, 1) if version == 1015 else (64, 1)
                        output, _ = vulkan_compute.execute_fragments(
                            self.shaders[0], self.shaders[1], self.frameh_reader,
                            struct.pack("<44I", *words), buffer_words=44, source_size=size)
                        actual = struct.unpack_from("<4f", output)
                        nominal = 1364 if mode in (1, 2, 3, 4) else 1365
                        expected_start = probe * nominal + (delta if line and probe >= line else 0)
                        expected_width = nominal + (delta if line and probe == line - 1 else 0)
                        self.assertEqual(actual, (expected_start, expected_width, float(bool(line)), 1.0))


if __name__ == "__main__":
    unittest.main()
