"""Check setup and fetch contracts."""

import math
import os
from pathlib import Path
import struct
import unittest

from experiments.harness import pseudo64_raster_experiment as raster
from harness import presentation_filter
from harness import vulkan_compute

from shader_tests.timing_texture.support import _TimingTextureSupport


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanTimingSetupTests(_TimingTextureSupport, unittest.TestCase):
    """Check setup and fetch contracts."""

    @staticmethod
    def kaiser_edge_weight(beta):
        """Evaluate the reciprocal of the modified Bessel series at the window edge."""
        return 1.0 / sum((beta * beta / 4.0) ** k / math.factorial(k) ** 2 for k in range(16))

    def test_setup_fetch_contracts(self):
        """Check each setup accessor and reject invalid dimensions or version."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(Path("integration") / "setup-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(Path("integration") / "presentation-send-producer.frag", [])
        for system, size, version, metadata_records in (
                (1, 3, 2, 3), (0, 512, 6, 8), (2, 64, 2, 3), (3, 128, 2, 4),
                (4, 3, 4, 3), (5, 7, 2, 7)):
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
                    for record in range(1, metadata_records):
                        if system == 4:
                            # Version 4 record 1 is (mask, width, presentation, field);
                            # record 2 is (reference scale, active centre).
                            expected = (
                                (values[1], values[2], values[3], values[6]),
                                (values[4], values[5], values[8], values[9]),
                            )[record - 1]
                        elif system == 5:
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
                        self.assertEqual(texels[3], (0.0, 0.0, 0.0, 0.0))
                    elif system == 5:
                        self.assertEqual(texels[7], tuple(values[24:28]))
                    if system == 0:
                        self.assertEqual(texels[8], (*values[32:35], 0.0))
                        self.assertEqual(texels[9], tuple(values[36:40]))
                        self.assertEqual(texels[10], (1.0, 0.0, 0.0, 0.0))
                    elif system == 2:
                        self.assertEqual(texels[3], (1.25, 0.0, 0.0, 0.0))
                        self.assertEqual(texels[4], (*values[12:15], 0.0))
                        self.assertEqual(texels[5], (*values[16:19], 0.0))
                    elif system == 3:
                        self.assertEqual(texels[4], (1.25, 0.0, 0.0, 0.0))
                        self.assertEqual(texels[5], (*values[16:19], 0.0))
                        self.assertEqual(texels[6], tuple(values[20:24]))

    def test_display_beam_setup_output_height_uses_consumer_image_size(self):
        """Fit presentation height to the beam's actual input allocation."""
        include = [vulkan_compute.ROOT / "shaders" / "include"]
        reader = vulkan_compute.compile_shader(
            Path("integration") / "setup-fetch-reader.frag", include)
        writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        presentation_height = 240.0

        for beam_input_height, expected in ((239.0, 240.0), (480.0, 480.0), (626.0, 480.0),
                                            (959.0, 720.0), (960.0, 960.0), (1080.0, 960.0)):
            with self.subTest(beam_input_height=beam_input_height):
                values = [0.0] * 44
                values[0:4] = (4.0, 0.0, 640.0, presentation_height)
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
                self.assertEqual(actual[0][0], 4.0)
                self.assertAlmostEqual(actual[0][1], 4.0 / 3.0, places=7)
                self.assertEqual(actual[0][2], timing[8][1])
                self.assertEqual(actual[0][3], presentation_height)
                # The send publishes the reference scale, not the pixel aspect: one axis fills.
                self.assertAlmostEqual(min(actual[1][:2]), 1.0, places=6)
                self.assertEqual(actual[1][2], original_height)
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
                self.assertAlmostEqual(actual[0][2], expected_width, places=3)
                interlaced = timing[1][0]
                original_height = timing[2][2] * 0.5 if interlaced > 0.5 else timing[0][2]
                presentation_height = timing[2][2] if interlaced > 0.5 else original_height
                self.assertEqual(actual[0][3], presentation_height)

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
                    (2.0, float(mode), timing[8][0], timing[1][2]),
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
                    (2.0, float(mode), timing[0][1], timing[0][1]),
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
                records = list(struct.iter_unpack("<4f", output))
                timing = self.render(mode, height, field=field, source_size=(64, 1))
                native_pixel_rate = timing[7][1]
                expected_delta = 1.5e6 / native_pixel_rate
                self.assertEqual(records[0][0], 4.0)
                self.assertAlmostEqual(records[1][0], 6.5e6 / native_pixel_rate, places=5)
                self.assertAlmostEqual(records[2][0], expected_delta, places=5)
                # These synthetic native rates select a single centered tap.
                self.assertEqual(records[1][1], 1.0)
                self.assertEqual(records[3], (1.0, 0.0, 0.0, 0.0))
                self.assertEqual(records[4], (0.0, 0.0, 0.0, 0.0))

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
                    2.0, 1.0, 1364.0, 1364.0,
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
                # A read that fits returns (1, mode, width, data length); a read that
                # does not fit fails at the boundary and returns zeros.
                if expected_fit:
                    self.assertEqual(actual, (1.0, 1.0, 1364.0, 357368.0))
                else:
                    self.assertEqual(actual, (0.0, 0.0, 0.0, 0.0))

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
            self.assertEqual(texels[0][:2], (2.0, 1.0))
            self.assertTrue(all(math.isfinite(value) for value in texels[1]))
            self.assertTrue(all(value > 0.0 for value in texels[1][:3]), texels[:3])
            self.assertGreaterEqual(texels[1][3], 1.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[2]))
            self.assertTrue(all(value > 0.0 for value in texels[3][:3]))
            self.assertAlmostEqual(texels[4][0], (1.0 - texels[1][0])
                                   * texels[1][0] ** (texels[1][3] - 1.0), delta=1.0e-7)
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
            self.assertEqual(texels[0][:2], (2.0, 1.0))
            self.assertTrue(all(math.isfinite(value) for value in texels[1]))
            self.assertGreaterEqual(texels[1][1], 1.0)
            self.assertGreater(texels[1][2], 0.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[2]))
            self.assertGreater(texels[2][1], 0.0)
            self.assertTrue(all(math.isfinite(value) for value in texels[3]))
            self.assertGreaterEqual(texels[3][0], 1.0)
            self.assertAlmostEqual(texels[5][0], 1.0, delta=1.0e-7)
            self.assertAlmostEqual(texels[6][0], texels[1][0], delta=1.0e-7)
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
            self.assertEqual(texels[0], (6.0, 0.0, 0.0, 0.0))
            for texel, cutoff in zip(texels[6:8], (5.4, 2.4)):
                self.assertAlmostEqual(texel[0], cutoff * 1.0e6 / rate, delta=1.0e-7)
                self.assertGreaterEqual(texel[1], 1.0)
                self.assertEqual(texel[1] % 2, 1)
                self.assertGreater(texel[3], 0.0)
            t = -(texels[2][3] - 1.0) / 2.0
            dc_weight = math.exp(-t * t / (2.0 * texels[1][0] ** 2))
            self.assertAlmostEqual(texels[9][2], dc_weight, delta=1.0e-7)
            self.assertAlmostEqual(texels[9][0], dc_weight * math.cos(texels[2][0] * t),
                                   delta=1.0e-7)
            self.assertGreaterEqual(texels[8][0], texels[9][2])
            for weight, design in zip(texels[10][:2], texels[6:8]):
                self.assertGreater(design[1], 1.0)
                self.assertAlmostEqual(weight, self.kaiser_edge_weight(design[2]), places=6)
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


if __name__ == "__main__":
    unittest.main()
