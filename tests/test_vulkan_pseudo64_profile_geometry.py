"""GPU regressions for experimental profile raster geometry."""

import math
import os
import random
from pathlib import Path
import unittest

from experiments.harness import pseudo64_profile_geometry_experiment as experiment
from experiments.harness import pseudo64_raster_experiment as raster
from experiments.harness import pseudo64_width_experiment as width
from harness import vulkan_compute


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

    def test_zero_length_nonuniform_lines(self):
        """Check duplicated sample boundaries and their selected positions."""
        reference = vulkan_compute.compile_shader(
            Path("unit") / "reference-empty-lines.comp",
            [vulkan_compute.generate_timing_include(), raster.ROOT / "shaders" / "include",
             raster.ROOT / "tests" / "shadercases" / "integration"],
        )
        candidate = vulkan_compute.compile_shader(
            raster.EXPERIMENT_SHADERCASES / "unit" / "pseudo64-empty-lines.comp",
            [width.generated_width_include(), experiment.generated_geometry_include(),
             raster.EXPERIMENT_SHADERCASES / "integration"],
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



if __name__ == "__main__":
    unittest.main()
