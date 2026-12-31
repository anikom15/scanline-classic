"""Check the line-standard region helpers on the GPU."""

import json
import math
import os
import struct
import unittest

from harness import presentation_filter
from harness import vulkan_compute

NTSC = 3579545.0
PAL = 4433618.75
PAL_M = 3575611.0


@unittest.skipUnless(os.environ.get("SCANLINE_VULKAN_TESTS") == "1", "GPU test not requested")
class VulkanRegionSelectTests(unittest.TestCase):
    """Check region defaults that follow the timing line standard."""

    @classmethod
    def setUpClass(cls):
        """Compile the shared compute wrapper once."""
        cls.shader = vulkan_compute.compile_shader(
            vulkan_compute.Path("unit") / "region-select.comp",
            [vulkan_compute.generate_timing_include(), presentation_filter._filter_taps(),
             vulkan_compute.ROOT / "shaders" / "include"])

    def run_cases(self, cases):
        """Dispatch (selector, a, b, c) inputs and return one vec4 per input."""
        values = [float(value) for case in cases for value in case]
        output, _ = vulkan_compute.execute(
            self.shader, struct.pack(f"<{len(values)}f", *values), len(cases))
        return list(struct.iter_unpack("<4f", output))

    def test_line_standard_by_mode(self):
        """Each mode reports the line standard declared in the profile data."""
        data = json.loads((vulkan_compute.ROOT / "presetdata" / "timing-profiles.json")
                          .read_text(encoding="utf-8"))
        modes = [mode for profile in data["profiles"] for mode in profile["modes"]]
        actual = self.run_cases([(0, index, 0, 0) for index in range(len(modes) + 2)])
        self.assertEqual([record[0] for record in actual[:-1]],
                         [525.0] + [float(mode["line_standard"]) for mode in modes])
        self.assertTrue(math.isnan(actual[-1][0]))

    def test_regional_defaults(self):
        """Lock, PAL, setup and colorimetry follow the line standard and region."""
        actual = self.run_cases([
            (1, 525, 0, NTSC),    # default region (NTSC-J)
            (1, 525, 2, NTSC),    # NTSC-M
            (1, 525, 3, PAL_M),   # PAL-M
            (1, 625, 0, PAL),
            (1, 625, 0, NTSC),
        ])
        self.assertEqual(actual, [(1.0, 0.0, 0.0, 2.0), (1.0, 0.0, 1.0, 1.0),
                                  (1.0, 1.0, 0.0, 1.0), (1.0, 0.0, 0.0, 3.0),
                                  (0.0, 0.0, 0.0, 3.0)])
        invalid = self.run_cases([(1, 0, 0, NTSC)])[0]
        self.assertTrue(all(math.isnan(value) for value in invalid))

    def test_menu_resolution(self):
        """Explicit menu values win over defaults and weights follow the standard."""
        actual = self.run_cases([(2, 2, 625, 0), (2, 0, 525, 2), (2, 0, 625, 2)])
        self.assertEqual(actual, [(1.0, 1.0, 1.0, 0.75), (1.0, 1.0, 1.0, 0.25),
                                  (0.0, 0.0, 3.0, 0.75)])

    def test_rf_filter_set(self):
        """525 lines always uses System M/N while 625 lines follows its region."""
        actual = self.run_cases([(3, 525, 0, 0), (3, 525, 2, 0), (3, 625, 5, 0),
                                 (3, 625, 1, 0), (3, 0, 0, 0)])
        sets = [record[0] for record in actual]
        self.assertEqual(sets[0], sets[1])
        self.assertEqual(sets[0], sets[2])  # 625-line region N shares M/N
        self.assertNotIn(sets[3], (sets[0], -1.0))
        self.assertEqual(sets[4], -1.0)

    def test_display_colorimetry_follows_selected_mode(self):
        """Colorimetry follows the automatic or forced timing mode's standard."""
        # SFC (profile 1): automatic at 60 and 50 Hz, then PAL forced at 60 Hz.
        actual = self.run_cases([(5, 1, 60.0, 0), (5, 1, 50.0, 0), (5, 1, 60.0, 2),
                                 (5, 9, 60.0, 0)])
        self.assertEqual([record[:2] for record in actual[:3]],
                         [(525.0, 2.0), (625.0, 3.0), (625.0, 3.0)])
        self.assertTrue(all(math.isnan(value) for value in actual[3][:2]))

    def test_receiver_follows_system_carrier(self):
        """The display carrier is the system carrier, locked when it is nominal."""
        actual = self.run_cases([(4, 525, NTSC, 0), (4, 625, NTSC, 0)])
        for record, lock in zip(actual, (1.0, 0.0)):
            self.assertAlmostEqual(record[0], math.pi / 2.0, places=5)
            self.assertEqual(record[1:], (15734.0, lock, NTSC))


if __name__ == "__main__":
    unittest.main()
