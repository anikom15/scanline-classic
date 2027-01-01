"""Field fit of the medium arcade presets from 50 to 62 Hz.

The expected records come from `reference()` in `test_arcade_timing_send.py`, the Python
derivation of the Arcade General send. This file checks the consumers' limits on those records:
the working and native textures (checked inside `reference()`), the `framev` line scale of the
`crt-rgb-med` pipeline, and the rows of its display filter.
"""
import math
import unittest

from shader_tests.test_arcade_timing_send import reference

# `framev` rows and display filter rows of `disp/crt-rgb-med.json`.
FRAMEV_ROWS = 940.0
FILTER_ROWS = 512.0
FILTER_COLUMNS = 2048.0

MEDIUM = 1.0
INTERLACE_ALWAYS = 0.0
INTERLACE_BY_HEIGHT = 1.0

# Source heights the presets accept. Progressive heights are below the medium switch point of
# 432 lines, and interlaced heights reach a field height of 431 or below.
PROGRESSIVE_HEIGHTS = (224.0, 240.0, 288.0, 300.0, 320.0, 384.0, 400.0, 431.0)
INTERLACED_HEIGHTS = (480.0, 512.0, 576.0, 600.0, 640.0, 768.0, 800.0, 862.0)
WIDTHS = (320.0, 512.0, 640.0)
RATES = tuple(50.0 + 0.5 * step for step in range(25))


def _record(height, width, fps, interlace, monitor=MEDIUM):
    """Return the reference records for one source, or None when the send rejects it."""
    return reference(width, height, 4.0 / 3.0, fps, 0.0, 0.0, 1, monitor, interlace, 0.0)


class MediumPresetFitTests(unittest.TestCase):
    """The medium presets accept each source and its fields fit the textures and the line scale."""

    def test_progressive_and_interlaced_sources_fit_from_50_to_62_hz(self):
        """Every accepted source has a whole number of field lines that fits the display rows."""
        cases = [(height, INTERLACE_ALWAYS) for height in PROGRESSIVE_HEIGHTS]
        cases += [(height, INTERLACE_BY_HEIGHT) for height in PROGRESSIVE_HEIGHTS + INTERLACED_HEIGHTS]
        for height, interlace in cases:
            for width in WIDTHS:
                for fps in RATES:
                    with self.subTest(height=height, width=width, fps=fps, interlace=interlace):
                        records = _record(height, width, fps, interlace)
                        self.assertIsNotNone(records, "a medium source must be accepted")
                        scanned_interlaced = records[1][0] == 1.0
                        lines = records[0][3]
                        full = records[2][3]
                        self.assertLessEqual(math.ceil(lines), FILTER_ROWS)
                        self.assertLessEqual(records[8][1], FILTER_COLUMNS)
                        if scanned_interlaced:
                            self.assertLessEqual(full, FRAMEV_ROWS)
                        else:
                            self.assertGreaterEqual(math.floor(FRAMEV_ROWS / lines), 2.0)

    def test_progressive_scale_is_at_least_two_at_the_tallest_progressive_field(self):
        """A 431-line progressive source at 50 Hz still takes a framev scale of 2."""
        records = _record(431.0, 640.0, 50.0, INTERLACE_ALWAYS)
        self.assertIsNotNone(records)
        self.assertEqual(records[1][0], 0.0)
        self.assertGreaterEqual(math.floor(FRAMEV_ROWS / records[0][3]), 2.0)

    def test_high_progressive_sources_are_rejected_by_the_medium_monitor(self):
        """A progressive source above the medium switch point is high content and is rejected."""
        for height in (480.0, 600.0):
            with self.subTest(height=height):
                self.assertIsNone(_record(height, 640.0, 60.0, INTERLACE_ALWAYS))

    def test_interlaced_sources_on_the_progressive_preset_are_rejected(self):
        """Without interlacing, a 480-line source is progressive and high, so it is rejected."""
        self.assertIsNone(_record(480.0, 640.0, 60.0, INTERLACE_ALWAYS))


# `framev` rows and filter rows of `disp/crt-rgb-hi.json`.
HIGH = 2.0
HIGH_FRAMEV_ROWS = 1260.0
HIGH_FILTER_ROWS = 1125.0
HIGH_FILTER_COLUMNS = 2112.0
# Progressive sources above this height draw at a framev scale of 1: a known limit in the plan.
HIGH_TWO_SCALE_LIMIT = 600.0
HIGH_PROGRESSIVE_HEIGHTS = (224.0, 240.0, 288.0, 300.0, 320.0, 384.0, 400.0, 431.0, 480.0, 512.0,
                            576.0, 600.0, 640.0, 720.0, 800.0, 864.0, 1024.0, 1056.0)
HIGH_INTERLACED_HEIGHTS = (656.0, 720.0, 768.0, 800.0, 864.0, 1024.0, 1056.0)


class HighPresetFitTests(unittest.TestCase):
    """The high presets accept each source, and its fields fit the high textures from 50 to 62 Hz."""

    def test_every_accepted_source_fits_from_50_to_62_hz(self):
        """Progressive and interlaced sources of every class fit the filter and framev rows."""
        cases = [(height, INTERLACE_ALWAYS) for height in HIGH_PROGRESSIVE_HEIGHTS]
        cases += [(height, INTERLACE_BY_HEIGHT) for height in HIGH_PROGRESSIVE_HEIGHTS]
        cases += [(height, INTERLACE_BY_HEIGHT) for height in HIGH_INTERLACED_HEIGHTS]
        for height, interlace in cases:
            for width in WIDTHS:
                for fps in RATES:
                    with self.subTest(height=height, width=width, fps=fps, interlace=interlace):
                        records = _record(height, width, fps, interlace, HIGH)
                        self.assertIsNotNone(records, "a high source must be accepted")
                        scanned_interlaced = records[1][0] == 1.0
                        lines = records[0][3]
                        self.assertLessEqual(math.ceil(lines), HIGH_FILTER_ROWS)
                        self.assertLessEqual(records[8][1], HIGH_FILTER_COLUMNS)
                        if scanned_interlaced:
                            self.assertLessEqual(records[2][3], HIGH_FRAMEV_ROWS)
                        elif height <= HIGH_TWO_SCALE_LIMIT:
                            self.assertGreaterEqual(math.floor(HIGH_FRAMEV_ROWS / lines), 2.0)
                        else:
                            self.assertGreaterEqual(math.floor(HIGH_FRAMEV_ROWS / lines), 1.0)

    def test_sources_above_1056_lines_are_rejected(self):
        """The 1056-line maximum applies to both scans of the high preset."""
        self.assertIsNone(_record(1060.0, 640.0, 60.0, INTERLACE_BY_HEIGHT, HIGH))
        self.assertIsNone(_record(1060.0, 640.0, 60.0, INTERLACE_ALWAYS, HIGH))


if __name__ == "__main__":
    unittest.main()
