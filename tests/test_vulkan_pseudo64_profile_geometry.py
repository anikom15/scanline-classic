"""GPU regressions for experimental profile raster geometry."""

import copy
import json
import math
import os
import random
from pathlib import Path
import unittest
from unittest import mock

from harness import pseudo64_profile_geometry_experiment as experiment
from harness import pseudo64_raster_experiment as raster
from harness import pseudo64_width_experiment as width
from harness import vulkan_compute


class ProfileGeometryDomainTests(unittest.TestCase):
    """Do not generate descriptors the bounded arithmetic cannot represent."""

    def test_oversized_profile_clocks_are_rejected(self):
        """Reject both oversized line clocks and an oversized cumulative field."""
        data = json.loads((raster.ROOT / "presetdata" / "timing-profiles.json").read_text(encoding="utf-8"))
        for value, error in ((2**24, "line clocks outside"), (2**24 - 1, "field clocks out")):
            altered = copy.deepcopy(data)
            altered["profiles"][0]["modes"][0]["clocks_per_line"] = value
            with self.subTest(value=value), \
                    mock.patch.object(experiment.vulkan_compute, "generate_timing_include"), \
                    mock.patch.object(experiment.json, "loads", return_value=altered):
                with self.assertRaisesRegex(ValueError, error):
                    experiment.generated_geometry_include()


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanPseudo64ProfileGeometryTests(unittest.TestCase):
    """Compare direct profile-width consumers against FP64 raster procedures."""

    def test_profile_exceptions_alternation_and_positions(self):
        """Cover both field orders, PSX alternating clocks and SFC exceptional lines."""
        cases, omitted = experiment.cases()
        selected = [
            case for case in cases
            if (case.label.startswith("sfc/ntsc/") or case.label.startswith("sfc/pal/")
                or case.label.startswith("psx/ntsc/"))
            and case.rate in (raster.float_bits(0.001), raster.float_bits(32.0))
            and (case.line in (0, 1, 2, 16, 17, 18, 19, 257, 258, 259, 260)
                 or case.line >= math.ceil(case.pattern[3]) - 2)
        ]
        self.assertIn("pcengine/line262/interlaced", omitted)
        self.assertTrue(any(case.exceptions and case.line == 258 for case in selected))
        self.assertTrue(any(case.exceptions and case.line == 17 for case in selected))
        self.assertTrue(any(case.pattern[0] != case.pattern[1] for case in selected))
        self.assertTrue(any(case.rate == raster.float_bits(0.001) for case in selected))
        report = experiment.compare(selected)
        for key in ("width", "descriptor", "clock", "bounds", "position"):
            self.assertEqual(report["mismatches"][key], 0, (key, report["examples"]))
            self.assertEqual(report["candidate_mismatches"][key], 0, (key, report["examples"]))

    def test_nonuniform_boundary_rounding(self):
        """Retain binary64 product/division rounding near integer boundaries."""
        report = experiment.compare_boundaries(experiment.boundary_cases(random_count=256))
        self.assertGreater(report["outside_limit"], 0)
        self.assertEqual(report["candidate_mismatch"], 0, report["examples"])
        self.assertEqual(report["reference_oracle_mismatch"], 0, report["examples"])

    def test_zero_length_nonuniform_lines(self):
        """Check duplicated sample boundaries and their selected positions."""
        reference = vulkan_compute.compile_shader(
            Path("unit") / "reference-empty-lines.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        candidate = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-empty-lines.comp",
            [width.generated_width_include(), experiment.generated_geometry_include(),
             raster.ROOT / "tests" / "shadercases" / "integration"],
        )
        raster.require_no_fp64(candidate)
        starts = [math.ceil(clock / 3) for clock in (0, 1, 4, 5, 8, 9, 12)]
        words = [word for line in range(6) for sample in range(starts[-1])
                 for word in (line, sample, 0, 0, 0, 0)]
        actual, _ = raster.dispatch_words(reference, words, 6)
        proposed, _ = raster.dispatch_words(candidate, words, 6)
        self.assertIn(0, [starts[i + 1] - starts[i] for i in range(6)])
        for index in range(len(words) // 6):
            line, sample = words[index * 6:index * 6 + 2]
            position_line = max(i for i, start in enumerate(starts[:-1]) if start <= sample)
            expected = (starts[line], starts[line + 1], sample - starts[position_line], position_line)
            expected_bits = [raster.float_bits(value) for value in expected]
            self.assertEqual(actual[index * 6 + 2:index * 6 + 6], expected_bits)
            self.assertEqual(proposed[index * 6 + 2:index * 6 + 6], expected_bits)

    def test_width_transport_unpack(self):
        """Recover binary64 bits from independently packed width components."""
        shader = vulkan_compute.compile_shader(
            Path("unit") / "pseudo64-width-unpack.comp",
            [width.generated_width_include(), experiment.generated_geometry_include(),
             raster.ROOT / "tests" / "shadercases" / "integration"],
        )
        raster.require_no_fp64(shader)
        values = [bits for bits in width.packing_cases(random_count=4096)
                  if bits <= raster.double_bits(float(2**31))]
        words = [word for bits in values for word in (*width.packing_oracle(bits), 0, 0)]
        actual, _ = raster.dispatch_words(shader, words, 5)
        for index, bits in enumerate(values):
            self.assertEqual(actual[index * 5 + 3:index * 5 + 5],
                             [bits & 0xffffffff, bits >> 32], f"width {hex(bits)}")

    def test_frequency_floor_and_invalid_mode(self):
        """Reject positive rates below 1 kHz while preserving the zero fallback."""
        threshold = raster.float_bits(0.001)
        cases = [(1, rate) for rate in (
            0, 0x80000000, threshold, threshold + 1,
            1, threshold - 1, raster.float_bits(-1), 0x7f800000, 0x7fc00000,
        )]
        cases.append((-1 & 0xffffffff, raster.float_bits(32)))
        words = [
            word for mode, rate in cases
            for word in (mode, rate, raster.float_bits(240), 0, 0, 0, 0, *([0xdeadbeef] * 13))
        ]
        output, _ = experiment.run_candidate_words(words)
        for index, (_, rate) in enumerate(cases):
            valid = index < 4
            with self.subTest(rate=hex(rate), mode=cases[index][0]):
                result = output[index * 20 + 7:index * 20 + 20]
                if valid:
                    self.assertFalse(math.isnan(raster.float_from_bits(result[9])))
                else:
                    self.assertTrue(all(word == 0x7fc00000 for word in result))

    def test_legacy_uniform_and_fractional_hz(self):
        """Check legacy boundaries and retain fractional-Hz input precision."""
        cases, _ = experiment.cases()
        selected = [case for case in cases if case.mode == 0
                    or case.rate == raster.float_bits(0.0010005) and case.line in (0, 1, 17)]
        self.assertTrue(any(case.mode == 0 for case in selected))
        self.assertTrue(any(case.mode > 0 and case.rate == raster.float_bits(0.0010005) for case in selected))
        report = experiment.compare(selected)
        for key in ("width", "descriptor", "clock", "bounds", "position"):
            self.assertEqual(report["mismatches"][key], 0, (key, report["examples"]))
            self.assertEqual(report["candidate_mismatches"][key], 0, (key, report["examples"]))

    def test_seeded_legacy_uniform_boundaries(self):
        """Check candidate line search against the legacy division path."""
        rng = random.Random(98621)
        cases = []
        for _ in range(512):
            rate = raster.float_bits(rng.uniform(0.001, 54))
            line = rng.randrange(1, 2000)
            frame_width = width.oracle(width.Case(0, rate, 0, False, 0))
            starts = tuple(math.ceil(frame_width * i) for i in (line, line + 1))
            sample = starts[0] - rng.randrange(2)
            position_line = math.floor(sample / frame_width)
            position_start = math.ceil(position_line * frame_width)
            cases.append(experiment.Case(
                "legacy/seeded", 0, rate, 240, 0, 0, line, sample, (1, 1, 1, 0), 0,
                (line, line + 1), frame_width, starts, (sample - position_start, position_line), starts,
            ))
        report = experiment.compare(cases)
        for key in ("width", "descriptor", "clock", "bounds", "position"):
            self.assertEqual(report["mismatches"][key], 0, (key, report["examples"]))
            self.assertEqual(report["candidate_mismatches"][key], 0, (key, report["examples"]))

    def test_invalid_coordinates_and_field_inputs_are_rejected(self):
        """Return unsupported records for invalid geometry inputs."""
        template = [1, raster.float_bits(32), raster.float_bits(240), 0, 0, 0, 0]
        cases = []
        for offset, value in ((2, 0), (2, 0x7fc00000), (2, 0x7f800000),
                              (4, 0x7fc00000), (5, raster.float_bits(-1)),
                              (5, raster.float_bits(0.5)), (5, raster.float_bits(999)),
                              (6, raster.float_bits(-1)), (6, raster.float_bits(0.5)),
                              (6, raster.float_bits(2**24))):
            record = template.copy()
            record[offset] = value
            cases.append(record)
        words = [word for record in cases for word in (*record, *([0xdeadbeef] * 13))]
        output, _ = experiment.run_candidate_words(words)
        for index, record in enumerate(cases):
            with self.subTest(record=record):
                self.assertEqual(output[index * 20 + 7:index * 20 + 20], [0x7fc00000] * 13)


if __name__ == "__main__":
    unittest.main()
