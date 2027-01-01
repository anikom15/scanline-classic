"""GPU contract tests for the production Pseudo64 API."""

import math
import json
import os
from pathlib import Path
import random
import struct
import unittest
from fractions import Fraction

from harness import vulkan_compute


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64ApiTests(unittest.TestCase):
    """Check public API results on the selected Vulkan device."""

    def assert_shader_uses_only_32_bit_integers(self, shader):
        """Reject SPIR-V floating- or integer-64 types and capabilities."""
        disassembly = vulkan_compute.run_checked(
            [str(vulkan_compute.tool("spirv-dis")), str(shader)]
        ).stdout.decode("utf-8")
        self.assertNotRegex(
            disassembly,
            r"\b(?:OpCapability\s+(?:Float64|Int64)|OpTypeFloat\s+64|OpTypeInt\s+64\s+\d+)\b",
        )

    def test_ordered_comparisons_match_binary64_semantics(self):
        """Compare finite values, signed zero, infinities and unordered NaNs."""
        values = (1.0, 2.0, -2.0, -1.0, 0.0, -0.0, math.inf, -math.inf, math.nan)
        pairs = ((0, 1), (2, 3), (4, 5), (7, 6), (6, 1), (8, 0), (8, 8))
        cases = []
        words = []
        for left_index, right_index in pairs:
            left = values[left_index]
            right = values[right_index]
            left_bits = struct.unpack("<Q", struct.pack("<d", left))[0]
            right_bits = struct.unpack("<Q", struct.pack("<d", right))[0]
            words.extend((
                left_bits & 0xFFFFFFFF,
                left_bits >> 32,
                right_bits & 0xFFFFFFFF,
                right_bits >> 32,
                0,
                0,
                0,
                0,
                0,
            ))
            cases.append((left == right, left < right, left <= right, left > right, left >= right))

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-compare.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(pairs),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected in enumerate(cases):
            actual = output[index * 9 + 4:index * 9 + 9]
            self.assertEqual(actual, tuple(int(result) for result in expected))

    def test_addition_matches_binary64_oracle(self):
        """Check ties, cancellation, subnormals and exceptional operands."""
        smallest = math.ldexp(1.0, -1074)
        largest = float.fromhex("0x1.fffffffffffffp+1023")
        cases = [
            (1.0, 2.0),
            (1.0, math.ldexp(1.0, -53)),
            (1.0, 3.0 * math.ldexp(1.0, -53)),
            (1.0, -1.0),
            (-1.0, math.ldexp(1.0, -53)),
            (-0.0, -0.0),
            (-0.0, 0.0),
            (smallest, smallest),
            (math.ldexp(1.0, -1022), -math.nextafter(math.ldexp(1.0, -1022), 0.0)),
            (math.inf, 1.0),
            (math.inf, -math.inf),
            (largest, largest),
            (math.nan, 1.0),
        ]
        rng = random.Random(0x64)
        for _ in range(512):
            left_bits = rng.getrandbits(64)
            right_bits = rng.getrandbits(64)
            cases.append((
                struct.unpack("<d", struct.pack("<Q", left_bits))[0],
                struct.unpack("<d", struct.pack("<Q", right_bits))[0],
            ))
        words = []
        expected = []
        for left, right in cases:
            left_bits = struct.unpack("<Q", struct.pack("<d", left))[0]
            right_bits = struct.unpack("<Q", struct.pack("<d", right))[0]
            words.extend((
                left_bits & 0xFFFFFFFF,
                left_bits >> 32,
                right_bits & 0xFFFFFFFF,
                right_bits >> 32,
                0,
                0,
                0,
                0,
            ))
            results = (left + right, left - right)
            expected.append(tuple(
                None if math.isnan(result) else struct.unpack("<Q", struct.pack("<d", result))[0]
                for result in results
            ))

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-add.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected_results in enumerate(expected):
            for result_index, expected_bits in enumerate(expected_results):
                base = index * 8 + 4 + result_index * 2
                actual_bits = output[base] | (output[base + 1] << 32)
                if expected_bits is None:
                    self.assertEqual(actual_bits & 0x7FF0000000000000, 0x7FF0000000000000)
                    self.assertNotEqual(actual_bits & 0x000FFFFFFFFFFFFF, 0)
                else:
                    self.assertEqual(
                        actual_bits,
                        expected_bits,
                        (index, result_index, cases[index], hex(actual_bits), hex(expected_bits)),
                    )

    def test_multiplication_matches_binary64_oracle(self):
        """Check product rounding, subnormals, overflow and exceptional operands."""
        smallest = math.ldexp(1.0, -1074)
        largest = float.fromhex("0x1.fffffffffffffp+1023")
        cases = [
            (1.5, 2.5),
            (1.0 + math.ldexp(1.0, -52), 1.0 + math.ldexp(1.0, -52)),
            (smallest, 1.0),
            (smallest, 0.5),
            (3.0 * smallest, 0.5),
            (math.ldexp(1.0, -1022), 0.5),
            (largest, 2.0),
            (math.inf, 0.0),
            (-0.0, -2.0),
            (math.nan, 3.0),
        ]
        rng = random.Random(0x6402)
        for _ in range(256):
            left_bits = rng.getrandbits(64)
            right_bits = rng.getrandbits(64)
            cases.append((
                struct.unpack("<d", struct.pack("<Q", left_bits))[0],
                struct.unpack("<d", struct.pack("<Q", right_bits))[0],
            ))

        words = []
        expected = []
        for left, right in cases:
            left_bits = struct.unpack("<Q", struct.pack("<d", left))[0]
            right_bits = struct.unpack("<Q", struct.pack("<d", right))[0]
            words.extend((
                left_bits & 0xFFFFFFFF,
                left_bits >> 32,
                right_bits & 0xFFFFFFFF,
                right_bits >> 32,
                0,
                0,
            ))
            result = left * right
            expected.append(
                None if math.isnan(result) else struct.unpack("<Q", struct.pack("<d", result))[0]
            )

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-mul.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected_bits in enumerate(expected):
            actual_bits = output[index * 6 + 4] | (output[index * 6 + 5] << 32)
            if expected_bits is None:
                self.assertEqual(actual_bits & 0x7FF0000000000000, 0x7FF0000000000000)
                self.assertNotEqual(actual_bits & 0x000FFFFFFFFFFFFF, 0)
            else:
                self.assertEqual(
                    actual_bits,
                    expected_bits,
                    (index, cases[index], hex(actual_bits), hex(expected_bits)),
                )

    def test_division_matches_binary64_oracle(self):
        """Check quotient rounding, subnormals, overflow and exceptional operands."""
        smallest = math.ldexp(1.0, -1074)
        largest = float.fromhex("0x1.fffffffffffffp+1023")
        cases = [
            (1.0, 3.0),
            (1.0, 1.0),
            (1.0, 2.0),
            (smallest, 2.0),
            (3.0 * smallest, 2.0),
            (smallest, smallest),
            (3.0 * smallest, 2.0 * smallest),
            (math.ldexp(1.0, -1022), 2.0),
            (largest, 0.5),
            (math.inf, math.inf),
            (0.0, 0.0),
            (-1.0, 0.0),
            (0.0, -math.inf),
            (math.nan, 1.0),
        ]
        rng = random.Random(0x6404)
        for _ in range(256):
            left_bits = rng.getrandbits(64)
            right_bits = rng.getrandbits(64)
            cases.append((
                struct.unpack("<d", struct.pack("<Q", left_bits))[0],
                struct.unpack("<d", struct.pack("<Q", right_bits))[0],
            ))

        words = []
        expected = []
        for left, right in cases:
            left_bits = struct.unpack("<Q", struct.pack("<d", left))[0]
            right_bits = struct.unpack("<Q", struct.pack("<d", right))[0]
            words.extend((
                left_bits & 0xFFFFFFFF,
                left_bits >> 32,
                right_bits & 0xFFFFFFFF,
                right_bits >> 32,
                0,
                0,
            ))
            negative = math.copysign(1.0, left) != math.copysign(1.0, right)
            if math.isnan(left) or math.isnan(right) or (
                (math.isinf(left) and math.isinf(right)) or (left == 0.0 and right == 0.0)
            ):
                expected.append(None)
            elif math.isinf(left) or right == 0.0:
                result = math.copysign(math.inf, -1.0 if negative else 1.0)
                expected.append(struct.unpack("<Q", struct.pack("<d", result))[0])
            elif math.isinf(right) or left == 0.0:
                result = math.copysign(0.0, -1.0 if negative else 1.0)
                expected.append(struct.unpack("<Q", struct.pack("<d", result))[0])
            else:
                result = left / right
                expected.append(
                    None if math.isnan(result)
                    else struct.unpack("<Q", struct.pack("<d", result))[0]
                )

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-div.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected_bits in enumerate(expected):
            actual_bits = output[index * 6 + 4] | (output[index * 6 + 5] << 32)
            if expected_bits is None:
                self.assertEqual(actual_bits & 0x7FF0000000000000, 0x7FF0000000000000)
                self.assertNotEqual(actual_bits & 0x000FFFFFFFFFFFFF, 0)
            else:
                self.assertEqual(
                    actual_bits,
                    expected_bits,
                    (index, cases[index], hex(actual_bits), hex(expected_bits)),
                )

    def test_rounding_and_fraction_match_binary64_oracle(self):
        """Check floor, ceil and fract over signed, boundary and random values."""
        cases = [
            -2.75,
            -1.0,
            -0.75,
            -0.0,
            0.0,
            0.25,
            1.0,
            1.75,
            math.ldexp(1.0, 52) - 0.5,
            math.ldexp(1.0, 52),
            math.ldexp(1.0, 53),
            math.inf,
            -math.inf,
            math.nan,
        ]
        rng = random.Random(0x6403)
        for _ in range(256):
            bits = rng.getrandbits(64)
            cases.append(struct.unpack("<d", struct.pack("<Q", bits))[0])

        words = []
        expected = []
        for value in cases:
            input_bits = struct.unpack("<Q", struct.pack("<d", value))[0]
            words.extend((
                input_bits & 0xFFFFFFFF,
                input_bits >> 32,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
            ))
            if math.isnan(value):
                expected.append((None, None, None))
            elif math.isinf(value):
                expected.append((input_bits, input_bits, None))
            else:
                floor_value = value if value == 0.0 else float(math.floor(value))
                ceil_value = value if value == 0.0 else float(math.ceil(value))
                if value < 0.0 and ceil_value == 0.0:
                    ceil_value = -0.0
                expected.append((
                    struct.unpack("<Q", struct.pack("<d", floor_value))[0],
                    struct.unpack("<Q", struct.pack("<d", ceil_value))[0],
                    None if math.isnan(value - floor_value)
                    else struct.unpack("<Q", struct.pack("<d", value - floor_value))[0],
                ))

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-round.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected_values in enumerate(expected):
            for operation, expected_bits in enumerate(expected_values):
                actual_base = index * 10 + 4 + operation * 2
                actual_bits = output[actual_base] | (output[actual_base + 1] << 32)
                if expected_bits is None:
                    self.assertEqual(actual_bits & 0x7FF0000000000000, 0x7FF0000000000000)
                    self.assertNotEqual(actual_bits & 0x000FFFFFFFFFFFFF, 0)
                else:
                    self.assertEqual(
                        actual_bits,
                        expected_bits,
                        (index, operation, cases[index], hex(actual_bits), hex(expected_bits)),
                    )

    def test_profile_metadata_matches_timing_catalog(self):
        """Check tagged carrier, ratio and exact pixel-clock lookups."""
        catalog = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in catalog["profiles"] for mode in profile["modes"]]
        expected = [None]  # Profile 0 is invalid; catalog modes start at 1.
        for mode in modes:
            ticks = Fraction(str(mode.get("subcarrier_hz", 0))) * 100000
            self.assertEqual(ticks.denominator, 1)
            if "pixel_clock_hz" in mode:
                ratio_tag = 1
                numerator, denominator = 0, mode["pixel_clock_hz"]
                clock = Fraction(mode["pixel_clock_hz"])
            else:
                ratio_tag = 0
                ratio = Fraction(*mode["pixel_clock_multiplier"])
                numerator, denominator = ratio.numerator, ratio.denominator
                clock = Fraction(str(mode["subcarrier_hz"])) * ratio
            expected.append((
                ticks.numerator,
                ratio_tag,
                numerator,
                denominator,
                struct.unpack("<Q", struct.pack("<d", float(clock)))[0],
            ))

        invalid_modes = (len(modes) + 1, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF)
        mode_ids = (*range(len(expected)), *invalid_modes)
        words = [word for mode in mode_ids for word in (mode, *([0] * 8))]
        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-profile-api.comp",
            [vulkan_compute.generate_timing_include(), ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(mode_ids),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, mode in enumerate(mode_ids):
            base = index * 9
            if index >= len(expected) or expected[index] is None:
                self.assertEqual(output[base + 1], 0, mode)
                self.assertEqual(output[base + 2:base + 4], (0, 0), mode)
                self.assertEqual(output[base + 5:base + 7], (0, 0), mode)
                invalid_clock = output[base + 7] | (output[base + 8] << 32)
                self.assertEqual(invalid_clock & 0x7FF0000000000000, 0x7FF0000000000000)
                self.assertNotEqual(invalid_clock & 0x000FFFFFFFFFFFFF, 0)
                self.assertEqual(output[base + 4], 3, mode)
                continue

            ticks, ratio_tag, numerator, denominator, clock_bits = expected[index]
            self.assertEqual(output[base + 1], 1, mode)
            self.assertEqual(output[base + 2] | (output[base + 3] << 32), ticks, mode)
            self.assertEqual(output[base + 4], ratio_tag, mode)
            self.assertEqual(output[base + 5:base + 7], (numerator, denominator), mode)
            actual_clock = output[base + 7] | (output[base + 8] << 32)
            self.assertEqual(actual_clock, clock_bits, mode)


    def test_profile_storage_length_matches_binary64_oracle(self):
        """Preserve generated field selection and storage arithmetic."""
        catalog = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in catalog["profiles"] for mode in profile["modes"]]
        cases = []
        for mode_index, mode in enumerate(modes, 1):
            threshold = mode["raster"].get("interlace_height_threshold", 2147483647)
            heights = (float(threshold), float(threshold) + 1.0)
            widths = (1.0, float(mode["clocks_per_line"]), 19285.25)
            for height in heights:
                for frame_count in (0, 1):
                    for field_odd in (0.0, 1.0):
                        for width in widths:
                            cases.append((
                                mode_index, height, frame_count, field_odd, width, 59.94,
                                mode,
                            ))
        cases.extend((
            (-1, 224.0, 0, 0.0, 858.0, 4.2, None),
            (len(modes) + 1, 224.0, 0, 0.0, 858.0, 4.2, None),
            (1, math.nan, 0, math.nan, 1.0, 59.94, modes[0]),
            (1, 224.0, 0, math.nan, 1.0, 59.94, modes[0]),
        ))

        words = []
        expected = []
        for mode, height, frame, field_odd, width, unprofiled_value, profile_mode in cases:
            width_bits = struct.unpack("<Q", struct.pack("<d", width))[0]
            height_bits = struct.unpack("<I", struct.pack("<f", height))[0]
            field_bits = struct.unpack("<I", struct.pack("<f", field_odd))[0]
            unprofiled_bits = struct.unpack("<I", struct.pack("<f", unprofiled_value))[0]
            words.extend((
                mode & 0xFFFFFFFF,
                height_bits,
                frame,
                field_bits,
                width_bits & 0xFFFFFFFF,
                width_bits >> 32,
                unprofiled_bits,
                0,
            ))

            if profile_mode is None:
                expected.append(None)
                continue
            else:
                threshold = profile_mode["raster"].get("interlace_height_threshold", 2147483647)
                if not (height > threshold or height <= threshold):
                    expected.append(None)
                    continue
                # The shader compares in binary32, where the default threshold rounds up to 2^31.
                limit = struct.unpack("<f", struct.pack("<f", threshold))[0]
                scan = "interlaced" if height > limit else "progressive"
                first_odd = profile_mode.get("first_field", "even") == "odd"
                parity_odd = bool((frame % 2 + int(first_odd) + int(field_odd > 0.5)) % 2)
                parity = "odd" if parity_odd else "even"
                field_lines = profile_mode["field_lines"].get(
                    scan, profile_mode["field_lines"]["progressive"])
                line_count = float(field_lines[parity])
                pair = profile_mode.get("line_clocks")
                if pair:
                    half_lines = math.floor(line_count / 2.0)
                    clock_sum = half_lines * (pair["odd"] + pair["even"])
                    clock_sum += (line_count - half_lines * 2.0) * pair["odd"]
                    baseline = pair
                else:
                    clock_sum = line_count * profile_mode["clocks_per_line"]
                    baseline = {
                        "odd": profile_mode["clocks_per_line"],
                        "even": profile_mode["clocks_per_line"],
                    }
                for override in profile_mode.get("line_overrides", []):
                    if (override["scan"] == scan and override["field"] == parity
                            and line_count >= override["line"]):
                        clock_sum += override["clocks"] - baseline[
                            "odd" if override["line"] % 2 else "even"]
                samples = clock_sum * width / profile_mode["clocks_per_line"]
                result = math.ceil(samples)
            expected.append(struct.unpack("<I", struct.pack("<f", result))[0])

        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-width-storage.comp",
            [vulkan_compute.generate_timing_include(), ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        for index, expected_bits in enumerate(expected):
            actual = output[index * 8 + 7]
            if expected_bits is None:
                self.assertEqual(actual & 0x7F800000, 0x7F800000, cases[index])
                self.assertNotEqual(actual & 0x007FFFFF, 0, cases[index])
            else:
                self.assertEqual(actual, expected_bits, cases[index][:-1])

    def test_subframe_field_rate_matches_production_reference(self):
        """Preserve field selection and separately rounded field rates."""
        catalog = json.loads((ROOT / "presetdata" / "timing-profiles.json").read_text(
            encoding="utf-8"))
        modes = [mode for profile in catalog["profiles"] for mode in profile["modes"]]
        cases = []
        subframe_counts = (1, 2, 3, 16)
        for mode_index, mode in enumerate(modes, 1):
            threshold = mode["raster"].get("interlace_height_threshold", 2147483647)
            for height in (float(threshold), float(threshold) + 1.0):
                for frame_count in (0, 1):
                    for field_odd in (0.0, 1.0):
                        for subframes in subframe_counts:
                            cases.append((
                                mode_index, height, frame_count, field_odd, subframes,
                            ))
        cases.extend((
            (-1, 240.0, 0, 0.0, 1),
            (len(modes) + 1, 240.0, 0, 0.0, 1),
            (1, math.inf, 0, 0.0, 1),
            (1, math.nan, 0, 0.0, 1),
        ))
        words = []
        for mode, height, frame, field_odd, subframes in cases:
            words.extend((
                mode & 0xFFFFFFFF,
                struct.unpack("<I", struct.pack("<f", height))[0],
                frame,
                struct.unpack("<I", struct.pack("<f", field_odd))[0],
                subframes,
                0,
                0,
            ))

        generated = vulkan_compute.generate_timing_include()
        candidate = vulkan_compute.compile_shader(
            Path("unit") / "profile-field-rate.comp",
            [generated, ROOT / "shaders" / "include"],
        )
        reference = vulkan_compute.compile_shader(
            Path("integration") / "reference-profile-field-rate.comp",
            [generated, ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(candidate)
        candidate_raw, _ = vulkan_compute.execute(
            candidate, struct.pack(f"<{len(words)}I", *words), len(cases))
        reference_raw, _ = vulkan_compute.execute(
            reference, struct.pack(f"<{len(words)}I", *words), len(cases))
        candidate_output = struct.unpack(f"<{len(words)}I", candidate_raw)
        reference_output = struct.unpack(f"<{len(words)}I", reference_raw)
        for index, case in enumerate(cases):
            actual = candidate_output[index * 7 + 6]
            expected = reference_output[index * 7 + 5]
            contract_result = reference_output[index * 7 + 6]
            if expected & 0x7F800000 == 0x7F800000 and expected & 0x007FFFFF:
                self.assertEqual(actual & 0x7F800000, 0x7F800000, case)
                self.assertNotEqual(actual & 0x007FFFFF, 0, case)
                self.assertEqual(contract_result & 0x7F800000, 0x7F800000, case)
                self.assertNotEqual(contract_result & 0x007FFFFF, 0, case)
            else:
                self.assertEqual(actual, expected, case)
                self.assertEqual(contract_result, expected, case)

        invalid_cases = [(1, 240.0, 0, 0.0, count)
                         for count in (0, 17, 16777217, 0xFFFFFFFF)]
        words = []
        for mode, height, frame, field_odd, subframes in invalid_cases:
            words.extend((mode, struct.unpack("<I", struct.pack("<f", height))[0], frame,
                          struct.unpack("<I", struct.pack("<f", field_odd))[0], subframes,
                          0, 0))
        raw, _ = vulkan_compute.execute(
            candidate, struct.pack(f"<{len(words)}I", *words), len(invalid_cases))
        invalid_output = struct.unpack(f"<{len(words)}I", raw)
        for index, case in enumerate(invalid_cases):
            bits = invalid_output[index * 7 + 6]
            self.assertEqual(bits & 0x7F800000, 0x7F800000, case)
            self.assertNotEqual(bits & 0x007FFFFF, 0, case)

    def test_binary64_to_binary32_rounding_boundaries(self):
        """Round normal and subnormal halfway cases using ties-to-even."""
        cases = (
            (0x00000000, 0x3FF00000, 0x3F800000),
            (0x10000000, 0x3FF00000, 0x3F800000),
            (0x10000001, 0x3FF00000, 0x3F800001),
            (0x30000000, 0x3FF00000, 0x3F800002),
            (0x10000000, 0xBFF00000, 0xBF800000),
            (0x00000000, 0x36900000, 0x00000000),
            (0x00000001, 0x36900000, 0x00000001),
            (0x00000000, 0x36A80000, 0x00000002),
            (0x00000000, 0x36A00000, 0x00000001),
            (0x00000000, 0xB6900000, 0x80000000),
            (0xE0000000, 0x47EFFFFF, 0x7F7FFFFF),
            (0x00000000, 0x7FF00000, 0x7F800000),
            (0x00000000, 0xFFF00000, 0xFF800000),
        )
        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-to-f32.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)
        words = [word for case in cases for word in (case[0], case[1], 0)]
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)
        actual = [output[index * 3 + 2] for index in range(len(cases))]
        expected = [case[2] for case in cases]
        self.assertEqual(actual, expected)

    def test_binary32_promotion_round_trip_and_classification(self):
        """Promote every binary32 class exactly and preserve its binary32 result."""
        cases = (
            0x3F800000,
            0xC0200000,
            0x00000001,
            0x007FFFFF,
            0x00800000,
            0x80000000,
            0x7F800000,
            0xFF800000,
            0x7FC12345,
        )
        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-real-api.comp",
            [ROOT / "shaders" / "include"],
        )
        self.assert_shader_uses_only_32_bit_integers(shader)

        words = [word for bits in cases for word in (bits, 0, 0, 0, 0)]
        raw, _ = vulkan_compute.execute(
            shader,
            struct.pack(f"<{len(words)}I", *words),
            len(cases),
        )
        output = struct.unpack(f"<{len(words)}I", raw)

        for index, input_bits in enumerate(cases):
            base = index * 5
            value = struct.unpack("<f", struct.pack("<I", input_bits))[0]
            if input_bits & 0x7F800000 != 0x7F800000 or input_bits & 0x007FFFFF == 0:
                expected_binary64 = struct.unpack("<Q", struct.pack("<d", value))[0]
                self.assertEqual(output[base + 1], expected_binary64 & 0xFFFFFFFF)
                self.assertEqual(output[base + 2], expected_binary64 >> 32)
                self.assertEqual(output[base + 3], input_bits)
            else:
                self.assertTrue(output[base + 4] & 1)
                output_bits = output[base + 3]
                self.assertEqual(output_bits & 0x7F800000, 0x7F800000)
                self.assertNotEqual(output_bits & 0x007FFFFF, 0)

            expected_flags = (
                (1 if input_bits & 0x7F800000 == 0x7F800000 and input_bits & 0x007FFFFF else 0)
                | (2 if input_bits & 0x7FFFFFFF == 0x7F800000 else 0)
                | (8 if input_bits & 0x7FFFFFFF == 0 else 0)
            )
            self.assertEqual(output[base + 4], expected_flags)


if __name__ == "__main__":
    unittest.main()
