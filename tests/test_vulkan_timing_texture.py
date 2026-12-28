"""Real RGBA32F fragment producer/consumer timing transport tests."""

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
from experiments.harness import pseudo64_profile_geometry_experiment as geometry
from experiments.harness import pseudo64_width_experiment as width
from harness import timing_texture
from harness import presentation_filter
from harness import vulkan_compute


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingTextureTests(unittest.TestCase):
    """Run production send helpers and readers across real sampled images."""

    @classmethod
    def setUpClass(cls):
        """Compile real producer and texture-consuming fragment wrappers."""
        include = [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"]
        cls.shaders = [
            vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include),
            timing_texture.compile_producer(),
            timing_texture.compile_reader(),
        ]
        cls.candidate_reader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "integration" / "timing-texture-candidate.frag",
            [vulkan_compute.ROOT / "shaders" / "include",
             vulkan_compute.ROOT / "tests" / "shadercases" / "integration",
             width.generated_width_include(), geometry.generated_geometry_include()],
        )
        cls.frameh_reader = timing_texture.compile_frameh_reader()
        cls.validation_reader = vulkan_compute.compile_shader(
            Path("integration") / "timing-validation-reader.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])
        raster.require_no_fp64(cls.candidate_reader)

    def render(self, mode=1, height=240, frame=0, field=0, offset=0.0,
               injected=None, header=0, index=7, candidate=False, gate=0, line=0, sample_index=0,
               candidate_consumer=False, working_rate=None, source_size=None, tail=None):
        """Return eleven output texels from the fragment reader."""
        inputs = [mode, raster.float_bits(height), frame, raster.float_bits(field), raster.float_bits(offset),
                  int(injected is not None), *(injected or (0, 0, 0)), header, raster.float_bits(index),
                  int(candidate), int(gate), line, sample_index,
                  raster.float_bits(working_rate) if working_rate is not None else 0]
        data = struct.pack("<44I", *inputs, *([0] * (44 - len(inputs))))
        words = list(struct.unpack("<44I", data))
        if tail is not None:
            if len(tail) > 2:
                raise ValueError("Synthetic raster fixture supports at most two exceptions")
            words[43] = len(tail)
            for index, pair in enumerate(tail):
                words[20 + index * 2] = pair[0]
                words[21 + index * 2] = raster.float_bits(pair[1])
            data = struct.pack("<44I", *words)
        shaders = self.shaders[:2] + [self.candidate_reader if candidate_consumer else self.shaders[2]]
        kwargs = {"source_size": source_size} if source_size is not None else {}
        if source_size is not None:
            kwargs["buffer_words"] = len(words)
        output, _ = vulkan_compute.execute_fragments(*shaders, data, **kwargs)
        values = struct.unpack("<44f", output)
        return [values[i:i + 4] for i in range(0, 44, 4)]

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

    def test_setup_fetch_contracts(self):
        """Check each setup accessor and reject invalid dimensions or version."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(Path("integration") / "setup-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        for system, size, version in (
                (1, 3, 2), (0, 8, 4), (2, 3, 1), (3, 4, 1),
                (4, 3, 2), (5, 7, 1)):
            for actual_size, rows, actual_version, valid in (
                    (size, 1, version, True), (size - 1, 1, version, False),
                    (size + 1, 1, version, False), (size, 2, version, False),
                    (size, 1, 99, False)):
                with self.subTest(system=system, size=(actual_size, rows), version=actual_version):
                    values = [float(index) + 0.25 for index in range(44)]
                    values[0] = float(actual_version)
                    values[41] = float(actual_size)
                    values[42] = float(rows)
                    words = list(struct.unpack("<44I", struct.pack("<44f", *values)))
                    words[43] = system
                    output, _ = vulkan_compute.execute_fragments(
                        self.shaders[0], writer, reader, struct.pack("<44I", *words),
                        buffer_words=44, source_size=(actual_size, rows))
                    texels = list(struct.iter_unpack("<4f", output))
                    if not valid:
                        self.assertTrue(all(texel == (0.0, 0.0, 0.0, 0.0) for texel in texels))
                        continue
                    self.assertEqual(texels[0], (1.0, 0.0, 0.0, 0.0))
                    for record in range(1, size):
                        if system in (4, 5):
                            expected = tuple(values[(record - 1) * 4:record * 4])
                        else:
                            expected = tuple(values[record * 4:record * 4 + 4])
                        if system == 1 and record == 2:
                            expected = (expected[0], 0.0, 0.0, 0.0)
                        elif system == 2 and record == 2:
                            expected = (expected[0], expected[1], expected[2], 0.0)
                        elif system == 3 and record == 4:
                            expected = (values[1], 0.0, 0.0, 0.0)
                        self.assertEqual(texels[record], expected)
                    if system == 4:
                        self.assertEqual(texels[3], (values[8], values[9], 0.0, 0.0))
                    elif system == 5:
                        self.assertEqual(texels[7], tuple(values[24:28]))
                    if system == 2:
                        self.assertEqual(texels[3], (1.25, 0.0, 0.0, 0.0))
                    elif system == 3:
                        self.assertEqual(texels[4], (1.25, 0.0, 0.0, 0.0))

    def test_display_beam_setup_output_height_uses_consumer_image_size(self):
        """Fit presentation height to the beam's actual input allocation."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(
            Path("integration") / "setup-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        presentation_height = 240.0

        for beam_input_height, expected in ((239.0, 240.0), (480.0, 480.0), (626.0, 480.0)):
            with self.subTest(beam_input_height=beam_input_height):
                values = [0.0] * 44
                values[0] = 2.0
                values[4:8] = (0.0, 0.0, 640.0, presentation_height)
                values[40] = beam_input_height
                values[41:43] = (3.0, 1.0)
                words = list(struct.unpack("<44I", struct.pack("<44f", *values)))
                words[43] = 4
                data = struct.pack("<44I", *words)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], writer, reader, data,
                    buffer_words=44, source_size=(64, 1))
                texels = list(struct.iter_unpack("<4f", output))
                self.assertEqual(texels[4][0], expected)

    def test_famicom_active_left_uses_transported_placement(self):
        """Adjust tracked Famicom placement by the line width delta, not profile lookups."""
        shader = vulkan_compute.compile_shader(
            Path("unit") / "famicom-active-left.comp",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"],
        )
        cases = (
            (128.0, 1.0, 1365.0, 1364.0, 129.0),
            (128.0, 0.0, 1365.0, 1364.0, 128.0),
            (128.0, 1.0, 1363.0, 1364.0, 127.0),
        )
        words = [
            raster.float_bits(value)
            for case in cases
            for value in case[:4]
        ]
        output, _ = vulkan_compute.execute(
            shader, struct.pack(f"<{len(words)}I", *words), len(cases))
        actual = struct.unpack(f"<{len(words)}I", output)
        for index, case in enumerate(cases):
            with self.subTest(case=case):
                self.assertEqual(raster.float_from_bits(actual[index * 4 + 3]), case[4])

    def test_display_beam_setup_precomputes_frame_state(self):
        """Check the compact beam frame setup against GPU timing records."""
        setup = presentation_filter.compile_display_beam_setup()
        for mode, height, field in ((1, 240, 0.0), (4, 480, 1.0)):
            with self.subTest(mode=mode, height=height):
                values = [0] * 44
                values[0] = mode
                values[1] = raster.float_bits(float(height))
                values[3] = raster.float_bits(field)
                values[41] = raster.float_bits(64.0)
                values[42] = raster.float_bits(1.0)
                data = struct.pack("<44I", *values)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], setup, data,
                    buffer_words=44, source_size=(64, 1))
                actual = list(struct.iter_unpack("<4f", output))[:3]
                timing = self.render(mode, height, field=field, source_size=(64, 1))
                frame_height = timing[2][2]
                interlaced = timing[1][0]
                original_height = frame_height * 0.5 if interlaced > 0.5 else timing[0][2]
                presentation_height = frame_height if interlaced > 0.5 else original_height
                self.assertEqual(actual[0][0], 2.0)
                self.assertAlmostEqual(actual[0][1], 4.0 / 3.0, places=7)
                self.assertEqual(actual[0][2], timing[1][2] / timing[1][3])
                self.assertEqual(actual[0][3], original_height)
                self.assertEqual(actual[1], (
                    frame_height, interlaced, timing[8][1], presentation_height))
                self.assertTrue(all(math.isfinite(value) for value in actual[2][:2]))

        words = [0] * 44
        words[0] = 1
        words[1] = raster.float_bits(240.0)
        words[9] = raster.float_bits(1014.0)
        words[41] = raster.float_bits(64.0)
        words[42] = raster.float_bits(1.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
            buffer_words=44, source_size=(64, 1))
        self.assertEqual(output[:48], bytes(48))

    def test_display_beam_vga_setup_uses_requested_sample_geometry(self):
        """Check VGA beam width is transported for native and requested-rate output."""
        setup = presentation_filter.compile_display_beam_vga_setup()
        mode, height = 1, 240
        timing = self.render(mode, height, source_size=(64, 1))
        for output_fs in (0.0, 80.0):
            with self.subTest(output_fs=output_fs):
                words = [0] * 44
                words[0] = mode
                words[1] = raster.float_bits(float(height))
                words[17] = raster.float_bits(output_fs)
                words[41] = raster.float_bits(64.0)
                words[42] = raster.float_bits(1.0)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                    buffer_words=44, source_size=(64, 1))
                actual = list(struct.iter_unpack("<4f", output))[:3]
                if output_fs == 0.0:
                    expected_width = timing[0][1]
                else:
                    expected_width = timing[0][1] * (output_fs * 1.0e6) / timing[7][1]
                self.assertAlmostEqual(actual[1][2], expected_width, places=3)
                interlaced = timing[1][0]
                original_height = timing[2][2] * 0.5 if interlaced > 0.5 else timing[0][2]
                presentation_height = timing[2][2] if interlaced > 0.5 else original_height
                self.assertEqual(actual[1][3], presentation_height)

    def test_display_clamp_setup_precomputes_shared_state(self):
        """Check DSP clamp state and raster metadata are transported on GPU."""
        setup = presentation_filter.compile_display_clamp_setup()
        for mode, height, field in ((1, 240, 0.0), (4, 480, 1.0)):
            with self.subTest(mode=mode, height=height):
                words = [0] * 44
                words[0] = mode
                words[1] = raster.float_bits(float(height))
                words[3] = raster.float_bits(field)
                words[41] = raster.float_bits(64.0)
                words[42] = raster.float_bits(1.0)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                    buffer_words=44, source_size=(64, 1))
                actual = list(struct.iter_unpack("<4f", output))[:7]
                timing = self.render(mode, height, field=field, source_size=(64, 1))
                working = self.render(mode, height, field=field, gate=6, source_size=(64, 1))
                pixel_rate = timing[7][1]
                storage = working[9]
                timing_inputs = timing[3]
                expected = (
                    (1.0, float(mode), timing[8][0], timing[1][2]),
                    (storage[0], storage[1], timing[1][3], timing_inputs[3]),
                    (*timing_inputs[:3], timing[5][2]),
                    (timing[5][3], timing[6][2], pixel_rate * 6.0e-6, pixel_rate * 0.1e-6),
                    timing[4],
                    (*timing[5][:2], *timing[6][:2]),
                    (timing[1][3], float(int(timing[1][2]) % int(timing[1][3])), 0.0, 0.0),
                )
                for index, (observed, expected_record) in enumerate(zip(actual, expected)):
                    with self.subTest(record=index):
                        for value, reference in zip(observed, expected_record):
                            self.assertAlmostEqual(value, reference, places=4)

        words = [0] * 44
        words[0] = 1
        words[1] = raster.float_bits(240.0)
        words[9] = raster.float_bits(1014.0)
        words[41] = raster.float_bits(64.0)
        words[42] = raster.float_bits(1.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
            buffer_words=44, source_size=(64, 1))
        self.assertEqual(output[:112], bytes(112))

    def test_display_rgb_clamp_setup_transports_native_pixel_state(self):
        """Check RGB clamp native geometry, raster state and eight-clock guard on Vulkan."""
        setup = presentation_filter.compile_display_rgb_vga_clamp_setup()
        for mode, height, field in ((1, 240, 0.0), (4, 480, 1.0)):
            with self.subTest(mode=mode, height=height):
                words = [0] * 44
                words[0] = mode
                words[1] = raster.float_bits(float(height))
                words[3] = raster.float_bits(field)
                words[41] = raster.float_bits(64.0)
                words[42] = raster.float_bits(1.0)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                    buffer_words=44, source_size=(64, 1))
                actual = list(struct.iter_unpack("<4f", output))[:7]
                timing = self.render(mode, height, field=field, source_size=(64, 1))
                pixel_rate = timing[7][1]
                expected = (
                    (1.0, float(mode), timing[0][1], timing[0][1]),
                    (timing[2][1], timing[2][0], timing[1][3], timing[3][3]),
                    (*timing[3][:3], timing[5][2]),
                    (timing[5][3], timing[6][2], pixel_rate * 6.0e-6, 8.0),
                    timing[4],
                    (*timing[5][:2], *timing[6][:2]),
                    (timing[1][3], float(int(timing[1][2]) % int(timing[1][3])), 0.0, 0.0),
                )
                for record, (observed, reference) in enumerate(zip(actual, expected)):
                    with self.subTest(record=record):
                        for value, expected_value in zip(observed, reference):
                            self.assertAlmostEqual(value, expected_value, places=4)

        words = [0] * 44
        words[0] = 1
        words[1] = raster.float_bits(240.0)
        words[9] = raster.float_bits(1014.0)
        words[41] = raster.float_bits(64.0)
        words[42] = raster.float_bits(1.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
            buffer_words=44, source_size=(64, 1))
        self.assertEqual(output[:112], bytes(112))

    def test_display_rgb_vga_filter_setup_uses_native_pixel_geometry(self):
        """The VGA RGB filter setup uses native width/rate, not SD working geometry."""
        setup = presentation_filter.compile_display_rgb_vga_filter_setup()
        for mode, height, field in ((1, 240, 0.0), (4, 480, 1.0)):
            with self.subTest(mode=mode, height=height):
                words = [0] * 44
                words[0] = mode
                words[1] = raster.float_bits(float(height))
                words[3] = raster.float_bits(field)
                words[17] = raster.float_bits(1.5)
                words[41] = raster.float_bits(64.0)
                words[42] = raster.float_bits(1.0)
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                    buffer_words=44, source_size=(64, 1))
                records = list(struct.iter_unpack("<4f", output))[:3]
                timing = self.render(mode, height, field=field, source_size=(64, 1))
                native_pixel_rate = timing[7][1]
                expected_delta = 1.5e6 / native_pixel_rate
                self.assertEqual(records[0][0], 2.0)
                self.assertAlmostEqual(records[1][0], 6.5e6 / native_pixel_rate, places=5)
                self.assertAlmostEqual(records[2][0], expected_delta, places=5)

    def test_display_rgb_clamp_setup_consumer_checks_actual_allocations(self):
        """The RGB clamp setup reader validates source and output image allocations on GPU."""
        writer = vulkan_compute.compile_shader(
            Path("integration") / "display-clamp-setup-payload-writer.frag", [])
        reader = vulkan_compute.compile_shader(
            Path("integration") / "display-clamp-state-reader.frag",
            [vulkan_compute.generate_timing_include(),
             vulkan_compute.ROOT / "shaders" / "include"])
        results = ((1024, 349, 1024, 349, 1.0),
                   (1023, 349, 1024, 349, 0.0),
                   (1024, 349, 1024, 348, 0.0))
        for source_width, source_height, output_width, output_height, expected_fit in results:
            with self.subTest(source=(source_width, source_height),
                              output=(output_width, output_height)):
                words = [0] * 48
                payload = (
                    1.0, 1.0, 1364.0, 1364.0,
                    357368.0, 1024.0, 4.0, 0.0,
                    0.0, 18.0, 240.0, 100.0,
                    3.0, 1364.0, 128.86362, 8.0,
                    0.0, 0.0, 0.0, 0.0,
                    0.0, 0.0, 0.0, 0.0,
                    4.0, 0.0, 0.0, 0.0,
                )
                for index, value in enumerate(payload):
                    words[index] = raster.float_bits(value)
                words[44] = raster.float_bits(float(source_width))
                words[45] = raster.float_bits(float(source_height))
                words[46] = raster.float_bits(float(output_width))
                words[47] = raster.float_bits(float(output_height))
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], writer, reader, struct.pack("<48I", *words),
                    buffer_words=48, source_size=(64, 1))
                actual = struct.unpack_from("<4f", output)
                self.assertEqual(actual[:2], (expected_fit, expected_fit))
                self.assertEqual(actual[2], 1364.0)
                self.assertGreater(actual[3], 0.0)

    def test_system_setup_variants_fetch_only_available_precomputations(self):
        """Check GPU accessors for combined, SD-only and VGA-only setup payloads."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(
            Path("integration") / "setup-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        for version, flags in (
                (3, (1.0, 0.0, 1.0, 1.25)),
                (4, (1.0, 0.0, 0.0, 1.25)),
                (5, (0.0, 1.0, 0.0, 1.25))):
            with self.subTest(version=version):
                values = [float(index) + 0.25 for index in range(44)]
                values[0] = float(version)
                values[1] = 1.25
                values[41:43] = (3.0, 1.0)
                words = list(struct.unpack("<44I", struct.pack("<44f", *values)))
                words[43] = 1
                output, _ = vulkan_compute.execute_fragments(
                    self.shaders[0], writer, reader, struct.pack("<44I", *words),
                    buffer_words=44, source_size=(3, 1))
                texels = list(struct.iter_unpack("<4f", output))
                self.assertEqual(texels[0], (1.0, 0.0, 0.0, 0.0))
                self.assertEqual(texels[1], tuple(values[4:8]))
                self.assertEqual(texels[2][0], values[8] if version == 3 else 0.0)
                self.assertEqual(texels[3], tuple(values[4:8]))
                self.assertEqual(texels[4], flags)

    def test_system_component_setup_precomputes_filter_design(self):
        """Verify the selected-rate kernel design is produced and fetched on GPU."""
        setup = presentation_filter.compile_system_setup(
            "send-system-component-setup.slang")
        designs = []
        for rate in (32.0e6, 40.0e6):
            words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[18] = raster.float_bits(rate)
            words[41:43] = [raster.float_bits(64.0), raster.float_bits(1.0)]
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                buffer_words=44, source_size=(64, 1))
            texels = list(struct.iter_unpack("<4f", output))
            self.assertEqual(texels[0][:2], (1.0, 1.0))
            self.assertTrue(all(math.isfinite(value) for value in texels[1]))
            self.assertTrue(all(value > 0.0 for value in texels[1][:3]), texels[:3])
            self.assertGreaterEqual(texels[1][3], 1.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[2]))
            designs.append(texels[1])
        self.assertNotEqual(designs[0], designs[1])

    def test_system_yc_filter_setup_precomputes_filter_designs(self):
        """Verify both system YC filter designs are transported on GPU."""
        setup = presentation_filter.compile_system_yc_filter_setup()
        designs = []
        for rate in (32.0e6, 40.0e6):
            words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[18] = raster.float_bits(rate)
            words[41:43] = [raster.float_bits(64.0), raster.float_bits(1.0)]
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words),
                buffer_words=44, source_size=(64, 1))
            texels = list(struct.iter_unpack("<4f", output))
            self.assertEqual(texels[0][:2], (1.0, 1.0))
            self.assertTrue(all(math.isfinite(value) for value in texels[1]))
            self.assertGreaterEqual(texels[1][1], 1.0)
            self.assertGreater(texels[1][2], 0.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[2]))
            self.assertGreater(texels[2][1], 0.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[3]))
            self.assertGreaterEqual(texels[3][0], 1.0)
            designs.append(texels[1:4])
        self.assertNotEqual(designs[0], designs[1])

    def test_bandlimit_setup_producers_compute_in_their_respective_domains(self):
        """Verify SD and VGA designs on GPU with deliberately different rates."""
        sd_setup = presentation_filter.compile_system_setup(
            "send-system-bandlimit-setup.slang")
        vga_setup = presentation_filter.compile_system_setup(
            "send-system-bandlimit-vga-setup.slang")
        timing_reader = vulkan_compute.compile_shader(
            Path("integration") / "timing-record-fetch-reader.frag",
            [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"])

        def run(setup_shader, working_rate):
            """Compare the selected setup against the transported timing values."""
            words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[5] = 1
            words[6:9] = [raster.float_bits(0.0), raster.float_bits(16.0e6),
                          raster.float_bits(4.0e6)]
            words[18] = raster.float_bits(working_rate)
            words[41:43] = [raster.float_bits(64.0), raster.float_bits(1.0)]
            data = struct.pack("<44I", *words)
            timing_output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], timing_reader, data,
                buffer_words=44, source_size=(64, 1))
            timing_texels = list(struct.iter_unpack("<4f", timing_output))
            self.assertEqual(timing_texels[6][1], 16.0e6)
            self.assertEqual(timing_texels[7][2], working_rate)
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup_shader, data,
                buffer_words=44, source_size=(64, 1))
            return list(struct.iter_unpack("<4f", output))

        sd_low_rate = run(sd_setup, 8.0e6)
        sd_native_rate = run(sd_setup, 16.0e6)
        vga_native_rate = run(vga_setup, 8.0e6)
        self.assertEqual(sd_low_rate[0][0], 4.0)
        self.assertEqual(vga_native_rate[0][0], 5.0)
        self.assertNotEqual(sd_low_rate[1], vga_native_rate[1])
        self.assertEqual(sd_native_rate[1], vga_native_rate[1])
        self.assertEqual(sd_low_rate[2], (0.0, 0.0, 0.0, 0.0))
        self.assertEqual(vga_native_rate[2], (0.0, 0.0, 0.0, 0.0))

    def test_frameh_record_fetch_contracts(self):
        """Check public FrameH record fetches against a known texture."""
        include = [vulkan_compute.generate_timing_include(), vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(Path("integration") / "timing-record-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        values = [float(index) + 0.25 for index in range(44)]
        values[0] = 1016.0
        values[20:22] = (0.0, 11.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], writer, reader, struct.pack("<44f", *values),
            buffer_words=44, source_size=(11, 1))
        texels = list(struct.iter_unpack("<4f", output))
        expected = (
            values[0:4], values[4:8], values[8:12], values[12:16],
            values[16:20], values[20:24], values[28:32], values[36:40],
        )
        for record, expected_texel in enumerate(expected):
            self.assertEqual(texels[record], tuple(expected_texel))

    def test_system_setup_validates_timing_and_transport(self):
        """Exercise each setup producer with valid and invalid Timing."""
        setup_shaders = (
            (presentation_filter.compile_system_setup(), 3.0, True),
            (presentation_filter.compile_system_setup("send-system-bandlimit-setup.slang"), 4.0, False),
            (presentation_filter.compile_system_setup("send-system-bandlimit-vga-setup.slang"), 5.0, False),
        )
        words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
        words.extend([0] * (44 - len(words)))
        words[41] = raster.float_bits(64.0)
        words[42] = raster.float_bits(1.0)
        for setup, version, has_noise in setup_shaders:
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
            texels = [values for values in struct.iter_unpack("<4f", output)]
            self.assertEqual(texels[0][0], version)
            self.assertTrue(all(math.isfinite(value) for value in texels[1]))
            self.assertGreaterEqual(texels[1][3], 1.0)
            self.assertEqual(texels[2][0] > 0.0, has_noise)
        words[9] = raster.float_bits(1014.0)
        for setup, _, _ in setup_shaders:
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
            texels = [values for values in struct.iter_unpack("<4f", output)]
            self.assertEqual(texels[0], (0.0, 0.0, 0.0, 0.0))

    def test_display_setup_uses_transported_working_rate(self):
        """Design both YBR filters from the sampled rate and reject old timing."""
        setup = presentation_filter.compile_display_setup()
        outputs = []
        for rate in (29.0e6, 32.0e6):
            words = [23, raster.float_bits(242.0), 0, raster.float_bits(0.0)]
            words.extend([0] * (44 - len(words)))
            words[41] = raster.float_bits(64.0)
            words[42] = raster.float_bits(1.0)
            words[18] = raster.float_bits(rate)
            for index, value in enumerate((5.4, 2.4, 6.4, 4.0), 19):
                words[index] = raster.float_bits(value)
            output, _ = vulkan_compute.execute_fragments(
                self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
            texels = [values for values in struct.iter_unpack("<4f", output)]
            self.assertEqual(texels[0], (4.0, 0.0, 0.0, 0.0))
            for texel, cutoff in zip(texels[6:8], (5.4, 2.4)):
                self.assertAlmostEqual(texel[0], cutoff * 1.0e6 / rate, delta=1.0e-7)
                self.assertGreaterEqual(texel[1], 1.0)
                self.assertEqual(texel[1] % 2, 1)
                self.assertGreater(texel[3], 0.0)
            outputs.append(texels[6][0])
        self.assertNotEqual(*outputs)
        words[9] = raster.float_bits(1014.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
        self.assertEqual(output[:16], bytes(16))
        words[9] = 0
        words[41] = raster.float_bits(10.0)
        output, _ = vulkan_compute.execute_fragments(
            self.shaders[0], self.shaders[1], setup, struct.pack("<44I", *words))
        self.assertEqual(output[:16], bytes(16))

    def test_phase_endpoints_and_subnormals(self):
        """Compare texture-backed modulation and trace at wrap and underflow edges."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        phases = (0, 0x80000000, 0x3f800000, 1, 0x007fffff, 0x00800000)
        result = {bits: self.render(injected=(bits, fs, fsc), index=0) for bits in phases}
        baseline = result[0][9]
        for bits in phases:
            with self.subTest(bits=hex(bits)):
                for actual, expected in zip(result[bits][9][:3], baseline[:3]):
                    self.assertAlmostEqual(actual, expected, places=6)
                actual_phase = result[bits][7][0]
                self.assertLessEqual(min(abs(actual_phase), abs(1.0 - actual_phase)) * 360, 1.0)

    def test_phase_near_wrap(self):
        """Compare sampled consumers just below, at and above phase cancellation."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        results = [self.render(injected=(bits, fs, fsc), index=3)
                   for bits in (0x3e7fffff, 0x3e800000, 0x3e800001)]
        for texels in results:
            phase_value = texels[9][2]
            self.assertLessEqual(min(abs(phase_value), abs(1.0 - phase_value)) * 360.0, 1.0)
            self.assertAlmostEqual(texels[9][0], results[1][9][0], places=6)
            self.assertAlmostEqual(texels[9][1], results[1][9][1], places=6)

    def test_texture_demodulation_phase(self):
        """Check production simple demodulation with texture-backed phase endpoints."""
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        zero = self.render(injected=(0, fs, fsc), index=7, gate=2)[2]
        for bits in (0x80000000, 0x3f800000, 1, 0x007fffff, 0x00800000):
            with self.subTest(bits=hex(bits)):
                demodulated = self.render(injected=(bits, fs, fsc), index=7, gate=2)[2]
                for actual, expected in zip(demodulated[:2], zero[:2]):
                    self.assertAlmostEqual(actual, expected, places=6)

    def test_texture_demodulation_pal_line_parity(self):
        """Check PAL alternation using the transported PC Engine raster width."""
        cases, _ = geometry.cases()
        case = next(case for case in cases if case.mode == 23
                    and case.rate == raster.float_bits(32) and case.line == 1
                    and case.frame == 0 and case.field_odd == 0
                    and case.position[1] == 1)
        signal = (0, raster.float_bits(4000.0), raster.float_bits(789.0))
        normal = self.render(mode=case.mode, index=case.sample, injected=signal, gate=2)[2]
        pal = self.render(mode=case.mode, index=case.sample, injected=signal, gate=5)[2]
        self.assertNotEqual(normal[1], 0.0)
        self.assertEqual(pal[0], normal[0])
        self.assertEqual(pal[1], -normal[1])

    def test_texture_phase_discrete_gate(self):
        """Check production Famicom gate decisions around six phase boundaries."""
        f32 = lambda value: raster.float_from_bits(raster.float_bits(value))
        offset = f32(-60.0 / 360.0)
        fs, fsc = raster.float_bits(4000.0), raster.float_bits(1000.0)
        endpoints = [self.render(injected=(bits, fs, fsc), index=0, gate=True)[6][:3]
                     for bits in (0, 0x80000000, 0x3f800000)]
        self.assertEqual(endpoints[0], endpoints[1])
        self.assertEqual(endpoints[0], endpoints[2])
        for degrees in range(0, 360, 30):
            texels = self.render(
                injected=(raster.float_bits(float(degrees)), fs, fsc),
                index=0,
                gate=True,
            )[6]
            gate_index = int(texels[1])
            self.assertGreaterEqual(gate_index, 0)
            self.assertLess(gate_index, 12)
            self.assertEqual(texels[2], float((5 + gate_index) % 12 < 6))

    def test_texture_width_and_descriptor_feed_raster(self):
        """Feed transported width and descriptor directly into candidate raster geometry."""
        cases, _ = geometry.cases()
        selected = [
            next(case for case in cases if case.label == label and case.rate == raster.float_bits(32)
                 and case.line == line and case.frame == frame and case.field_odd == field)
            for label, line, frame, field in (
                ("sfc/ntsc/progressive/odd", 258, 0, 1),
                ("sfc/pal/interlaced/odd", 17, 0, 0), ("psx/ntsc/progressive/even", 2, 0, 0),
                ("pcengine/line263/progressive/even", 1, 0, 0),
            )
        ]
        for case in selected:
            with self.subTest(case=case.label, line=case.line):
                texels = self.render(case.mode, case.height, case.frame, case.field_odd, candidate=True,
                                     gate=3, line=case.line, sample_index=case.sample)
                expected = (*case.bounds, *case.position)
                self.assertEqual(texels[0], expected)
                self.assertEqual(texels[1], expected)
                self.assertEqual(texels[2][0], 1.0)
                consumer = self.render(case.mode, case.height, case.frame, case.field_odd, candidate=True,
                                       line=case.line, sample_index=case.sample, candidate_consumer=True)
                self.assertEqual(consumer[0], expected)
        invalid = self.render(mode=1, candidate_consumer=True, line=999)
        self.assertTrue(all(math.isnan(value) for value in invalid[0]))

    def test_texture_width_and_descriptor_feed_deskew(self):
        """Compare physical deskew using transported production and candidate widths."""
        cases, _ = geometry.cases()
        selected = [
            next(case for case in cases if case.label == label and case.rate == raster.float_bits(32)
                 and case.line == line and case.frame == frame and case.field_odd == field)
            for label, line, frame, field in (
                ("sfc/ntsc/progressive/even", 0, 0, 0),
                ("sfc/ntsc/progressive/odd", 258, 0, 1),
                ("sfc/pal/interlaced/odd", 17, 0, 0), ("psx/ntsc/progressive/even", 2, 0, 0),
            )
        ]
        for case in selected:
            with self.subTest(case=case.label, line=case.line):
                nominal = int(raster.float_from_bits(width.profiles()[case.mode][1]))
                clocks = case.clocks[0]
                adjusted_width = raster.float_from_bits(raster.float_bits(case.width))
                output_width = max(1.0, adjusted_width * 0.5)
                product = float(Fraction.from_float(output_width) * clocks)
                physical = float(Fraction.from_float(product) / nominal)
                stored = math.ceil(physical)
                offset = raster.float_from_bits(raster.float_bits(float(Fraction.from_float(physical) - stored)))
                expected = (offset, float(clocks), float(stored), 1.0)
                reference = self.render(case.mode, case.height, case.frame, case.field_odd,
                                        gate=4, line=case.line)
                self.assertEqual(reference[0], expected)
                for candidate_width in (False, True):
                    actual = self.render(case.mode, case.height, case.frame, case.field_odd,
                                         gate=4, line=case.line, candidate=candidate_width,
                                         candidate_consumer=True)
                    self.assertEqual(actual[0], expected)
        invalid = self.render(mode=1, gate=4, line=999, candidate_consumer=True)
        self.assertTrue(all(math.isnan(value) for value in invalid[0]))

    def test_texture_deskew_subunit_profile_start(self):
        """Transport a 1 kHz profile width yielding a physical start below one."""
        mode, line, clocks, nominal = 5, 1, 3412, 3413
        physical = float(Fraction(clocks, nominal))
        offset = raster.float_from_bits(raster.float_bits(float(Fraction.from_float(physical) - 1)))
        expected = (offset, float(clocks), 1.0, 1.0)
        reference = self.render(mode=mode, gate=4, line=line, working_rate=0.001)
        self.assertEqual(reference[0], expected)
        for candidate_width in (False, True):
            actual = self.render(mode=mode, gate=4, line=line, working_rate=0.001,
                                 candidate=candidate_width, candidate_consumer=True)
            self.assertEqual(actual[0], expected)


if __name__ == "__main__":
    unittest.main()
