"""Vulkan unit tests for public contract-fetch functions and their payloads."""

import os
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from harness import vulkan_compute


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanContractFetchApiTests(unittest.TestCase):
    """Execute pure cfetch helpers on the selected Vulkan device."""

    def run_cases(self, cases):
        """Pack, execute and unpack one complete 55-word result record per case."""
        words = []
        for case in cases:
            size, version, layout, count, header, geometry, storage, placement, pattern = case
            words.extend((
                struct.unpack("<I", struct.pack("<f", size[0]))[0],
                struct.unpack("<I", struct.pack("<f", size[1]))[0],
                struct.unpack("<I", struct.pack("<f", version))[0],
                *(struct.unpack("<I", struct.pack("<f", value))[0] for value in layout),
                count & 0xFFFFFFFF,
            ))
            for record in (header, geometry, storage, placement, pattern):
                words.extend(
                    struct.unpack("<I", struct.pack("<f", value))[0]
                    for value in record
                )
            words.extend([0] * 27)

        shader = vulkan_compute.compile_shader(
            Path("unit") / "cfetch-timing-pure.comp",
            [ROOT / "shaders" / "include"],
        )
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        return [output[index * 55:index * 55 + 55] for index in range(len(cases))]

    def test_timing_valid_boundaries(self):
        """Check 1015/1016 dimensions, counts, offsets and malformed values."""
        layout_1016 = (0.0, 11.0, 0.0, 0.0)
        cases = [
            ((11.0, 1.0), 1015.0, (0.0, 1.0, 0.0, 0.0), 0, (1015.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((11.0, 1.0), 1016.0, (0.0, 11.0, 256.0, 0.0), 0, (1016.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((12.0, 1.0), 1016.0, (1.0, 11.0, 256.0, 0.0), 1, (1016.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((11.0, 1.0), 1016.0, (1.5, 11.0, 256.0, 0.0), 1, (1016.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((11.0, 1.0), 1016.0, (1.0, 10.0, 256.0, 0.0), 1, (1016.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((10.5, 1.0), 1015.0, layout_1016, 0, (1015.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((12.0, 2.0), 1016.0, (1.0, 11.0, 256.0, 0.0), 1, (1016.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
            ((12.0, 1.0), 1017.0, (1.0, 11.0, 256.0, 0.0), 1, (1017.0, 23, 282.0, 242.0),
             (1.0, 0.0, 282.0, 1.0), (512.0, 682.0, 1.0, 242.0),
             (16.0, 20.0, 220.0, 1.0), (282.0, 242.0, 282.0, 242.0)),
        ]
        valid_1016 = cases[1]
        cases.extend(
            ((12.0, 1.0), 1016.0, (count, offset, 0.0, 0.0), *valid_1016[3:])
            for count, offset in ((-1, 11), (float("nan"), 11), (float("inf"), 11),
                                  (2, 11), (0, 10))
        )
        cases.extend(
            (size, version, layout_1016, *valid_1016[3:])
            for size, version in (((12, 1), 1015), ((10, 1), 1016),
                                  ((11, 2), 1015), ((11, 1), 1014), ((11, 1), 1013))
        )
        results = self.run_cases(cases)
        expected_valid = (1, 1, 1) + (0,) * (len(cases) - 3)
        for index, actual in enumerate(results):
            with self.subTest(index=index):
                self.assertEqual(actual[28], expected_valid[index])

    def test_exception_offsets_and_famicom_capacity(self):
        """Check 1015/1016 offsets and optional Famicom record capacity."""
        base = ((11.0, 1.0), 1015.0, (0.0, 1.0, 256.0, 224.0), 0,
                (1015.0, 23, 282.0, 242.0), (1.0, 0.0, 282.0, 1.0),
                (512.0, 682.0, 1.0, 242.0), (16.0, 20.0, 220.0, 1.0),
                (282.0, 242.0, 282.0, 242.0))
        cases = []
        cases.append(base)
        cases.append(((14.0, 1.0), 1016.0, (2.0, 11.0, 256.0, 224.0), 2,
                      *base[4:]))
        cases.append(((13.0, 1.0), 1016.0, (1.0, 11.0, 256.0, 224.0), 1,
                      *base[4:]))
        cases.append(((11.0, 1.0), 1016.0, (1.0, 11.0, 256.0, 224.0), 1,
                      *base[4:]))
        cases.append(((12.0, 2.0), 1016.0, (1.0, 11.0, 256.0, 224.0), 1,
                      *base[4:]))
        cases.append((tuple(base[0]), 1017.0, base[2], 0, *base[4:]))
        cases.append(((12.0, 1.0), 1016.0, base[2], 0, *base[4:]))
        cases.append(((12.0, 1.0), 1016.0, base[2], -1, *base[4:]))
        results = self.run_cases(cases)
        expected_offsets = (8, 13, 13, 13, 13, 1, 13, 13)
        expected_famicom = (0, 1, 1, 0, 0, 0, 1, 0)
        for index, actual in enumerate(results):
            with self.subTest(index=index):
                self.assertEqual(actual[29], expected_offsets[index])
                self.assertEqual(actual[30], expected_famicom[index])

    def test_frameh_state_composition(self):
        """Check all FrameH fields for 1015, 1016 and invalid versions."""
        common = (
            (1.0, 0.0, 1365.0, 2.0),
            (512.0, 682.0, 1.0, 484.0),
            (16.0, 20.0, 220.0, 0.0),
            (1364.0, 1366.0, 1365.0, 242.0),
        )
        cases = [
            ((11.0, 1.0), 1015.0, (259.0, -4.0, 256.0, 224.0), 0,
             (1015.0, 23, 282.5, 242.0), *common),
            ((12.0, 1.0), 1016.0, (2.0, 11.0, 256.0, 224.0), 2,
             (1016.0, 23, 282.5, 242.0), *common),
            ((12.0, 1.0), 1017.0, (2.0, 11.0, 256.0, 224.0), 2,
             (1017.0, 23, 282.5, 242.0), *common),
        ]
        results = self.run_cases(cases)
        expected_fields = (
            282.5, 242.0, 1.0, 0.0, 1365.0, 2.0, 512.0, 682.0, 1.0, 484.0,
            16.0, 20.0, 220.0, 0.0, 1364.0, 1366.0, 1365.0, 242.0,
        )
        for index, (actual, exceptions) in enumerate(
            zip(results, ((261, 0xFFFFFFFE), (2, 4), (0, 2)), strict=True)
        ):
            with self.subTest(case=index):
                self.assertEqual(actual[31], 23)
                self.assertEqual(struct.unpack("<18f", struct.pack("<18I", *actual[32:50])),
                                 expected_fields)
                self.assertEqual(actual[50:52], exceptions)


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanContractFetchTextureTests(unittest.TestCase):
    """Run each accessor in a fragment and compare its result to a fixture."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared vertex shader and payload writer once."""
        cls.vertex = vulkan_compute.compile_shader(Path("integration/timing-texture.vert"), [])
        cls.writer = vulkan_compute.compile_shader(Path("unit/cfetch-payload-writer.frag"), [])

    def assert_reads(self, contract, width, records, checks):
        """Render one result pixel per (GLSL expression, expected components)."""
        cases = []
        for index, (expression, expected) in enumerate(checks):
            arguments = ", ".join([expression] + ["0.0"] * (4 - len(expected)))
            cases.append(f"    case {index}: result = vec4({arguments}); break;")
        switch_cases = "\n".join(cases)
        source = f"""#version 450
#extension GL_GOOGLE_include_directive : require
#include "cfetch-{contract}.inc"

layout(set = 0, binding = 1) uniform sampler2D payload;
layout(location = 0) out vec4 result;

void main()
{{
    vec2 size = vec2(textureSize(payload, 0));
    switch (int(gl_FragCoord.y) * 11 + int(gl_FragCoord.x)) {{
{switch_cases}
    default: result = vec4(0.0); break;
    }}
}}
"""
        with TemporaryDirectory(prefix="cfetch-reader-", dir=vulkan_compute.CACHE) as directory:
            path = Path(directory) / f"cfetch-{contract}-reader.frag"
            path.write_text(source, encoding="utf-8")
            reader = vulkan_compute.compile_shader(path, [ROOT / "shaders" / "include"])

        rows = (len(checks) + 10) // 11
        buffer_words = 4 * max(width, rows * 11)
        data = bytearray(4 * buffer_words)
        for index, record in records.items():
            struct.pack_into("<4f", data, 16 * index, *record)
        raw, device = vulkan_compute.execute_fragments(
            self.vertex, self.writer, reader, data, rows=rows, buffer_words=buffer_words,
            source_size=(width, 1),
        )
        for index, (expression, expected) in enumerate(checks):
            with self.subTest(api=expression):
                padded = expected + (0.0,) * (4 - len(expected))
                self.assertEqual(struct.unpack_from("<4f", raw, 16 * index),
                                 padded, device)

    def size_checks(self, validator, valid, variant=""):
        """Check the caller-supplied size independently of version acceptance."""
        return [
            (f"{validator}(payload, {size}{variant})", (expected,))
            for size, expected in (
                ("size", valid), ("size - vec2(1, 0)", 0),
                ("size + vec2(1, 0)", 0), ("size + vec2(0, 1)", 0),
            )
        ]

    def assert_setup_reads(self, contract, width, validator, records, checks):
        """Check setup accessors with valid records and reject an empty payload."""
        self.assert_reads(contract, width, records, self.size_checks(validator, 1) + checks)
        self.assert_reads(contract, width, {},
                          [(f"{validator}(payload, size)", (0,))])

    def test_timing_fixed_records(self):
        """Read the fixed timing header and frame, raster, and signal records."""
        records = {
            0: (1016, 23, 1365.25, 242),
            1: (1, 0, 1365, 4),
            2: (2048, 165902, 1, 484),
            3: (132, 18, 224, 1),
            4: (1364, 1366, 1365, 242),
            5: (0, 11, 92, 3),
            6: (0, 0, 124, 19),
            7: (0.375, 21477272, 3579545, 0),
            8: (2034.75, 1017.375, 16000000, 0),
            9: (492409, 4096, 32000000, 15734.25),
            10: (59.9375, 179.8125, 1, 1),
        }
        self.assert_reads("timing", 11, records, [
            ("cfetch_timing_version(payload)", (1016,)),
            ("cfetch_timing_header(payload)", records[0]),
            ("cfetch_timing_frame_geometry(payload)", records[1]),
            ("cfetch_timing_frame_storage(payload)", records[2]),
            ("cfetch_timing_active_placement(payload)", records[3]),
            ("cfetch_timing_raster_pattern(payload)", records[4]),
            ("cfetch_timing_exception_layout(payload)", records[5]),
            ("cfetch_timing_sync_dimensions(payload)", (92, 3)),
            ("cfetch_timing_clamp_porch_end(payload)", (124,)),
            ("cfetch_timing_beam_active_top(payload)", (19,)),
            ("cfetch_timing_yc_signal(payload)", records[7]),
            ("cfetch_timing_sample_geometry(payload)", records[8]),
            ("cfetch_timing_working_width(payload)", (2034.75,)),
            ("cfetch_timing_output_width(payload)", (1017.375,)),
            ("cfetch_timing_output_sample_rate(payload)", (16000000,)),
            ("cfetch_timing_working_geometry(payload)", records[9]),
            ("cfetch_timing_horizontal_frequency(payload)", (15734.25,)),
            ("cfetch_timing_field_rates(payload)", records[10]),
        ])

    def test_timing_exception_records(self):
        """Read exception records across legacy and current timing layouts."""
        for version, count in ((1015, 0), (1015, 1), (1016, 0), (1016, 2)):
            with self.subTest(version=version, count=count):
                legacy = version == 1015
                offset = 6 if legacy else 11
                records = {
                    0: (version, 23, 1365, 262),
                    5: (17, count, 92, 3) if legacy else (count, 11, 92, 3),
                    6: (259, -4, 124, 19),
                }
                if count and not legacy:
                    records.update({11: (18, 4, 0, 0), 12: (251, -2, 0, 0)})
                pairs = [(259, -4)] if legacy else [(18, 4), (251, -2)]
                args = f"payload, {version}.0"
                self.assert_reads("timing", 11 if legacy else 11 + count, records, [
                    (f"cfetch_timing_exception_count({args})", (count,)),
                    (f"cfetch_timing_raster_exception({args})", pairs[0] if count else (0, 0)),
                    *((f"cfetch_timing_exception({args}, {count}, {offset}, {index})", pairs[index])
                      for index in range(count)),
                ])

    def test_timing_famicom_state(self):
        """Read Famicom state after zero, one, or multiple exception records."""
        state = (236250, 11, 89342, 89341)
        for count in (0, 2):
            with self.subTest(count=count):
                records = {0: (1016, 1, 341, 262), 5: (count, 11, 25, 3), 11 + count: state}
                if count:
                    records.update({11: (18, 4, 0, 0), 12: (251, -2, 0, 0)})
                self.assert_reads("timing", 12 + count, records, [
                    (f"cfetch_timing_famicom_state(payload, {count})", state),
                ])

    def test_system_setup_variants(self):
        """Check system setup accessors for each supported setup version."""
        validator_names = [
            "cfetch_system_setup_valid", "cfetch_system_setup_sd_bandlimit_valid",
            "cfetch_system_setup_vga_bandlimit_valid", "cfetch_system_setup_noise_valid",
        ]
        for version, expected in (
            (2, (1, 1, 0, 1)), (3, (1, 1, 0, 1)), (4, (1, 1, 0, 0)),
            (5, (1, 0, 1, 0)), (6, (0, 0, 0, 0)),
        ):
            with self.subTest(version=version):
                filter_type = 0 if version == 2 else 1
                records = {0: (version, filter_type, 0, 0), 1: (2.25, 0.375, 0.875, 11)}
                checks = [
                    check
                    for name, valid in zip(validator_names, expected, strict=True)
                    for check in self.size_checks(name, valid)
                ]
                valid, sd, vga, noise = expected
                if valid:
                    checks.append(("cfetch_system_setup_filter_type(payload)", (filter_type,)))
                if sd:
                    checks.append(("cfetch_system_setup_bandlimit(payload)", records[1]))
                if vga:
                    checks.append(("cfetch_system_setup_bandlimit_vga(payload)", records[1]))
                if noise:
                    records[2] = (-1 if version == 2 else 9, 0, 0, 0)
                    checks.append(("cfetch_system_setup_noise_max_lod(payload)", records[2][:1]))
                self.assert_reads("system-setup", 3, records, checks)

    def test_system_component_setup(self):
        """Read the component filter design, coefficients, and taps."""
        records = {
            0: (2, 1, 0, 0), 1: (0.375, 0.125, 0.25, 4), 2: (1.5, 2.5, -3.5, 0),
            3: (0.5, 0.625, 0.875, 0), 4: (-0.125, 0.25, 0.375, 0), 7: (0.75, -0.25, 0.5, 0),
        }
        self.assert_setup_reads("system-component-setup", 64,
                                "cfetch_system_component_setup_valid", records, [
            ("cfetch_system_component_filter_type(payload)", (1,)),
            ("cfetch_system_component_filter_design(payload)", records[1]),
            ("cfetch_system_component_filter_gain(payload)", records[2][:3]),
            ("cfetch_system_component_filter_normalization(payload)", records[3][:3]),
            ("cfetch_system_component_filter_tap(payload, 0)", records[4][:3]),
            ("cfetch_system_component_filter_tap(payload, 3)", records[7][:3]),
        ])

    def test_system_yc_filter_setup(self):
        """Read the YC filter design, timing, normalization, and taps."""
        records = {
            0: (2, 1, 0, 0), 1: (0.375, 5, 0.875, 2), 2: (0.125, 0.75, 0.25, 0.1875),
            3: (7, 3, 0.0625, 9), 4: (3.5, -0.5, 1.25, 0),
            5: (0.125, 0.25, -0.375, 0.5), 9: (0.75, -0.25, 0.875, 0.0625),
        }
        self.assert_setup_reads("system-yc-filter-setup", 128,
                                "cfetch_system_yc_filter_setup_valid", records, [
            ("cfetch_system_yc_filter_type(payload)", (1,)),
            ("cfetch_system_yc_luma_filter_design(payload)", records[1]),
            ("cfetch_system_yc_chroma_filter_design(payload)", records[2]),
            ("cfetch_system_yc_chroma_filter_timing(payload)", records[3]),
            ("cfetch_system_yc_trap_normalization(payload)", records[4][:3]),
            ("cfetch_system_yc_filter_tap(payload, 0)", records[5]),
            ("cfetch_system_yc_filter_tap(payload, 4)", records[9]),
        ])

    def test_system_rf_transmit_setup(self):
        """Read RF transmit setup fields and verify invalid payload handling."""
        records = {
            0: (1, 9, 0, 0), 1: (54, 0.25, 0.875, 2),
            2: (-0.03125, 0.0625, -0.125, 0.75), 3: (0.5, -0.25, 0.125, -0.03125),
        }
        self.assert_reads("system-rf-transmit-setup", 4, records, [
            ("cfetch_system_rf_transmit_header(payload, size)", (1, 9)),
            ("cfetch_system_rf_transmit_header(payload, size - vec2(1, 0))", (0, 0)),
            ("cfetch_system_rf_transmit_header(payload, size + vec2(0, 1))", (0, 0)),
            ("cfetch_system_rf_transmit_design(payload)", records[1]),
            ("cfetch_system_rf_transmit_weights_low(payload)", records[2]),
            ("cfetch_system_rf_transmit_weights_high(payload)", records[3]),
        ])
        self.assert_reads("system-rf-transmit-setup", 4, {}, [
            ("cfetch_system_rf_transmit_header(payload, size)", (0, 0)),
        ])

    def test_display_setup_yc(self):
        """Read YC display setup filters, decoder data, and filter taps."""
        records = {
            0: (6, 0, 0, 0), 1: (1.5, 3, 0.75, 5), 2: (0.125, -0.25, 0.375, 1),
            3: (1.25, 2.5, 3.75, 4.5), 4: (0.5, 1.5, 2, 3),
            5: (0.0625, 1, 0, 2), 6: (0.375, 7, 5.75, 0.875), 7: (0.125, 9, 3.5, 0.75),
            8: (5.5, -0.125, 2.25, 0), 9: (0.125, -0.25, 0.375, 0), 13: (-0.5, 0.625, 0.75, 0),
            256: (0.125, 0.25, 0, 0), 262: (0.5, 0.75, 0, 0),
            511: (1, 0.875, 0, 0), 509: (-0.125, 0.6875, 0, 0),
        }
        self.assert_setup_reads("display-setup-yc", 512,
                                "cfetch_display_setup_yc_valid", records, [
            ("cfetch_display_setup_yc_cv_filter(payload)", records[1]),
            ("cfetch_display_setup_yc_cv_receiver(payload)", records[2]),
            ("cfetch_display_setup_yc_sharpen_filters(payload)", records[3]),
            ("cfetch_display_setup_yc_sharpen_params(payload)", records[4]),
            ("cfetch_display_setup_yc_decoder(payload)", records[5]),
            ("cfetch_display_setup_yc_y_filter(payload)", records[6]),
            ("cfetch_display_setup_yc_c_filter(payload)", records[7]),
            ("cfetch_display_setup_yc_cv_notch_normalization(payload)", records[8][:3]),
            ("cfetch_display_setup_yc_cv_tap(payload, 0)", records[9]),
            ("cfetch_display_setup_yc_cv_tap(payload, 4)", records[13]),
            ("cfetch_display_setup_yc_ybr_tap(payload, 0)", records[256][:2]),
            ("cfetch_display_setup_yc_ybr_tap(payload, 6)", records[262][:2]),
            ("cfetch_display_setup_yc_sharpen_tap(payload, 0)", records[511][:2]),
            ("cfetch_display_setup_yc_sharpen_tap(payload, 2)", records[509][:2]),
        ])

    def test_display_beam_setup(self):
        """Read beam setup records and clamp output height to supported sizes."""
        records = {0: (2, 1.25, 320, 240), 1: (525, 1, 1017.375, 480), 2: (0.125, -0.25, 0, 0)}
        self.assert_setup_reads("display-beam-setup", 3,
                                "cfetch_display_beam_setup_valid", records, [
            ("cfetch_display_beam_setup_frame(payload)", records[0]),
            ("cfetch_display_beam_setup_output(payload)", records[1]),
            ("cfetch_display_beam_setup_active_center(payload)", records[2][:2]),
            ("cfetch_display_beam_setup_output_height(payload, 240.0)", (480,)),
            ("cfetch_display_beam_setup_output_height(payload, 959.0)", (480,)),
            ("cfetch_display_beam_setup_output_height(payload, 960.0)", (960,)),
            ("cfetch_display_beam_setup_output_height(payload, 1080.0)", (960,)),
        ])

    def test_display_clamp_setup(self):
        """Read clamp setup records for frame, dimensions, raster, and phase."""
        records = {
            0: (1, 23, 2034.75, 1365), 1: (492409, 4096, 4, 1), 2: (132, 18, 224, 92),
            3: (124, 146, 9, 0.375), 4: (1364, 1366, 1365, 242),
            5: (259, -4, 1, 11), 6: (0.125, 0.25, 0.5, 0.875),
        }
        self.assert_setup_reads("display-clamp-setup", 7,
                                "cfetch_display_clamp_setup_valid", records, [
            ("cfetch_display_clamp_setup_frame(payload)", records[0]),
            ("cfetch_display_clamp_setup_dimensions(payload)", records[1]),
            ("cfetch_display_clamp_setup_active(payload)", records[2]),
            ("cfetch_display_clamp_setup_limits(payload)", records[3]),
            ("cfetch_display_clamp_setup_pattern(payload)", records[4]),
            ("cfetch_display_clamp_setup_raster(payload)", records[5]),
            ("cfetch_display_clamp_setup_legacy_phase(payload)", records[6]),
        ])

    def test_display_rgb_filter_setup(self):
        """Check RGB filter setup accessors across supported versions."""
        validator = "cfetch_display_rgb_filter_setup_valid"
        for version in (3, 4, 5):
            with self.subTest(version=version):
                records = {
                    0: (version, 0, 0, 0), 1: (0.125, 19, 5.75, 0.875),
                    2: (1.375, 0, 0, 0), 3: (0.625, 0, 0, 0), 21: (0.75, 0, 0, 0),
                }
                checks = self.size_checks(validator, int(version == 3), ", false")
                checks += self.size_checks(validator, int(version == 4), ", true")
                if version in (3, 4):
                    checks += [
                        ("cfetch_display_rgb_filter_setup_design(payload)", records[1]),
                        ("cfetch_display_rgb_filter_setup_delta(payload)", (1.375,)),
                        ("cfetch_display_rgb_filter_setup_tap(payload, 0)", (0.625,)),
                        ("cfetch_display_rgb_filter_setup_tap(payload, 18)", (0.75,)),
                    ]
                self.assert_reads("display-rgb-filter-setup", 256, records, checks)
