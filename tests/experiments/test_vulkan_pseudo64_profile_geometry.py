"""GPU regressions for experimental profile raster geometry."""

import copy
import json
import math
import os
from pathlib import Path
import unittest
from unittest import mock

from experiments.harness import pseudo64_profile_geometry_experiment as experiment
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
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
    """Evaluate bounded profile geometry without production procedures."""

    def test_nonuniform_boundary_rounding(self):
        """Retain binary64 product/division rounding near integer boundaries."""
        report = experiment.compare_boundaries(experiment.boundary_cases(random_count=256))
        self.assertGreater(report["outside_limit"], 0)
        self.assertEqual(report["candidate_mismatch"], 0, report["examples"])
        self.assertEqual(report["reference_oracle_mismatch"], 0, report["examples"])

    def test_width_transport_unpack(self):
        """Recover binary64 bits from oracle and production-packed components."""
        shader = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-width-unpack.comp",
            [width.generated_width_include(), experiment.generated_geometry_include(),
             raster.EXPERIMENT_SHADERCASES / "integration"],
        )
        raster.require_no_fp64(shader)
        values = [bits for bits in width.packing_cases(random_count=4096)
                  if bits <= raster.double_bits(float(2**31))]
        words = [word for bits in values for word in (*width.packing_oracle(bits), 0, 0)]

        cases = [width.Case(mode, raster.float_bits(rate), 0, False, 0)
                 for mode in range(len(width.profiles())) for rate in (0.0, 16.0, 32.0, 300.0)]
        profile, profile_device = width.run_reference(cases)
        for index, case in enumerate(cases):
            base = index * 14
            bits = profile[base + 5] | (profile[base + 6] << 32)
            self.assertEqual(bits, raster.double_bits(width.oracle(case)), f"profile {case}")
            values.append(bits)
            words.extend((*profile[base + 9:base + 12], 0, 0))

        modes = range(len(width.profiles()))
        iq_words = [word for mode in modes for word in (0, mode, raster.float_bits(240.0), 0, 0, 0, 0)]
        iq_shader = vulkan_compute.compile_shader(
            Path("integration") / "reference-noise-iq-width.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include"],
        )
        iq, iq_device = raster.dispatch_words(iq_shader, iq_words, 7)
        iq_values = []
        for mode in modes:
            bits = iq[mode * 7 + 3] | (iq[mode * 7 + 4] << 32)
            expected = width.oracle(width.Case(mode, raster.float_bits(32.0), 0, False, 0)) * 0.5
            self.assertEqual(bits, raster.double_bits(expected), f"IQ mode {mode}")
            iq_values.append(bits)
        pack_shader = vulkan_compute.compile_shader(
            Path("unit") / "frame-width.comp", [raster.ROOT / "shaders" / "include"]
        )
        pack_words = [word for bits in iq_values
                      for word in (bits & 0xffffffff, bits >> 32, 0, 0, 0, 0)]
        packed_iq, pack_device = raster.dispatch_words(pack_shader, pack_words, 6)
        for index, bits in enumerate(iq_values):
            self.assertEqual(packed_iq[index * 6:index * 6 + 2],
                             [bits & 0xffffffff, bits >> 32], f"production IQ unpack {index}")
            values.append(bits)
            words.extend((*packed_iq[index * 6 + 2:index * 6 + 5], 0, 0))

        actual, candidate_device = raster.dispatch_words(shader, words, 5)
        self.assertEqual(profile_device, candidate_device)
        self.assertEqual(profile_device, iq_device)
        self.assertEqual(profile_device, pack_device)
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
