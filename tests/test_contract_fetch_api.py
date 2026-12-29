"""Unit tests for pure public contract-fetch API functions."""

import os
import struct
import unittest
from pathlib import Path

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
                count,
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
        results = self.run_cases(cases)
        expected_valid = (1, 1, 1, 0, 0, 0, 0, 0)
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
        results = self.run_cases(cases)
        expected_offsets = (6 + 2, 11 + 2, 11 + 2, 11 + 2, 11 + 2, -1 + 2)
        expected_famicom = (0, 1, 1, 0, 0, 0)
        for index, actual in enumerate(results):
            with self.subTest(index=index):
                self.assertEqual(actual[29], expected_offsets[index])
                self.assertEqual(actual[30], expected_famicom[index])

    def test_frameh_state_composition(self):
        """Check all FrameH fields for 1015, 1016 and invalid versions."""
        common = (
            (1.0, 0.0, 282.0, 1.0),
            (512.0, 682.0, 1.0, 242.0),
            (16.0, 20.0, 220.0, 1.0),
            (282.0, 242.0, 282.0, 242.0),
        )
        cases = [
            ((11.0, 1.0), 1015.0, (259.0, -4.0, 256.0, 224.0), 0,
             (1015.0, 23, 282.0, 242.0), *common),
            ((12.0, 1.0), 1016.0, (2.0, 11.0, 256.0, 224.0), 2,
             (1016.0, 23, 282.0, 242.0), *common),
            ((12.0, 1.0), 1017.0, (2.0, 11.0, 256.0, 224.0), 2,
             (1017.0, 23, 282.0, 242.0), *common),
        ]
        results = self.run_cases(cases)
        for actual in results:
            self.assertEqual(struct.unpack("<f", struct.pack("<I", actual[32]))[0], 282.0)
            self.assertEqual(struct.unpack("<f", struct.pack("<I", actual[33]))[0], 242.0)
        self.assertEqual(results[0][50], 261)
        self.assertEqual(results[0][51], 0xFFFFFFFE)
        self.assertEqual(results[1][50], 2)
        self.assertEqual(results[1][51], 4)
        self.assertEqual(results[2][50], 0)
        self.assertEqual(results[2][51], 2)

    def test_system_rf_transmit_setup_public_api(self):
        """Read exact transmitter records and reject incompatible dimensions."""
        include = [ROOT / "shaders" / "include"]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include)
        writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        reader = vulkan_compute.compile_shader(
            Path("unit") / "cfetch-system-rf-transmit-reader.frag", include)
        payload = (
            1.0, 9.0, 0.0, 0.0,
            54.0, 0.25, 0.875, 2.0,
            -0.03125, 0.0625, -0.125, 0.75,
            0.5, -0.25, 0.125, -0.03125,
        )
        data = struct.pack("<16f", *payload) + bytes((44 - 16) * 4)
        raw, _ = vulkan_compute.execute_fragments(
            vertex, writer, reader, data, buffer_words=44, source_size=(4, 1))
        self.assertEqual(struct.unpack_from("<16f", raw), payload)

    def test_display_rgb_filter_setup_public_api(self):
        """Check SD/VGA validation and both setup accessors against exact texels."""
        include = [ROOT / "shaders" / "include"]
        vertex = vulkan_compute.compile_shader(Path("integration") / "timing-texture.vert", include)
        writer = vulkan_compute.compile_shader(
            Path("integration") / "presentation-send-producer.frag", [])
        reader = vulkan_compute.compile_shader(
            Path("unit") / "cfetch-display-rgb-filter-setup-reader.frag", include)

        for version, expected_valid in ((3.0, (1.0, 0.0, 0.0, 0.0)),
                                        (4.0, (0.0, 1.0, 0.0, 0.0))):
            with self.subTest(version=version):
                payload = (
                    version, 0.0, 0.0, 0.0,
                    0.125, 19.0, 5.75, 0.875,
                    1.375, 0.0, 0.0, 0.0,
                    0.625, 0.0, 0.0, 0.0,
                )
                data = struct.pack("<16f", *payload) + bytes((44 - 16) * 4)
                raw, _ = vulkan_compute.execute_fragments(
                    vertex, writer, reader, data, buffer_words=44, source_size=(256, 1))
                values = struct.unpack("<44f", raw)
                texels = [values[index:index + 4] for index in range(0, 44, 4)]
                self.assertEqual(texels[0], expected_valid)
                self.assertEqual(texels[1], payload[4:8])
                self.assertEqual(texels[2], (payload[8], 0.0, 0.0, 0.0))
                self.assertEqual(texels[3], (payload[12], 0.0, 0.0, 0.0))
